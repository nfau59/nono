import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TempHome(unittest.TestCase):
    """Each test gets its own NONO_HOME so nothing touches the real ~/.nono."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="nono-test-")
        self._old = os.environ.get("NONO_HOME")
        os.environ["NONO_HOME"] = self.home

    def tearDown(self):
        if self._old is None:
            os.environ.pop("NONO_HOME", None)
        else:
            os.environ["NONO_HOME"] = self._old
        shutil.rmtree(self.home, ignore_errors=True)


class FakeModelServer:
    """Replays canned server-sent-event streams and records every request body."""

    def __init__(self, responses):
        self.responses = list(responses)  # list of lists of SSE "data" payloads (dict or str)
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = json.dumps({"data": [{"id": "fake-small"}, {"id": "fake-large"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                outer.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": json.loads(self.rfile.read(n))})
                events = outer.responses.pop(0) if outer.responses else []
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for ev in events:
                    if isinstance(ev, tuple):  # (event name, data) for Anthropic
                        self.wfile.write(("event: %s\ndata: %s\n\n" % (ev[0], json.dumps(ev[1]))).encode())
                    else:
                        self.wfile.write(("data: %s\n\n" % (ev if isinstance(ev, str) else json.dumps(ev))).encode())
                self.wfile.flush()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
