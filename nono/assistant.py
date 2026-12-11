"""The conversation loop: one user message in, a streamed reply (plus any tool use) out.

The model decides by itself whether to answer, remember something, look in the knowledge
base, or hand a longer job to an agent — the user never has to pick a mode.
"""
from __future__ import annotations

import json
import time

from .models import ModelError, Provider

TONES = {
    "concise": "Be brief and direct. Lead with the answer. No filler, no repeated context.",
    "friendly": "Be warm, encouraging and conversational, while staying useful.",
    "teacher": ("Explain like a patient teacher: start with an everyday analogy, then give the precise term with a "
                "one-line plain explanation, then a concrete example or number."),
    "professional": "Be precise and structured. Use headings and lists when they help. State assumptions and trade-offs.",
}

TOOLS = [
    {"name": "remember",
     "description": ("Save a lasting fact or preference about the user (who they are, how they like things done). "
                     "Not for one-off requests."),
     "parameters": {"type": "object", "properties": {"fact": {"type": "string", "description": "One short sentence."}},
                    "required": ["fact"]}},
    {"name": "search_knowledge",
     "description": "Search the user's own notes and files for information relevant to their question.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "delegate_task",
     "description": ("Hand a longer job to a background agent: research, writing a document, coding, analysing files, "
                     "anything multi-step. Use it instead of answering at length; quick questions are answered directly."),
     "parameters": {"type": "object", "properties": {
         "title": {"type": "string", "description": "A short title, under 40 characters."},
         "instructions": {"type": "string", "description": "Complete, self-contained instructions for the agent."}},
         "required": ["title", "instructions"]}},
]

MAX_ROUNDS = 4
HISTORY = 40


class Assistant:
    def __init__(self, db, config, memory, knowledge, reflector, runner, bus):
        self.db = db
        self.config = config
        self.memory = memory
        self.knowledge = knowledge
        self.reflector = reflector
        self.runner = runner
        self.bus = bus

    def provider(self) -> Provider:
        return Provider(self.config.get())

    # -- prompt --------------------------------------------------------------------------------
    def system_prompt(self, query: str) -> tuple[str, list[dict]]:
        cfg = self.config.get()
        a, u = cfg["assistant"], cfg["user"]
        lines = ["You are %s, a personal assistant%s." % (a.get("name") or "NONO",
                                                           (" for " + u["name"]) if u.get("name") else ""),
                 "Current time: %s." % time.strftime("%Y-%m-%d %H:%M %A"),
                 TONES.get(a.get("tone"), TONES["concise"])]
        lang = u.get("language") or "auto"
        lines.append("Reply in the user's language." if lang == "auto" else "Reply in %s unless asked otherwise." % (
            "Chinese" if lang.startswith("zh") else "English" if lang.startswith("en") else lang))
        if a.get("custom", "").strip():
            lines += ["", "## The user's instructions", a["custom"].strip()]
        mems = self.memory.relevant(query)
        if mems:
            lines += ["", "## What you know about the user"] + ["- " + m["text"] for m in mems]
        lessons = self.reflector.active()
        if lessons:
            lines += ["", "## Lessons learned from the user's feedback — follow them"] + ["- " + t for t in lessons]
        hits = self.knowledge.search(query, 3) if query.strip() else []
        hits = [h for h in hits if h["coverage"] >= 0.3]
        if hits:
            lines += ["", "## Possibly relevant notes from the user's knowledge base"]
            for i, h in enumerate(hits, 1):
                lines.append("[%d] %s\n%s" % (i, h["title"], h["text"][:700]))
        lines += ["", "Use the tools when they fit. Never invent facts about the user."]
        return "\n".join(lines), hits

    # -- tools ---------------------------------------------------------------------------------
    def tools(self) -> list[dict]:
        auto_memory = self.config.get()["memory"].get("auto", True)
        return [t for t in TOOLS if auto_memory or t["name"] != "remember"]

    def run_tool(self, name: str, args: dict, conversation_id: int) -> tuple[str, dict]:
        if name == "remember":
            row = self.memory.add(str(args.get("fact", "")), source="assistant")
            self.bus.publish("memory", memory=row)
            return "saved", {"memory_id": row["id"], "text": row["text"]}
        if name == "search_knowledge":
            hits = self.knowledge.search(str(args.get("query", "")), 5)
            if not hits:
                return "no match", {"hits": []}
            text = "\n\n".join("%s\n%s" % (h["title"], h["text"][:800]) for h in hits)
            return text, {"hits": [{"title": h["title"], "path": h["path"]} for h in hits]}
        if name == "delegate_task":
            task = self.runner.create(str(args.get("title", ""))[:120], str(args.get("instructions") or args.get("title") or ""),
                                      None, conversation_id)
            return "task #%d created (agent: %s)" % (task["id"], task["agent"]), {"task_id": task["id"], "agent": task["agent"],
                                                                                 "title": task["title"]}
        return "unknown tool", {}

    # -- turn ----------------------------------------------------------------------------------
    def chat(self, text: str, conversation_id: int | None = None):
        """Generator of events for one user message; the caller streams them to the browser."""
        text = (text or "").strip()
        if not text:
            yield {"type": "error", "message": "empty message"}
            return
        now = time.time()
        if not conversation_id or not self.db.one("SELECT id FROM conversations WHERE id=?", (conversation_id,)):
            conversation_id = self.db.x("INSERT INTO conversations(title,created,updated) VALUES(?,?,?)",
                                        (text.splitlines()[0][:40], now, now))
        history = [{"role": r["role"], "content": r["content"]} for r in reversed(self.db.q(
            "SELECT role, content FROM messages WHERE conversation_id=? AND content!='' ORDER BY id DESC LIMIT ?",
            (conversation_id, HISTORY)))]
        user_id = self.db.add_message(conversation_id, "user", text)
        yield {"type": "start", "conversation_id": conversation_id, "user_message_id": user_id}

        provider = self.provider()
        system, hits = self.system_prompt(text)
        messages = history + [{"role": "user", "content": text}]
        tools = self.tools()
        reply, used, usage = [], [], {"in": 0, "out": 0}
        try:
            for _ in range(MAX_ROUNDS):
                calls, round_text = [], []
                for ev in provider.stream(system, messages, tools):
                    if ev["type"] == "text":
                        round_text.append(ev["text"])
                        yield ev
                    elif ev["type"] == "tool_call":
                        calls.append(ev)
                    elif ev["type"] == "usage":
                        usage["in"] += ev["in"]
                        usage["out"] += ev["out"]
                reply.extend(round_text)
                if not calls:
                    break
                messages.append({"role": "assistant", "content": "".join(round_text),
                                 "tool_calls": [{"id": c["id"], "name": c["name"], "args": c["args"]} for c in calls]})
                for c in calls:
                    result, info = self.run_tool(c["name"], c["args"], conversation_id)
                    used.append({"name": c["name"], "args": c["args"], **info})
                    yield {"type": "tool", "name": c["name"], "args": c["args"], "info": info}
                    messages.append({"role": "tool", "tool_call_id": c["id"], "name": c["name"], "content": result})
        except ModelError as e:
            self.db.add_usage("chat", provider.name, provider.model, usage["in"], usage["out"])
            yield {"type": "error", "message": str(e), "conversation_id": conversation_id}
            return
        self.db.add_usage("chat", provider.name, provider.model, usage["in"], usage["out"])
        meta = {"model": provider.model, "provider": provider.name, "tools": used,
                "sources": [{"title": h["title"], "path": h["path"]} for h in hits]}
        mid = self.db.add_message(conversation_id, "assistant", "".join(reply), meta)
        yield {"type": "done", "message_id": mid, "conversation_id": conversation_id, "usage": usage, "meta": meta}

    def report_task(self, task: dict) -> None:
        """When a delegated task ends, post the outcome back into the conversation it came from."""
        if not task or not task.get("conversation_id") or task["status"] not in ("done", "failed"):
            return
        meta = {"task": {"id": task["id"], "status": task["status"], "title": task["title"], "agent": task["agent"]}}
        mid = self.db.add_message(task["conversation_id"], "assistant", (task["result"] or "")[-4000:], meta)
        self.bus.publish("message", conversation_id=task["conversation_id"], message=self.message(mid))

    def message(self, mid: int):
        row = self.db.one("SELECT * FROM messages WHERE id=?", (mid,))
        if row:
            row["meta"] = json.loads(row["meta"] or "{}")
        return row
