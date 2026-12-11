"""Command line: `nono` starts the workbench and opens it in the browser."""
from __future__ import annotations

import argparse
import errno
import os
import socket
import sys
import threading
import time
import webbrowser

from . import __version__

DEFAULT_PORT = 8130


def _lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def serve(args) -> None:
    from .server import make_server

    port = args.port
    for attempt in range(20):
        try:
            httpd, app = make_server(args.host, port, args.data)
            break
        except OSError as e:
            if e.errno != errno.EADDRINUSE or args.port == 0 or attempt == 19:
                raise
            port += 1
    port = httpd.server_address[1]
    if args.port_file:
        with open(args.port_file, "w") as f:
            f.write(str(port))
    local = "http://127.0.0.1:%d" % port
    print("NONO %s is running → %s" % (__version__, local))
    print("Data: %s" % app.home)
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        token = app.config.ensure_token()
        print("On your phone (same network): http://%s:%d/?token=%s" % (_lan_ip(), port, token))
    parent = os.environ.get("NONO_PARENT_PID")
    if parent:
        # Started by the desktop app: quit with it, even if it is force-closed.
        def watch():
            while True:
                time.sleep(2)
                if os.getppid() != int(parent):
                    os._exit(0)
        threading.Thread(target=watch, daemon=True).start()
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(local)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nBye.")


def doctor(args) -> None:
    from .agents import detect
    from .config import Config, home
    from .models import ModelError, Provider

    if args.data:
        os.environ["NONO_HOME"] = args.data
    ok = sys.version_info >= (3, 9)
    print("%s Python %s" % ("✓" if ok else "✗ needs 3.9+,", sys.version.split()[0]))
    print("✓ Data folder %s" % home())
    cfg = Config().get()
    p = Provider(cfg)
    try:
        text, _ = p.complete("Reply with exactly: OK", "ping")
        print("✓ Model %s / %s replied: %s" % (p.name, p.model, text.strip()[:40]))
    except ModelError as e:
        print("✗ Model %s / %s: %s" % (p.name, p.model, e))
    for a in detect(Config()):
        if a["kind"] != "builtin":
            print("%s Agent %s %s" % ("✓" if a["available"] else "·", a["name"], a["path"]))


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="nono", description="NONO — your local-first personal assistant workbench.")
    parser.add_argument("--version", action="version", version="nono " + __version__)
    sub = parser.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="start the workbench (default)")
    for p in (parser, s):
        p.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to reach it from your phone (token protected)")
        p.add_argument("--port", type=int, default=DEFAULT_PORT)
        p.add_argument("--data", default=None, help="data folder (default ~/.nono or $NONO_HOME)")
        p.add_argument("--no-browser", action="store_true")
        p.add_argument("--port-file", default=None, help=argparse.SUPPRESS)
    d = sub.add_parser("doctor", help="check Python, model connection and installed agents")
    d.add_argument("--data", default=None)
    args = parser.parse_args(argv)
    if args.cmd == "doctor":
        doctor(args)
    else:
        serve(args)


if __name__ == "__main__":
    main()
