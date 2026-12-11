"""Agents do longer jobs in the background.

NONO detects coding/agent CLIs that are already installed (Claude Code, Codex, Gemini CLI,
opencode) and also accepts any custom command. With none installed, the connected model
itself works on the task, so tasks always work.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time

from .config import home

KNOWN = [
    {"id": "claude", "name": "Claude Code", "bin": "claude", "cmd": ["claude", "-p", "{prompt}"]},
    {"id": "codex", "name": "Codex", "bin": "codex", "cmd": ["codex", "exec", "--skip-git-repo-check", "{prompt}"]},
    {"id": "gemini", "name": "Gemini CLI", "bin": "gemini", "cmd": ["gemini", "-p", "{prompt}"]},
    {"id": "opencode", "name": "opencode", "bin": "opencode", "cmd": ["opencode", "run", "{prompt}"]},
]
EXTRA_PATHS = ["~/.local/bin", "~/.npm-global/bin", "~/.bun/bin", "~/.volta/bin", "/opt/homebrew/bin", "/usr/local/bin"]
MAX_PARALLEL = 2
TASK_SYSTEM = ("You are an autonomous agent working on a task for the user. Work it through, then finish with a "
               "clear, self-contained result the user can read on its own. Answer in the user's language.")


def search_path() -> str:
    extra = [os.path.expanduser(p) for p in EXTRA_PATHS]
    parts = os.environ.get("PATH", "").split(os.pathsep)
    return os.pathsep.join(parts + [p for p in extra if p not in parts])


def detect(config) -> list[dict]:
    cfg = config.get()["agents"]
    path = search_path()
    found = []
    for a in KNOWN:
        exe = shutil.which(a["bin"], path=path)
        found.append({"id": a["id"], "name": a["name"], "available": bool(exe), "path": exe or "", "kind": "cli"})
    for c in cfg.get("custom") or []:
        if c.get("id") and c.get("cmd"):
            found.append({"id": c["id"], "name": c.get("name") or c["id"], "available": True, "path": "", "kind": "custom"})
    found.append({"id": "model", "name": "model", "available": True, "path": "", "kind": "builtin"})
    return found


def choose(config, wanted: str | None = None) -> str:
    agents = {a["id"]: a for a in detect(config) if a["available"]}
    for candidate in (wanted, config.get()["agents"].get("default")):
        if candidate and candidate != "auto" and candidate in agents:
            return candidate
    for a in KNOWN:
        if a["id"] in agents:
            return a["id"]
    return "model"


class Runner:
    def __init__(self, db, config, bus, provider_factory, on_finish=None):
        self.db = db
        self.config = config
        self.bus = bus
        self.provider_factory = provider_factory
        self.on_finish = on_finish
        self._procs: dict[int, subprocess.Popen] = {}
        self._cancelled: set[int] = set()
        self._slots = threading.Semaphore(MAX_PARALLEL)
        self._lock = threading.Lock()
        # Tasks that were running when the app quit can't be resumed.
        db.x("UPDATE tasks SET status='failed', result='Interrupted: NONO was closed while this was running.' "
             "WHERE status IN ('queued','running')")

    def log_path(self, task_id: int) -> str:
        d = os.path.join(home(), "tasks")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "%d.log" % task_id)

    def create(self, title: str, prompt: str, agent: str | None = None, conversation_id: int | None = None) -> dict:
        agent_id = choose(self.config, agent)
        tid = self.db.x("INSERT INTO tasks(title,prompt,agent,status,conversation_id,created) VALUES(?,?,?,?,?,?)",
                        ((title or prompt)[:120], prompt, agent_id, "queued", conversation_id, time.time()))
        self._publish(tid)
        threading.Thread(target=self._run, args=(tid,), daemon=True).start()
        return self.get(tid)

    def get(self, tid: int):
        return self.db.one("SELECT * FROM tasks WHERE id=?", (tid,))

    def tail(self, tid: int, limit: int = 12000) -> str:
        try:
            with open(self.log_path(tid), encoding="utf-8", errors="replace") as f:
                text = f.read()
            return text[-limit:]
        except OSError:
            return ""

    def cancel(self, tid: int) -> bool:
        with self._lock:
            self._cancelled.add(tid)
            proc = self._procs.get(tid)
        if proc and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (OSError, AttributeError):
                proc.terminate()
        row = self.get(tid)
        if row and row["status"] == "queued":
            self._finish(tid, "cancelled", "")
        return True

    def retry(self, tid: int):
        row = self.get(tid)
        if not row:
            return None
        return self.create(row["title"], row["prompt"], row["agent"], row["conversation_id"])

    # -- internals -----------------------------------------------------------------------------
    def _publish(self, tid: int) -> None:
        row = self.get(tid)
        if row:
            self.bus.publish("task", task=row)

    def _finish(self, tid: int, status: str, result: str) -> None:
        self.db.x("UPDATE tasks SET status=?, result=?, finished=? WHERE id=?", (status, result[-8000:], time.time(), tid))
        self._publish(tid)
        if self.on_finish:
            try:
                self.on_finish(self.get(tid))
            except Exception:  # reporting back must never break the runner
                pass

    def _run(self, tid: int) -> None:
        with self._slots:
            if tid in self._cancelled:
                return
            row = self.get(tid)
            self.db.x("UPDATE tasks SET status='running', started=? WHERE id=?", (time.time(), tid))
            self._publish(tid)
            try:
                if row["agent"] == "model":
                    status, result = self._run_model(row)
                else:
                    status, result = self._run_cli(row)
            except Exception as e:  # noqa: BLE001 - any failure becomes a readable task result
                status, result = "failed", "%s: %s" % (type(e).__name__, e)
            if tid in self._cancelled:
                status = "cancelled"
            self._finish(tid, status, result)

    def _command(self, agent_id: str, prompt: str) -> list[str]:
        cfg = self.config.get()["agents"]
        spec = next((a for a in KNOWN if a["id"] == agent_id), None)
        cmd = list(spec["cmd"]) if spec else None
        if spec is None:
            custom = next((c for c in cfg.get("custom") or [] if c.get("id") == agent_id), None)
            if not custom:
                raise RuntimeError("unknown agent %s" % agent_id)
            cmd = list(custom["cmd"]) if isinstance(custom["cmd"], list) else custom["cmd"].split()
        extra = (cfg.get("args") or {}).get(agent_id) or []
        if isinstance(extra, str):
            extra = extra.split()
        if extra:
            cmd = cmd[:-1] + list(extra) + cmd[-1:] if cmd and cmd[-1] == "{prompt}" else cmd + list(extra)
        if "{prompt}" not in cmd:
            cmd.append("{prompt}")
        exe = shutil.which(cmd[0], path=search_path())
        if exe:
            cmd[0] = exe
        return [prompt if part == "{prompt}" else part for part in cmd]

    def _run_cli(self, row) -> tuple[str, str]:
        workdir = os.path.expanduser(self.config.get()["agents"].get("workdir") or "~/nono-workspace")
        os.makedirs(workdir, exist_ok=True)
        cmd = self._command(row["agent"], row["prompt"])
        env = dict(os.environ, PATH=search_path(), NONO_TASK_ID=str(row["id"]))
        lines: list[str] = []
        with open(self.log_path(row["id"]), "w", encoding="utf-8") as log:
            proc = subprocess.Popen(cmd, cwd=workdir, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1,
                                    start_new_session=True)
            with self._lock:
                self._procs[row["id"]] = proc
            last = 0.0
            for line in proc.stdout:
                log.write(line)
                log.flush()
                lines.append(line)
                if time.time() - last > 1.0:
                    last = time.time()
                    self.bus.publish("task_log", id=row["id"], line=line.rstrip()[-300:])
            code = proc.wait()
            proc.stdout.close()
            with self._lock:
                self._procs.pop(row["id"], None)
        output = "".join(lines).strip()
        return ("done" if code == 0 else "failed"), (output or "exit code %d" % code)

    def _run_model(self, row) -> tuple[str, str]:
        provider = self.provider_factory()
        if provider.kind == "demo":
            text = ("（演示模式）这是任务「%s」的示范结果。连接真实模型或安装 Claude Code / Codex 后，"
                    "智能体会真正完成它。" % row["title"]) if any("一" <= ch <= "鿿" for ch in row["prompt"]) else (
                    "(Demo mode) This is a sample result for \"%s\". Connect a real model or install Claude Code / "
                    "Codex and an agent will actually do the work." % row["title"])
            time.sleep(1.2)
            usage = {"in": 0, "out": 0}
        else:
            text, usage = provider.complete(TASK_SYSTEM, row["prompt"])
        self.db.add_usage("task", provider.name, provider.model, usage["in"], usage["out"])
        with open(self.log_path(row["id"]), "w", encoding="utf-8") as log:
            log.write(text)
        return "done", text
