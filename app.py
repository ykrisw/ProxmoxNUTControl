import ipaddress, threading, json, os, secrets, subprocess, sys, time
from collections import deque
from pathlib import Path
from flask import Flask, request, render_template, abort
from werkzeug.security import check_password_hash, generate_password_hash
from control import Control, DRIVERS, rpc

app = Flask(__name__)
app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost", "[::1]"]
app.config["MAX_CONTENT_LENGTH"] = 16384
live = os.getenv("PNC_HOST") == "yes"
if live and __name__ != "__main__":
    app.config["TRUSTED_HOSTS"] = [os.environ["PNC_IP"]]
    app.config["LAN"] = (
        os.environ["PNC_IP"],
        os.environ["PNC_PORT"],
        ipaddress.IPv4Network(os.environ["PNC_CLIENTS"]),
    )


@app.before_request
def enforce_lan():
    if "LAN" in app.config:
        address, port, clients = app.config["LAN"]
        if not request.is_secure or request.host != f"{address}:{port}":
            abort(403)
        peer = ipaddress.ip_address(request.remote_addr)
        if str(peer) != address and peer not in clients:
            abort(403)


password = Path("/etc/pnc/admin") if live else Path(".demo/admin")
attempts = deque()
sessions = {}
auth_lock = threading.Lock()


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
    if request.headers.get(
        "Origin", request.host_url.rstrip("/")
    ) != request.host_url.rstrip("/"):
        abort(403)
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        abort(403)
    if not request.is_json:
        abort(415)
    try:
        data = request.get_json()
    except RecursionError:
        abort(400)
    with auth_lock:
        now = time.monotonic()
        if action == "login":
            while attempts and attempts[0] < now - 60:
                attempts.popleft()
            if len(attempts) >= 6:
                abort(429)
            attempts.append(now)
            if (
                not isinstance(data, str)
                or len(data) > 256
                or not check_password_hash(password.read_text().strip(), data)
            ):
                abort(401)
            attempts.pop()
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
            response = rpc(Control(".demo"), action, data)
            return response, 400 if "error" in response else 200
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
            timeout=640,
            check=True,
        )
        response = json.loads(result.stdout)
        return response, 400 if "error" in response else 200
    except subprocess.TimeoutExpired:
        return {"error": "timeout"}, 504
    except (
        RecursionError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
    ):
        return {"error": "helper"}, 400


if __name__ == "__main__" and sys.argv[1:] == ["password"]:
    from getpass import getpass
    from control import write

    password.parent.mkdir(mode=0o700, exist_ok=True)
    p = getpass("Admin password (12+): ")
    if not 12 <= len(p) <= 256 or p != getpass("Repeat: "):
        sys.exit("Invalid password")
    write(password, generate_password_hash(p, method="pbkdf2:sha256:1000000"))
