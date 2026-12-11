"""Model connectors.

Every provider exposes ``stream(system, messages, tools)`` that yields neutral events:
  {"type": "text", "text": ...}
  {"type": "tool_call", "id": ..., "name": ..., "args": {...}}
  {"type": "usage", "in": n, "out": n}

Messages use one neutral shape:
  {"role": "user"|"assistant", "content": str, "tool_calls": [{"id","name","args"}]}
  {"role": "tool", "tool_call_id": ..., "name": ..., "content": str}
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

PRESETS = {
    "demo":       {"kind": "demo", "base_url": "", "model": "demo", "needs_key": False},
    "openai":     {"kind": "openai", "base_url": "https://api.openai.com/v1", "model": "", "needs_key": True},
    "anthropic":  {"kind": "anthropic", "base_url": "https://api.anthropic.com", "model": "claude-sonnet-5-5", "needs_key": True},
    "deepseek":   {"kind": "openai", "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat", "needs_key": True},
    "openrouter": {"kind": "openai", "base_url": "https://openrouter.ai/api/v1", "model": "", "needs_key": True},
    "ollama":     {"kind": "openai", "base_url": "http://127.0.0.1:11434/v1", "model": "", "needs_key": False},
    "custom":     {"kind": "openai", "base_url": "", "model": "", "needs_key": False},
}


class ModelError(Exception):
    pass


def _request(url: str, headers: dict, body: dict | None, timeout: float = 120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "nono-assistant")
    for k, v in headers.items():
        if v:
            req.add_header(k, v)
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:600]
        raise ModelError("HTTP %s: %s" % (e.code, detail)) from None
    except (urllib.error.URLError, OSError) as e:
        raise ModelError("cannot reach %s (%s)" % (url, getattr(e, "reason", e))) from None


def _sse(resp):
    """Yield (event, data) pairs from a server-sent-event response."""
    event = ""
    for raw in resp:
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if not line:
            event = ""
            continue
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            yield event, line[5:].strip()


def _parse_args(text: str) -> dict:
    try:
        value = json.loads(text or "{}")
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


class Provider:
    def __init__(self, cfg: dict):
        model_cfg = cfg.get("model", cfg)
        self.name = model_cfg.get("provider") or "demo"
        preset = PRESETS.get(self.name, PRESETS["custom"])
        self.kind = preset["kind"]
        self.base_url = (model_cfg.get("base_url") or preset["base_url"]).rstrip("/")
        self.api_key = model_cfg.get("api_key") or ""
        self.model = model_cfg.get("model") or preset["model"]
        self.temperature = float(model_cfg.get("temperature", 0.7))
        self.language = (cfg.get("user") or {}).get("language", "auto")

    # -- public ----------------------------------------------------------------------------------
    def stream(self, system: str, messages: list[dict], tools: list[dict] | None = None):
        if self.kind == "demo":
            yield from _demo(messages, tools, self.language)
        elif self.kind == "anthropic":
            yield from self._anthropic(system, messages, tools)
        else:
            yield from self._openai(system, messages, tools)

    def complete(self, system: str, prompt: str) -> tuple[str, dict]:
        text, usage = [], {"in": 0, "out": 0}
        for ev in self.stream(system, [{"role": "user", "content": prompt}], None):
            if ev["type"] == "text":
                text.append(ev["text"])
            elif ev["type"] == "usage":
                usage["in"] += ev["in"]
                usage["out"] += ev["out"]
        return "".join(text), usage

    def list_models(self) -> list[str]:
        if self.kind == "demo":
            return ["demo"]
        if self.kind == "anthropic":
            resp = _request(self.base_url + "/v1/models?limit=100", self._anthropic_headers(), None, 20)
        else:
            resp = _request(self.base_url + "/models", {"Authorization": "Bearer " + self.api_key if self.api_key else ""}, None, 20)
        data = json.loads(resp.read().decode())
        return sorted({m.get("id") for m in data.get("data", []) if m.get("id")})

    # -- OpenAI-compatible ---------------------------------------------------------------------
    def _openai(self, system, messages, tools):
        if not self.model:
            raise ModelError("no model selected")
        body = {"model": self.model, "stream": True, "temperature": self.temperature,
                "messages": [{"role": "system", "content": system}] + _to_openai(messages),
                "stream_options": {"include_usage": True}}
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        headers = {"Authorization": "Bearer " + self.api_key if self.api_key else ""}
        url = self.base_url + "/chat/completions"
        try:
            resp = _request(url, headers, body)
        except ModelError as e:
            if "400" not in str(e) and "422" not in str(e):
                raise
            body.pop("stream_options", None)  # some compatible servers reject it
            if tools and "tool" in str(e).lower():
                body.pop("tools", None)
            resp = _request(url, headers, body)
        calls: dict[int, dict] = {}
        with resp:
            for _, data in _sse(resp):
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except ValueError:
                    continue
                if chunk.get("usage"):
                    u = chunk["usage"]
                    yield {"type": "usage", "in": u.get("prompt_tokens", 0) or 0, "out": u.get("completion_tokens", 0) or 0}
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        yield {"type": "text", "text": delta["content"]}
                    for tc in delta.get("tool_calls") or []:
                        slot = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "args": ""})
                        slot["id"] = tc.get("id") or slot["id"]
                        fn = tc.get("function") or {}
                        slot["name"] += fn.get("name") or ""
                        slot["args"] += fn.get("arguments") or ""
        for i in sorted(calls):
            c = calls[i]
            yield {"type": "tool_call", "id": c["id"] or "call_%d" % i, "name": c["name"], "args": _parse_args(c["args"])}

    # -- Anthropic -----------------------------------------------------------------------------
    def _anthropic_headers(self):
        return {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}

    def _anthropic(self, system, messages, tools):
        body = {"model": self.model, "max_tokens": 4096, "stream": True, "temperature": min(self.temperature, 1.0),
                "system": system, "messages": _to_anthropic(messages)}
        if tools:
            body["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]
        blocks: dict[int, dict] = {}
        with _request(self.base_url + "/v1/messages", self._anthropic_headers(), body) as resp:
            for _, data in _sse(resp):
                try:
                    ev = json.loads(data)
                except ValueError:
                    continue
                t = ev.get("type")
                if t == "message_start":
                    u = (ev.get("message") or {}).get("usage") or {}
                    yield {"type": "usage", "in": u.get("input_tokens", 0) or 0, "out": 0}
                elif t == "content_block_start":
                    cb = ev.get("content_block") or {}
                    blocks[ev.get("index", 0)] = {"kind": cb.get("type"), "id": cb.get("id"), "name": cb.get("name"), "json": ""}
                elif t == "content_block_delta":
                    d = ev.get("delta") or {}
                    if d.get("type") == "text_delta":
                        yield {"type": "text", "text": d.get("text", "")}
                    elif d.get("type") == "input_json_delta":
                        blocks.setdefault(ev.get("index", 0), {"kind": "tool_use", "json": ""})["json"] += d.get("partial_json", "")
                elif t == "content_block_stop":
                    b = blocks.get(ev.get("index", 0)) or {}
                    if b.get("kind") == "tool_use":
                        yield {"type": "tool_call", "id": b.get("id"), "name": b.get("name"), "args": _parse_args(b["json"])}
                elif t == "message_delta":
                    u = ev.get("usage") or {}
                    yield {"type": "usage", "in": 0, "out": u.get("output_tokens", 0) or 0}
                elif t == "error":
                    raise ModelError(json.dumps(ev.get("error"), ensure_ascii=False))


def _to_openai(messages):
    out = []
    for m in messages:
        if m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
        elif m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content") or None,
                        "tool_calls": [{"id": c["id"], "type": "function",
                                        "function": {"name": c["name"], "arguments": json.dumps(c["args"], ensure_ascii=False)}}
                                       for c in m["tool_calls"]]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


def _to_anthropic(messages):
    out: list[dict] = []

    def push(role, block):
        if out and out[-1]["role"] == role:
            out[-1]["content"].append(block)
        else:
            out.append({"role": role, "content": [block]})

    for m in messages:
        if m["role"] == "tool":
            push("user", {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]})
            continue
        if m.get("content"):
            push(m["role"], {"type": "text", "text": m["content"]})
        for c in m.get("tool_calls") or []:
            push("assistant", {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]})
    if out and out[0]["role"] != "user":
        out.insert(0, {"role": "user", "content": [{"type": "text", "text": "…"}]})
    return out


# -- Demo provider ---------------------------------------------------------------------------
# Lets a newcomer try every feature before connecting a real model. It recognises a few
# phrasings and calls the same tools a real model would.

_CJK = re.compile(r"[㐀-鿿]")


def _short(text: str, limit: int = 60) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    return (cut.rsplit(" ", 1)[0] if " " in cut[limit // 2:] else cut) + "…"


def _demo(messages, tools, language):
    last = messages[-1] if messages else {"role": "user", "content": ""}
    user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    zh = language.startswith("zh") or (language == "auto" and bool(_CJK.search(user)))
    tool_names = {t["name"] for t in tools or []}

    def say(text):
        for i in range(0, len(text), 3):
            yield {"type": "text", "text": text[i:i + 3]}
            time.sleep(0.008)
        yield {"type": "usage", "in": len(user) // 2 + 40, "out": len(text) // 2}

    if last["role"] == "tool":
        result = last["content"]
        name = last.get("name", "")
        if name == "remember":
            yield from say("记住了。以后回答会考虑这一点。" if zh else "Got it — I'll keep that in mind from now on.")
        elif name == "delegate_task":
            yield from say(("已经交给智能体去做，进度在「任务」里，完成后我会在这里告诉你。" if zh else
                            "Handed off to an agent. Track it under Tasks; I'll report back here when it's done."))
        elif name == "search_knowledge":
            head = result.strip().splitlines()[0] if result.strip() else ""
            yield from say(("在你的知识库里找到了相关内容：\n\n> " + head[:160]) if head and "no match" not in result else
                           ("知识库里没找到相关内容。可以在「知识」里添加文件夹或拖入文件。" if zh else
                            "Nothing relevant in your knowledge base yet. Add a folder or drop files under Knowledge."))
        else:
            yield from say(result[:200])
        return

    lower = user.lower()
    rem = re.match(r"^\s*(?:请)?(?:记住|记一下|remember(?: that)?)[:：,，\s]*(.+)", user, re.I | re.S)
    if rem and "remember" in tool_names:
        yield {"type": "tool_call", "id": "demo_1", "name": "remember", "args": {"fact": rem.group(1).strip()}}
        return
    if ("delegate_task" in tool_names and
            re.search(r"(帮我|替我|去).{0,6}(写|整理|调研|研究|做|生成|分析|查)|^(research|write|draft|analy[sz]e|build|summari[sz]e)\b", lower)):
        yield {"type": "tool_call", "id": "demo_2", "name": "delegate_task",
               "args": {"title": _short(user.strip()), "instructions": user.strip()}}
        return
    if "search_knowledge" in tool_names and re.search(r"知识库|笔记|文档|my notes|knowledge|docs?\b", lower):
        yield {"type": "tool_call", "id": "demo_3", "name": "search_knowledge", "args": {"query": user}}
        return
    if zh:
        text = ("你好！我现在运行在**演示模式**，还没连接真正的模型，所以只能做些固定的示范：\n\n"
                "- 说「记住 我喜欢简短的回答」，我会把它存进记忆\n"
                "- 说「帮我整理一份周报模板」，我会把它派给智能体当任务\n"
                "- 说「在知识库里找……」，我会检索你的知识库\n\n"
                "到「设置 → 模型」连接 OpenAI、Claude、DeepSeek 或本地 Ollama 后，我就能真正回答问题了。")
    else:
        text = ("Hi! I'm running in **demo mode** — no real model is connected yet, so I can only show the basics:\n\n"
                "- Say \"remember I like short answers\" and I'll save it to memory\n"
                "- Say \"research the best note-taking apps\" and I'll hand it to an agent as a task\n"
                "- Say \"search my notes for …\" and I'll look through your knowledge base\n\n"
                "Connect OpenAI, Claude, DeepSeek or a local Ollama under Settings → Model and I can really help.")
    yield from say(text)
