"""Self-improvement loop.

Thumbs up/down (with an optional comment) on any reply is stored as feedback. Reflection
turns recent feedback into short, general "lessons". A lesson only changes the assistant's
behaviour after the user approves it, and can be switched off again at any time.
"""
from __future__ import annotations

import json
import re
import time

REFLECT_SYSTEM = (
    "You improve a personal assistant from its user's feedback. Given rated replies, write at most 3 short, "
    "general rules (one sentence each, imperative voice, in the user's language) that would make future replies "
    "better. Skip anything one-off. Do not repeat existing rules. Output only a JSON array of strings.")


class Reflector:
    def __init__(self, db, bus, provider_factory):
        self.db = db
        self.bus = bus
        self.provider_factory = provider_factory

    def feedback(self, message_id: int, rating: int, comment: str = "") -> dict:
        rating = 1 if rating > 0 else -1 if rating < 0 else 0
        self.db.x("UPDATE messages SET rating=? WHERE id=?", (rating, message_id))
        fid = self.db.x("INSERT INTO feedback(message_id,rating,comment,created) VALUES(?,?,?,?)",
                        (message_id, rating, (comment or "").strip()[:1000], time.time()))
        proposed = []
        if rating < 0 and comment.strip():
            # A correction is the clearest signal there is: offer it as a lesson right away.
            proposed.append(self.propose(comment.strip(), "feedback:%d" % fid))
        return {"id": fid, "proposed": [p for p in proposed if p]}

    def propose(self, text: str, evidence: str = ""):
        text = re.sub(r"\s+", " ", text).strip()[:300]
        if not text:
            return None
        exists = self.db.one("SELECT id FROM lessons WHERE text=? AND status!='dismissed'", (text,))
        if exists:
            return None
        lid = self.db.x("INSERT INTO lessons(text,status,evidence,created) VALUES(?,?,?,?)",
                        (text, "proposed", evidence, time.time()))
        row = self.db.one("SELECT * FROM lessons WHERE id=?", (lid,))
        self.bus.publish("lesson", lesson=row)
        return row

    def decide(self, lesson_id: int, status: str):
        if status not in ("active", "dismissed", "proposed", "paused"):
            raise ValueError(status)
        self.db.x("UPDATE lessons SET status=?, decided=? WHERE id=?", (status, time.time(), lesson_id))
        return self.db.one("SELECT * FROM lessons WHERE id=?", (lesson_id,))

    def edit(self, lesson_id: int, text: str):
        if text.strip():
            self.db.x("UPDATE lessons SET text=? WHERE id=?", (text.strip()[:300], lesson_id))
        return self.db.one("SELECT * FROM lessons WHERE id=?", (lesson_id,))

    def active(self, limit: int = 20) -> list[str]:
        return [r["text"] for r in self.db.q("SELECT text FROM lessons WHERE status='active' ORDER BY decided DESC LIMIT ?", (limit,))]

    def list(self) -> list[dict]:
        return self.db.q("SELECT * FROM lessons WHERE status!='dismissed' ORDER BY "
                         "CASE status WHEN 'proposed' THEN 0 WHEN 'active' THEN 1 ELSE 2 END, id DESC")

    def reflect(self, days: int = 14) -> list[dict]:
        """Ask the model to distil recent rated replies into new lesson proposals."""
        since = time.time() - days * 86400
        rows = self.db.q(
            "SELECT f.rating, f.comment, m.content AS reply, "
            "(SELECT content FROM messages u WHERE u.conversation_id=m.conversation_id AND u.id<m.id AND u.role='user' "
            " ORDER BY u.id DESC LIMIT 1) AS question "
            "FROM feedback f JOIN messages m ON m.id=f.message_id WHERE f.created>=? ORDER BY f.id DESC LIMIT 30", (since,))
        if not rows:
            return []
        provider = self.provider_factory()
        if provider.kind == "demo":
            ideas = [r["comment"] for r in rows if r["rating"] < 0 and r["comment"]][:3]
        else:
            existing = "\n".join("- " + t for t in self.active())
            sample = "\n\n".join("[%s] Q: %s\nA: %s%s" % ("+" if r["rating"] > 0 else "-", (r["question"] or "")[:400],
                                                       (r["reply"] or "")[:600], ("\nUser comment: " + r["comment"]) if r["comment"] else "")
                                 for r in rows)
            text, usage = provider.complete(REFLECT_SYSTEM, "Existing rules:\n%s\n\nRated replies:\n%s" % (existing or "(none)", sample))
            self.db.add_usage("reflect", provider.name, provider.model, usage["in"], usage["out"])
            m = re.search(r"\[.*\]", text, re.S)
            try:
                ideas = [str(x) for x in json.loads(m.group(0))] if m else []
            except ValueError:
                ideas = []
        return [p for p in (self.propose(i, "reflection") for i in ideas[:3]) if p]
