"""HTTP server: JSON API, live event stream, and the web app."""
from __future__ import annotations

import ipaddress
import json
import mimetypes
import os
import queue
import re
import threading
import time
import urllib.parse
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, agents, stats
from .agents import Runner
from .assistant import Assistant
from .config import Config, home
from .db import DB
from .events import Bus
from .knowledge import Knowledge
from .memory import Memory
from .models import PRESETS, ModelError, Provider
from .reflect import Reflector

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


class App:
    def __init__(self, data_dir: str | None = None):
        if data_dir:
            os.environ["NONO_HOME"] = data_dir
        self.home = home()
        self.config = Config()
        self.db = DB(os.path.join(self.home, "nono.db"))
        self.bus = Bus()
        self.memory = Memory(self.db)
        self.knowledge = Knowledge(self.db, self.config)
        self.reflector = Reflector(self.db, self.bus, self.provider)
        self.assistant: Assistant | None = None
        self.runner = Runner(self.db, self.config, self.bus, self.provider, on_finish=lambda t: self.assistant.report_task(t))
        self.assistant = Assistant(self.db, self.config, self.memory, self.knowledge, self.reflector, self.runner, self.bus)
        threading.Thread(target=self._index_loop, daemon=True).start()

    def provider(self) -> Provider:
        return Provider(self.config.get())

    def _index_loop(self) -> None:
        while True:
            try:
                self.knowledge.reindex()
            except Exception:  # noqa: BLE001 - a bad file must not stop background indexing
                pass
            time.sleep(300)

    def state(self) -> dict:
        return {
            "version": __version__,
            "config": self.config.public(),
            "presets": PRESETS,
            "agents": agents.detect(self.config),
            "home": self.home,
            "counts": {
                "memories": self.db.one("SELECT COUNT(*) n FROM memories")["n"],
                "lessons_proposed": self.db.one("SELECT COUNT(*) n FROM lessons WHERE status='proposed'")["n"],
                "tasks_running": self.db.one("SELECT COUNT(*) n FROM tasks WHERE status IN ('queued','running')")["n"],
                **self.knowledge.counts(),
            },
        }


class HTTPError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _is_local(addr: str) -> bool:
    try:
        return ipaddress.ip_address(addr.split("%")[0]).is_loopback
    except ValueError:
        return False


ROUTES: list[tuple[str, re.Pattern, str]] = []


def route(method: str, pattern: str):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn.__name__))
        return fn
    return deco


class Handler(BaseHTTPRequestHandler):
    app: App = None  # set by make_server
    server_version = "nono/" + __version__
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    # -- plumbing ------------------------------------------------------------------------------
    def _authorized(self) -> bool:
        host = urllib.parse.urlsplit("//" + self.headers.get("Host", "")).hostname or ""
        if _is_local(self.client_address[0]) and (host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")):
            return True  # other Host names on loopback could be DNS rebinding, so they need the token
        token = self.app.config.get()["server"].get("token")
        if not token:
            return False
        sent = self.headers.get("Authorization", "").replace("Bearer ", "")
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        if "nono_token" in jar:
            sent = sent or jar["nono_token"].value
        return bool(sent) and sent == token

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 20 * 1024 * 1024:
            raise HTTPError(413, "too large")
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            raise HTTPError(400, "invalid json") from None

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        self.query = dict(urllib.parse.parse_qsl(parsed.query))
        if "token" in self.query and not path.startswith("/api/"):
            # Opening the phone link once stores the token in a cookie.
            self._send(302, b"", "text/plain", {"Location": "/",
                       "Set-Cookie": "nono_token=%s; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax" % self.query["token"]})
            return
        if not self._authorized():
            if path.startswith("/api/"):
                return self._json({"error": "unauthorized"}, 401)
            return self._send(401, _LOCKED.encode(), "text/html; charset=utf-8")
        try:
            if path.startswith("/api/"):
                if method != "GET" and self.headers.get("Origin") and not self._same_origin():
                    raise HTTPError(403, "cross-origin request refused")
                for m, rx, name in ROUTES:
                    match = rx.match(path)
                    if m == method and match:
                        return getattr(self, name)(*match.groups())
                raise HTTPError(404, "not found")
            if method != "GET":
                raise HTTPError(405, "method not allowed")
            self._static(path)
        except HTTPError as e:
            self._json({"error": str(e)}, e.code)
        except (ValueError, KeyError, TypeError) as e:
            self._json({"error": str(e)}, 400)
        except ModelError as e:
            self._json({"error": str(e)}, 502)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _same_origin(self) -> bool:
        origin = urllib.parse.urlsplit(self.headers.get("Origin", ""))
        return origin.netloc == self.headers.get("Host", "")

    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _static(self, path: str) -> None:
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.realpath(os.path.join(WEB, name))
        if not full.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(full):
            full = os.path.join(WEB, "index.html")  # client-side routes
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith(".webmanifest"):
            ctype = "application/manifest+json"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    def _sse_start(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def _sse(self, data: dict) -> None:
        self.wfile.write(("data: " + json.dumps(data, ensure_ascii=False, default=str) + "\n\n").encode())
        self.wfile.flush()

    # -- state & settings ----------------------------------------------------------------------
    @route("GET", "/api/health")
    def health(self):
        self._json({"ok": True, "version": __version__})

    @route("GET", "/api/state")
    def get_state(self):
        self._json(self.app.state())

    @route("POST", "/api/config")
    def set_config(self):
        patch = self._body()
        patch.pop("server", None)
        self.app.config.update(patch)
        self._json(self.app.state())

    @route("POST", "/api/model/test")
    def test_model(self):
        body = self._body()
        cfg = self.app.config.get()
        merged = dict(cfg["model"], **{k: v for k, v in body.items() if v not in (None,)})
        if (body.get("api_key") or "").strip("•") == "":
            merged["api_key"] = cfg["model"]["api_key"] if body.get("provider", cfg["model"]["provider"]) == cfg["model"]["provider"] else ""
        provider = Provider({"model": merged, "user": cfg["user"]})
        models: list[str] = []
        try:
            models = provider.list_models()
        except ModelError:
            if not provider.model:
                raise  # without a model name the listing error is the useful one (e.g. a bad key)
        if not provider.model and models:
            provider.model = _pick_model(models)
        started = time.time()
        text, usage = provider.complete("Reply with exactly: OK", "ping")
        self._json({"ok": True, "model": provider.model, "models": models[:200], "reply": text[:80],
                    "latency_ms": int((time.time() - started) * 1000)})

    # -- chat ----------------------------------------------------------------------------------
    @route("GET", "/api/conversations")
    def conversations(self):
        self._json(self.app.db.q(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) n FROM conversations c "
            "ORDER BY updated DESC LIMIT 200"))

    @route("GET", r"/api/conversations/(\d+)")
    def conversation(self, cid):
        conv = self.app.db.one("SELECT * FROM conversations WHERE id=?", (int(cid),))
        if not conv:
            raise HTTPError(404, "not found")
        msgs = self.app.db.q("SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (int(cid),))
        for m in msgs:
            m["meta"] = json.loads(m["meta"] or "{}")
        self._json({"conversation": conv, "messages": msgs})

    @route("DELETE", r"/api/conversations/(\d+)")
    def delete_conversation(self, cid):
        self.app.db.x("DELETE FROM messages WHERE conversation_id=?", (int(cid),))
        self.app.db.x("DELETE FROM conversations WHERE id=?", (int(cid),))
        self._json({"ok": True})

    @route("POST", "/api/chat")
    def chat(self):
        body = self._body()
        self._sse_start()
        try:
            for ev in self.app.assistant.chat(body.get("text", ""), body.get("conversation_id")):
                self._sse(ev)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:  # noqa: BLE001 - surface any failure in the chat instead of a dead stream
            try:
                self._sse({"type": "error", "message": "%s: %s" % (type(e).__name__, e)})
            except OSError:
                pass

    @route("POST", "/api/feedback")
    def feedback(self):
        body = self._body()
        self._json(self.app.reflector.feedback(int(body["message_id"]), int(body.get("rating", 0)), body.get("comment", "")))

    # -- tasks ---------------------------------------------------------------------------------
    @route("GET", "/api/tasks")
    def tasks(self):
        self._json(self.app.db.q("SELECT * FROM tasks ORDER BY id DESC LIMIT 200"))

    @route("POST", "/api/tasks")
    def new_task(self):
        body = self._body()
        prompt = (body.get("prompt") or "").strip()
        if not prompt:
            raise HTTPError(400, "empty task")
        self._json(self.app.runner.create(body.get("title") or prompt.splitlines()[0][:60], prompt, body.get("agent")))

    @route("GET", r"/api/tasks/(\d+)")
    def task(self, tid):
        row = self.app.runner.get(int(tid))
        if not row:
            raise HTTPError(404, "not found")
        row["log"] = self.app.runner.tail(int(tid))
        self._json(row)

    @route("POST", r"/api/tasks/(\d+)/(cancel|retry)")
    def task_action(self, tid, action):
        if action == "cancel":
            self.app.runner.cancel(int(tid))
            self._json({"ok": True})
        else:
            self._json(self.app.runner.retry(int(tid)))

    # -- knowledge -----------------------------------------------------------------------------
    @route("GET", "/api/knowledge")
    def knowledge(self):
        k = self.app.knowledge
        self._json({"folders": k.folders(), "items": k.docs(), **k.counts()})

    @route("POST", "/api/knowledge/folders")
    def knowledge_folders(self):
        body = self._body()
        folders = list(self.app.config.get()["knowledge"]["folders"])
        path = (body.get("path") or "").strip()
        if body.get("remove"):
            folders = [f for f in folders if f != path]
        elif path:
            if not os.path.isdir(os.path.expanduser(path)):
                raise HTTPError(400, "folder not found: " + path)
            if path not in folders:
                folders.append(path)
        self.app.config.update({"knowledge": {"folders": folders}})
        self._json(self.app.knowledge.reindex())

    @route("POST", "/api/knowledge/reindex")
    def knowledge_reindex(self):
        self._json(self.app.knowledge.reindex())

    @route("POST", "/api/knowledge/upload")
    def knowledge_upload(self):
        body = self._body()
        path = self.app.knowledge.add_note(body.get("name", "note.md"), body.get("content", ""))
        self._json({"path": path, **self.app.knowledge.counts()})

    @route("DELETE", r"/api/knowledge/docs/(\d+)")
    def knowledge_delete(self, doc_id):
        self._json({"ok": self.app.knowledge.remove_doc(int(doc_id))})

    @route("GET", "/api/knowledge/search")
    def knowledge_search(self):
        self._json(self.app.knowledge.search(self.query.get("q", ""), 10))

    # -- memory & lessons ----------------------------------------------------------------------
    @route("GET", "/api/memories")
    def memories(self):
        self._json(self.app.memory.list(self.query.get("q", "")))

    @route("POST", "/api/memories")
    def add_memory(self):
        body = self._body()
        self._json(self.app.memory.add(body.get("text", ""), "user", bool(body.get("pinned"))))

    @route("POST", r"/api/memories/(\d+)")
    def edit_memory(self, mid):
        body = self._body()
        row = self.app.memory.update(int(mid), body.get("text"), body.get("pinned"))
        if not row:
            raise HTTPError(404, "not found")
        self._json(row)

    @route("DELETE", r"/api/memories/(\d+)")
    def delete_memory(self, mid):
        self.app.memory.delete(int(mid))
        self._json({"ok": True})

    @route("GET", "/api/lessons")
    def lessons(self):
        self._json(self.app.reflector.list())

    @route("POST", r"/api/lessons/(\d+)")
    def lesson(self, lid):
        body = self._body()
        if "text" in body:
            self.app.reflector.edit(int(lid), body["text"])
        row = self.app.reflector.decide(int(lid), body["status"]) if body.get("status") else \
            self.app.db.one("SELECT * FROM lessons WHERE id=?", (int(lid),))
        self._json(row)

    @route("POST", "/api/lessons")
    def add_lesson(self):
        body = self._body()
        row = self.app.reflector.propose(body.get("text", ""), "user")
        if row and body.get("active", True):
            row = self.app.reflector.decide(row["id"], "active")
        self._json(row or {})

    @route("POST", "/api/reflect")
    def reflect(self):
        self._json(self.app.reflector.reflect())

    # -- dashboard & live events ---------------------------------------------------------------
    @route("GET", "/api/stats")
    def get_stats(self):
        self._json(stats.dashboard(self.app.db, max(1, min(int(self.query.get("days", 14)), 90))))

    @route("GET", "/api/events")
    def events(self):
        q = self.app.bus.subscribe()
        self._sse_start()
        try:
            self._sse({"kind": "hello"})
            while True:
                try:
                    ev = q.get(timeout=20)
                    self._sse(ev)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
        except OSError:
            pass
        finally:
            self.app.bus.unsubscribe(q)


def _pick_model(models: list[str]) -> str:
    prefs = ("sonnet", "mini", "chat", "flash", "instruct", "qwen", "llama")
    for p in prefs:
        for m in models:
            if p in m.lower() and "embed" not in m.lower():
                return m
    return models[0]


_LOCKED = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>NONO</title><style>body{font:16px system-ui;display:grid;place-items:center;height:100vh;margin:0;background:#f6f5f2}
form{display:flex;gap:8px}input{padding:10px 12px;border:1px solid #ccc;border-radius:10px;font:inherit}
button{padding:10px 16px;border:0;border-radius:10px;background:#111;color:#fff;font:inherit}</style>
<form onsubmit="location='/?token='+encodeURIComponent(this.t.value);return false">
<input name=t placeholder="Access token" autofocus><button>→</button></form>"""


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(host: str = "127.0.0.1", port: int = 8130, data_dir: str | None = None) -> tuple[Server, App]:
    app = App(data_dir)
    handler = type("BoundHandler", (Handler,), {"app": app})
    return Server((host, port), handler), app
