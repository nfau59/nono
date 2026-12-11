import os
import time
import unittest

from helpers import TempHome

from nono.config import Config
from nono.db import DB
from nono.events import Bus
from nono.knowledge import Knowledge
from nono.memory import Memory
from nono.reflect import Reflector
from nono.textindex import match_query, terms


class TextIndexTest(unittest.TestCase):
    def test_cjk_bigrams_and_words(self):
        self.assertEqual(terms("周报模板 weekly"), ["周报", "报模", "模板", "weekly"])
        self.assertIn('"周报"', match_query("我的周报"))
        self.assertEqual(match_query("the a"), "")


class ConfigTest(TempHome):
    def test_secrets_are_masked_and_kept(self):
        c = Config()
        c.update({"model": {"provider": "openai", "api_key": "sk-secret"}})
        self.assertNotIn("sk-secret", str(c.public()))
        c.update({"model": {"provider": "openai", "api_key": "••••••••", "model": "m"}})
        self.assertEqual(Config().get()["model"]["api_key"], "sk-secret")

    def test_switching_provider_drops_the_old_key(self):
        c = Config()
        c.update({"model": {"provider": "openai", "api_key": "sk-secret"}})
        c.update({"model": {"provider": "deepseek"}})
        self.assertEqual(c.get()["model"]["api_key"], "")

    def test_file_is_private(self):
        c = Config()
        c.update({"user": {"name": "x"}})
        if os.name == "posix":
            self.assertEqual(os.stat(c.path).st_mode & 0o777, 0o600)


class MemoryTest(TempHome):
    def test_add_dedupe_search_update(self):
        m = Memory(DB(os.path.join(self.home, "t.db")))
        a = m.add("我喜欢简短的回答")
        self.assertEqual(m.add("我喜欢简短的回答。")["id"], a["id"])
        m.add("I live in Taipei")
        self.assertEqual(m.list("简短")[0]["id"], a["id"])
        m.update(a["id"], text="我喜欢先给结论", pinned=True)
        self.assertEqual(m.list("结论")[0]["text"], "我喜欢先给结论")
        self.assertEqual(m.relevant("anything")[0]["id"], a["id"])
        m.delete(a["id"])
        self.assertEqual(m.list("结论"), [])


class KnowledgeTest(TempHome):
    def test_index_search_incremental(self):
        cfg = Config()
        folder = os.path.join(self.home, "notes")
        os.makedirs(os.path.join(folder, ".git"))
        with open(os.path.join(folder, "weekly.md"), "w", encoding="utf-8") as f:
            f.write("# 周报写法\n\n先写结论，再写数据和风险。")
        with open(os.path.join(folder, ".git", "x.md"), "w", encoding="utf-8") as f:
            f.write("secret 周报")
        with open(os.path.join(folder, "img.png"), "wb") as f:
            f.write(b"\x89PNG")
        cfg.update({"knowledge": {"folders": [folder]}})
        k = Knowledge(DB(os.path.join(self.home, "t.db")), cfg)
        r = k.reindex()
        self.assertEqual((r["added"], r["docs"]), (1, 1))
        hits = k.search("周报怎么写")
        self.assertEqual(hits[0]["title"], "周报写法")
        self.assertGreater(hits[0]["coverage"], 0.3)
        self.assertEqual(k.reindex()["added"], 0)  # unchanged files are skipped
        path = k.add_note("../evil.md", "uploaded note about budgets")
        self.assertTrue(path.startswith(os.path.join(self.home, "knowledge")))
        self.assertEqual(k.search("budgets")[0]["path"], path)
        doc = next(d for d in k.docs() if d["path"] == path)
        k.remove_doc(doc["id"])
        self.assertFalse(os.path.exists(path))
        os.remove(os.path.join(folder, "weekly.md"))
        self.assertEqual(k.reindex()["removed"], 1)


class ReflectTest(TempHome):
    def test_negative_feedback_proposes_a_lesson_that_needs_approval(self):
        db = DB(os.path.join(self.home, "t.db"))
        cfg = Config()
        from nono.models import Provider
        r = Reflector(db, Bus(), lambda: Provider(cfg.get()))
        cid = db.x("INSERT INTO conversations(title,created,updated) VALUES('t',?,?)", (time.time(), time.time()))
        mid = db.add_message(cid, "assistant", "long answer")
        out = r.feedback(mid, -1, "先给结论")
        self.assertEqual(len(out["proposed"]), 1)
        self.assertEqual(r.active(), [])
        r.decide(out["proposed"][0]["id"], "active")
        self.assertEqual(r.active(), ["先给结论"])
        r.decide(out["proposed"][0]["id"], "paused")
        self.assertEqual(r.active(), [])
        self.assertEqual(r.feedback(mid, -1, "先给结论")["proposed"], [])  # no duplicates


if __name__ == "__main__":
    unittest.main()
