"""Numbers for the dashboard."""
from __future__ import annotations

import time


def _day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def dashboard(db, days: int = 14) -> dict:
    now = time.time()
    since = now - days * 86400
    labels = [_day(now - (days - 1 - i) * 86400) for i in range(days)]
    series = {d: {"day": d, "messages": 0, "tokens_in": 0, "tokens_out": 0, "tasks": 0} for d in labels}

    for r in db.q("SELECT created FROM messages WHERE role='user' AND created>=?", (since,)):
        d = _day(r["created"])
        if d in series:
            series[d]["messages"] += 1
    for r in db.q("SELECT ts, tokens_in, tokens_out FROM usage WHERE ts>=?", (since,)):
        d = _day(r["ts"])
        if d in series:
            series[d]["tokens_in"] += r["tokens_in"]
            series[d]["tokens_out"] += r["tokens_out"]
    for r in db.q("SELECT created FROM tasks WHERE created>=?", (since,)):
        d = _day(r["created"])
        if d in series:
            series[d]["tasks"] += 1

    tasks = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM tasks GROUP BY status")}
    fb = db.one("SELECT SUM(rating>0) up, SUM(rating<0) down FROM messages WHERE rating!=0") or {}
    models = db.q("SELECT provider, model, SUM(tokens_in) tokens_in, SUM(tokens_out) tokens_out, COUNT(*) calls "
                  "FROM usage WHERE ts>=? GROUP BY provider, model ORDER BY tokens_in+tokens_out DESC LIMIT 6", (since,))
    agents = db.q("SELECT agent, COUNT(*) n, SUM(status='done') done FROM tasks GROUP BY agent ORDER BY n DESC")
    total = db.one("SELECT COALESCE(SUM(tokens_in),0) tin, COALESCE(SUM(tokens_out),0) tout FROM usage WHERE ts>=?", (since,))
    finished = sum(tasks.get(s, 0) for s in ("done", "failed"))
    return {
        "days": days,
        "series": list(series.values()),
        "totals": {
            "conversations": db.one("SELECT COUNT(*) n FROM conversations")["n"],
            "messages": sum(s["messages"] for s in series.values()),
            "tokens_in": total["tin"], "tokens_out": total["tout"],
            "memories": db.one("SELECT COUNT(*) n FROM memories")["n"],
            "docs": db.one("SELECT COUNT(*) n FROM kdocs")["n"],
            "lessons_active": db.one("SELECT COUNT(*) n FROM lessons WHERE status='active'")["n"],
            "lessons_proposed": db.one("SELECT COUNT(*) n FROM lessons WHERE status='proposed'")["n"],
        },
        "tasks": tasks,
        "task_success": (tasks.get("done", 0) / finished) if finished else None,
        "feedback": {"up": fb.get("up") or 0, "down": fb.get("down") or 0},
        "models": models,
        "agents": agents,
    }
