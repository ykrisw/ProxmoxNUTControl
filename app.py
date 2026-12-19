import json, os, secrets, subprocess, sys, time
from collections import deque
from pathlib import Path
from flask import Flask, request, render_template, abort
from werkzeug.security import check_password_hash, generate_password_hash
from control import Control, DRIVERS

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16384
live = os.getenv("PNC_HOST") == "yes"
password = Path("/etc/pnc/admin") if live else Path(".demo/admin")
attempts = deque()
sessions = {}


@app.after_request
def secure(r):
    r.headers.update(
        {
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return r


@app.get("/")
def index():
    return render_template("index.html", demo=not live, drivers=DRIVERS)


@app.post("/api/<action>")
def api(action):
    if not request.is_json:
        abort(415)
    data = request.get_json()
    now = time.monotonic()
    if action == "login":
        while attempts and attempts[0] < now - 60:
            attempts.popleft()
        if len(attempts) >= 6:
            abort(429)
        attempts.append(now)
        if not isinstance(data, str) or not check_password_hash(
            password.read_text().strip(), data
        ):
            abort(401)
        token = secrets.token_urlsafe(32)
        sessions.clear()
        sessions[token] = now + 1800
        return dict(token=token)
    token = request.headers.get("X-Session")
    if now >= sessions.get(token, 0):
        abort(401)
    if action == "logout":
        sessions.clear()
        return {}
    try:
        if not live:
            return Control(".demo").request(action, data)
        result = subprocess.run(
            [
                "/usr/bin/sudo",
                "-n",
                "/usr/bin/python3",
                "-I",
                "/opt/pnc/control.py",
                "rpc",
            ],
            input=json.dumps([action, data]),
            text=True,
            capture_output=True,
            timeout=300,
            check=True,
        )
        return json.loads(result.stdout)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        return {"error": "operation failed"}, 400


if __name__ == "__main__" and sys.argv[1:] == ["password"]:
    from getpass import getpass
    from control import write

    password.parent.mkdir(mode=0o700, exist_ok=True)
    p = getpass("Admin password (12+): ")
    if len(p) < 12 or p != getpass("Repeat: "):
        sys.exit("Invalid password")
    write(password, generate_password_hash(p, method="pbkdf2:sha256:1000000"))
