#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="$PWD/.venv/bin:$PATH"
unset PNC_HOST
if [[ ! -f .demo/admin ]]; then
  python -c 'import secrets,app; from control import write; app.password.parent.mkdir(mode=0o700,exist_ok=True); write(app.password,app.generate_password_hash(secrets.token_urlsafe(32)))'
  echo 'Set a personal demo password with .venv/bin/python app.py password'
fi
python -I lan.py demo
python control.py demo &
guard=$!
trap 'kill "$guard" 2>/dev/null || true' EXIT
gunicorn --certfile .demo/server.crt --keyfile .demo/server.key --bind 127.0.0.1:8099 --workers 1 --timeout 320 app:app
