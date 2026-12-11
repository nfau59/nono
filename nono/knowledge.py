"""Personal knowledge base: folders of text files, indexed into SQLite full-text search."""
from __future__ import annotations

import html
import os
import re
import threading
import time

from .config import home
from .textindex import index_text, match_query, terms

TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".org", ".csv", ".json", ".yaml", ".yml", ".toml",
            ".html", ".htm", ".py", ".js", ".ts", ".go", ".rs", ".java", ".c", ".h", ".cpp", ".sh", ".sql"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".idea", ".vscode", "dist", "build"}
MAX_FILE = 2 * 1024 * 1024
CHUNK = 900


def notes_dir() -> str:
    path = os.path.join(home(), "knowledge")
    os.makedirs(path, exist_ok=True)
    return path


def _chunks(text: str) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out, cur = [], ""
    for p in paras:
        while len(p) > CHUNK:
            if cur:
                out.append(cur)
                cur = ""
            out.append(p[:CHUNK])
            p = p[CHUNK:]
        if len(cur) + len(p) + 2 > CHUNK and cur:
            out.append(cur)
            cur = p
        else:
            cur = (cur + "\n\n" + p) if cur else p
    if cur:
        out.append(cur)
    return out


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if path.lower().endswith((".html", ".htm")):
        text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
        text = re.sub(r"[ \t]+", " ", text)
    return text


class Knowledge:
    def __init__(self, db, config):
        self.db = db
        self.config = config
        self._lock = threading.Lock()

    def folders(self) -> list[str]:
        return [notes_dir()] + [os.path.expanduser(f) for f in self.config.get()["knowledge"]["folders"]]

    def _files(self):
        for root_dir in self.folders():
            if not os.path.isdir(root_dir):
                continue
            for root, dirs, files in os.walk(root_dir):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
                for name in files:
                    path = os.path.join(root, name)
                    if os.path.splitext(name)[1].lower() in TEXT_EXT:
                        try:
                            st = os.stat(path)
                        except OSError:
                            continue
                        if st.st_size <= MAX_FILE:
                            yield path, st

    def reindex(self) -> dict:
        """Incremental: only changed files are re-read; removed files are dropped."""
        with self._lock:
            known = {r["path"]: r for r in self.db.q("SELECT id,path,mtime,size FROM kdocs")}
            seen, added, updated = set(), 0, 0
            for path, st in self._files():
                seen.add(path)
                old = known.get(path)
                if old and old["mtime"] == st.st_mtime and old["size"] == st.st_size:
                    continue
                try:
                    text = _read(path)
                except OSError:
                    continue
                if old:
                    self._drop(old["id"])
                    updated += 1
                else:
                    added += 1
                title = os.path.basename(path)
                m = re.search(r"^#\s+(.+)$", text, re.M)
                if m:
                    title = m.group(1).strip()[:120]
                doc_id = self.db.x("INSERT INTO kdocs(path,title,mtime,size,indexed) VALUES(?,?,?,?,?)",
                                   (path, title, st.st_mtime, st.st_size, time.time()))
                for i, chunk in enumerate(_chunks(text)):
                    cid = self.db.x("INSERT INTO kchunks(doc_id,ord,text) VALUES(?,?,?)", (doc_id, i, chunk))
                    self.db.x("INSERT INTO kchunks_fts(rowid,body) VALUES(?,?)", (cid, index_text(title + " " + chunk)))
            removed = 0
            for path, row in known.items():
                if path not in seen:
                    self._drop(row["id"])
                    removed += 1
            return {"added": added, "updated": updated, "removed": removed, **self.counts()}

    def _drop(self, doc_id: int) -> None:
        ids = [r["id"] for r in self.db.q("SELECT id FROM kchunks WHERE doc_id=?", (doc_id,))]
        self.db.many("DELETE FROM kchunks_fts WHERE rowid=?", [(i,) for i in ids])
        self.db.x("DELETE FROM kchunks WHERE doc_id=?", (doc_id,))
        self.db.x("DELETE FROM kdocs WHERE id=?", (doc_id,))

    def counts(self) -> dict:
        return {"docs": self.db.one("SELECT COUNT(*) n FROM kdocs")["n"],
                "chunks": self.db.one("SELECT COUNT(*) n FROM kchunks")["n"]}

    def search(self, query: str, limit: int = 5) -> list[dict]:
        mq = match_query(query)
        if not mq:
            return []
        rows = self.db.q(
            "SELECT c.id, c.text, d.title, d.path, bm25(kchunks_fts) AS score FROM kchunks_fts f "
            "JOIN kchunks c ON c.id=f.rowid JOIN kdocs d ON d.id=c.doc_id "
            "WHERE kchunks_fts MATCH ? ORDER BY score LIMIT ?", (mq, limit))
        # Coverage only counts query words the knowledge base knows at all, so filler like
        # "how do I" doesn't dilute an otherwise exact match.
        wanted = {t for t in set(terms(query))
                  if self.db.one("SELECT rowid FROM kchunks_fts WHERE kchunks_fts MATCH ? LIMIT 1", ('"%s"' % t,))}
        for r in rows:
            have = set(terms(r["title"] + " " + r["text"]))
            r["coverage"] = round(len(wanted & have) / len(wanted), 3) if wanted else 0.0
        return rows

    def docs(self, limit: int = 200) -> list[dict]:
        return self.db.q("SELECT d.id,d.title,d.path,d.size,d.mtime,(SELECT COUNT(*) FROM kchunks c WHERE c.doc_id=d.id) chunks "
                         "FROM kdocs d ORDER BY d.mtime DESC LIMIT ?", (limit,))

    def add_note(self, name: str, content: str) -> str:
        base = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", os.path.basename(name or "")).strip() or "note.md"
        if os.path.splitext(base)[1].lower() not in TEXT_EXT:
            base += ".md"
        path = os.path.join(notes_dir(), base)
        stem, ext = os.path.splitext(path)
        n = 1
        while os.path.exists(path):
            n += 1
            path = "%s-%d%s" % (stem, n, ext)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        self.reindex()
        return path

    def remove_doc(self, doc_id: int) -> bool:
        """Only uploaded notes are deleted from disk; files in the user's own folders are just un-indexed."""
        row = self.db.one("SELECT path FROM kdocs WHERE id=?", (doc_id,))
        if not row:
            return False
        if os.path.dirname(os.path.abspath(row["path"])) == os.path.abspath(notes_dir()):
            try:
                os.remove(row["path"])
            except OSError:
                pass
        self._drop(doc_id)
        return True
