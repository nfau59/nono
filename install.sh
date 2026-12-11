#!/bin/sh
# One-line install:  curl -fsSL https://raw.githubusercontent.com/nfau59/nono/main/install.sh | sh
set -e
REPO="https://github.com/nfau59/nono/archive/refs/heads/main.zip"
PY=$(command -v python3 || true)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  echo "NONO needs Python 3.9 or newer: https://www.python.org/downloads/" >&2
  exit 1
fi
if command -v pipx >/dev/null 2>&1; then
  pipx install --force "$REPO"
elif command -v uv >/dev/null 2>&1; then
  uv tool install --force "$REPO"
else
  "$PY" -m pip install --user --upgrade "$REPO" || "$PY" -m pip install --user --upgrade --break-system-packages "$REPO"
  BIN=$("$PY" -c 'import sysconfig; print(sysconfig.get_path("scripts", f"{__import__("os").name}_user"))')
  case ":$PATH:" in *":$BIN:"*) ;; *) echo "Add $BIN to your PATH, or run:  $PY -m nono" ;; esac
fi
echo "Done. Start it with:  nono"
