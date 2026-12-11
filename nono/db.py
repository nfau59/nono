"""SQLite storage. One shared connection guarded by a lock is plenty for a personal app."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL DEFAULT '', created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL, role TEXT NOT NULL,
  content TEXT NOT NULL DEFAULT '', meta TEXT NOT NULL DEFAULT '{}', rating INTEGER NOT NULL DEFAULT 0, created REAL);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS usage(
  id INTEGER PRIMARY KEY, ts REAL, kind TEXT, provider TEXT, model TEXT,
  tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, title TEXT, prompt TEXT, agent TEXT, status TEXT,
  conversation_id INTEGER, created REAL, started REAL, finished REAL, result TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS memories(
  id INTEGER PRIMARY KEY, text TEXT NOT NULL, pinned INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL DEFAULT 'user', created REAL, updated REAL);
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(body);
CREATE TABLE IF NOT EXISTS kdocs(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE, title TEXT, mtime REAL, size INTEGER, indexed REAL);
CREATE TABLE IF NOT EXISTS kchunks(
  id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL, ord INTEGER, text TEXT);
CREATE INDEX IF NOT EXISTS kchunks_doc ON kchunks(doc_id);
CREATE VIRTUAL TABLE IF NOT EXISTS kchunks_fts USING fts5(body);
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY, message_id INTEGER, rating INTEGER, comment TEXT NOT NULL DEFAULT '', created REAL);
CREATE TABLE IF NOT EXISTS lessons(
  id INTEGER PRIMARY KEY, text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'proposed',
  evidence TEXT NOT NULL DEFAULT '', created REAL, decided REAL);
"""


class DB:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)

    def q(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql: str, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args=()) -> int:
        with self._lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    def many(self, sql: str, rows) -> None:
        with self._lock:
            self.conn.executemany(sql, rows)
            self.conn.commit()

    # Small helpers shared by several modules -------------------------------------------------
    def add_usage(self, kind: str, provider: str, model: str, tokens_in: int, tokens_out: int) -> None:
        if tokens_in or tokens_out:
            self.x("INSERT INTO usage(ts,kind,provider,model,tokens_in,tokens_out) VALUES(?,?,?,?,?,?)",
                   (time.time(), kind, provider, model, int(tokens_in or 0), int(tokens_out or 0)))

    def add_message(self, conversation_id: int, role: str, content: str, meta: dict | None = None) -> int:
        now = time.time()
        mid = self.x("INSERT INTO messages(conversation_id,role,content,meta,created) VALUES(?,?,?,?,?)",
                     (conversation_id, role, content, json.dumps(meta or {}, ensure_ascii=False), now))
        self.x("UPDATE conversations SET updated=? WHERE id=?", (now, conversation_id))
        return mid
