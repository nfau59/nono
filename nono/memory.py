"""Long-term memory: short facts about the user, searchable and editable."""
from __future__ import annotations

import re
import time

from .textindex import index_text, match_query


def _norm(text: str) -> str:
    return re.sub(r"[\s，。,.!！?？;；:：]+", "", text or "").lower()


class Memory:
    def __init__(self, db):
        self.db = db

    def add(self, text: str, source: str = "user", pinned: bool = False) -> dict:
        text = (text or "").strip()
        if not text:
            raise ValueError("empty memory")
        key = _norm(text)
        for row in self.db.q("SELECT * FROM memories"):
            if _norm(row["text"]) == key:
                return row
        now = time.time()
        mid = self.db.x("INSERT INTO memories(text,pinned,source,created,updated) VALUES(?,?,?,?,?)",
                        (text[:1000], int(pinned), source, now, now))
        self.db.x("INSERT INTO memories_fts(rowid,body) VALUES(?,?)", (mid, index_text(text)))
        return self.get(mid)

    def get(self, mid: int):
        return self.db.one("SELECT * FROM memories WHERE id=?", (mid,))

    def update(self, mid: int, text: str | None = None, pinned: bool | None = None):
        row = self.get(mid)
        if not row:
            return None
        if text is not None and text.strip():
            self.db.x("UPDATE memories SET text=?, updated=? WHERE id=?", (text.strip()[:1000], time.time(), mid))
            self.db.x("DELETE FROM memories_fts WHERE rowid=?", (mid,))
            self.db.x("INSERT INTO memories_fts(rowid,body) VALUES(?,?)", (mid, index_text(text)))
        if pinned is not None:
            self.db.x("UPDATE memories SET pinned=? WHERE id=?", (int(bool(pinned)), mid))
        return self.get(mid)

    def delete(self, mid: int) -> None:
        self.db.x("DELETE FROM memories WHERE id=?", (mid,))
        self.db.x("DELETE FROM memories_fts WHERE rowid=?", (mid,))

    def list(self, query: str = "") -> list[dict]:
        if query.strip():
            mq = match_query(query)
            if not mq:
                return []
            return self.db.q("SELECT m.* FROM memories_fts f JOIN memories m ON m.id=f.rowid "
                             "WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT 100", (mq,))
        return self.db.q("SELECT * FROM memories ORDER BY pinned DESC, updated DESC")

    def relevant(self, query: str, limit: int = 12) -> list[dict]:
        """Pinned memories, then the best matches for this message, then the most recent ones."""
        picked: dict[int, dict] = {}
        for row in self.db.q("SELECT * FROM memories WHERE pinned=1 ORDER BY updated DESC LIMIT ?", (limit,)):
            picked[row["id"]] = row
        if query.strip() and len(picked) < limit:
            for row in self.list(query)[:limit]:
                picked.setdefault(row["id"], row)
        for row in self.db.q("SELECT * FROM memories ORDER BY updated DESC LIMIT 5"):
            picked.setdefault(row["id"], row)
        return list(picked.values())[:limit]
