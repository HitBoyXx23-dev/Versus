#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
export HOST=0.0.0.0
export PORT=5001
PY="python3"
if ! command -v "$PY" >/dev/null 2>&1; then PY="python"; fi
if ! "$PY" -c "import flask, requests, bs4, PIL" >/dev/null 2>&1; then "$PY" -m pip install -r requirements.txt; fi
"$PY" -m py_compile app.py
printf "Verus: http://127.0.0.1:5001\n"
"$PY" app.py
