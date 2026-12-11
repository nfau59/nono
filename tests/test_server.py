import http.client
import json
import sys
import threading
import time

from helpers import TempHome

from nono.server import make_server


class ServerTest(TempHome):
    def setUp(self):
        super().setUp()
        self.httpd, self.app = make_server("127.0.0.1", 0, self.home)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        h = {"Content-Type": "application/json"} if body is not None else {}
        h.update(headers or {})
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        data = r.read().decode()
        c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data

    def test_state_and_static(self):
        s, state = self.req("GET", "/api/state")
        self.assertEqual(s, 200)
        self.assertFalse(state["config"]["onboarded"])
        self.assertTrue(any(a["id"] == "model" for a in state["agents"]))
        s, html = self.req("GET", "/")
        self.assertIn("app.js", html)
        s, html = self.req("GET", "/../../etc/passwd")
        self.assertIn("app.js", html)  # falls back to the app, never leaves the web folder

    def test_config_hides_key_and_cannot_set_token(self):
        self.req("POST", "/api/config", {"model": {"provider": "openai", "api_key": "sk-x"}, "server": {"token": "t"}})
        s, state = self.req("GET", "/api/state")
        self.assertNotIn("sk-x", json.dumps(state))
        self.assertEqual(self.app.config.get()["server"]["token"], "")

    def test_chat_stream(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("POST", "/api/chat", json.dumps({"text": "记住 我住在台北"}), {"Content-Type": "application/json"})
        raw = c.getresponse().read().decode()
        events = [json.loads(l[6:]) for l in raw.split("\n") if l.startswith("data: ")]
        self.assertEqual(events[-1]["type"], "done")
        s, mems = self.req("GET", "/api/memories")
        self.assertEqual(mems[0]["text"], "我住在台北")
        cid = events[0]["conversation_id"]
        s, conv = self.req("GET", "/api/conversations/%d" % cid)
        self.assertEqual([m["role"] for m in conv["messages"]], ["user", "assistant"])
        s, fb = self.req("POST", "/api/feedback", {"message_id": conv["messages"][1]["id"], "rating": -1, "comment": "更简短"})
        self.assertEqual(len(fb["proposed"]), 1)
        s, stats = self.req("GET", "/api/stats")
        self.assertEqual(stats["totals"]["messages"], 1)
        self.assertEqual(stats["feedback"]["down"], 1)

    def test_custom_agent_task_and_cancel(self):
        cmd = [sys.executable, "-c", "import sys,time; print('working on', sys.argv[1]); sys.stdout.flush(); time.sleep(float(sys.argv[2]) if len(sys.argv)>2 else 0)"]
        self.req("POST", "/api/config", {"agents": {"custom": [{"id": "py", "name": "Py", "cmd": cmd + ["{prompt}"]},
                                                               {"id": "slow", "name": "Slow", "cmd": cmd + ["{prompt}", "30"]}]}})
        s, task = self.req("POST", "/api/tasks", {"prompt": "hello task", "agent": "py"})
        self.assertEqual(task["agent"], "py")
        for _ in range(50):
            s, t = self.req("GET", "/api/tasks/%d" % task["id"])
            if t["status"] in ("done", "failed"):
                break
            time.sleep(0.1)
        self.assertEqual(t["status"], "done")
        self.assertIn("working on hello task", t["result"])
        s, slow = self.req("POST", "/api/tasks", {"prompt": "x", "agent": "slow"})
        time.sleep(0.5)
        self.req("POST", "/api/tasks/%d/cancel" % slow["id"], {})
        for _ in range(50):
            s, t = self.req("GET", "/api/tasks/%d" % slow["id"])
            if t["status"] not in ("queued", "running"):
                break
            time.sleep(0.1)
        self.assertEqual(t["status"], "cancelled")

    def test_knowledge_upload_and_search(self):
        s, r = self.req("POST", "/api/knowledge/upload", {"name": "plan.md", "content": "# Plan\n\nShip the onboarding guide first."})
        self.assertEqual(r["docs"], 1)
        s, hits = self.req("GET", "/api/knowledge/search?q=onboarding")
        self.assertEqual(hits[0]["title"], "Plan")
        s, k = self.req("GET", "/api/knowledge")
        self.assertEqual(len(k["items"]), 1)
        s, err = self.req("POST", "/api/knowledge/folders", {"path": "/definitely/not/here"})
        self.assertEqual(s, 400)

    def test_security_checks(self):
        s, _ = self.req("POST", "/api/config", {"user": {"name": "x"}}, {"Origin": "http://evil.example"})
        self.assertEqual(s, 403)
        s, _ = self.req("GET", "/api/state", headers={"Host": "evil.example:%d" % self.port})
        self.assertEqual(s, 401)  # DNS-rebinding style Host on loopback needs the token
        token = self.app.config.ensure_token()
        s, _ = self.req("GET", "/api/state", headers={"Host": "evil.example", "Authorization": "Bearer " + token})
        self.assertEqual(s, 200)
