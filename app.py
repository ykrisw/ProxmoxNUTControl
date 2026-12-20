import hmac
import lan
import ipaddress, threading, json, os, secrets, subprocess, sys, time
from collections import deque
from pathlib import Path
from flask import Flask, request, render_template, abort
from werkzeug.security import check_password_hash, generate_password_hash
from control import change_password, Control, DRIVERS, SERIAL, SYSTEMS, rpc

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


def session_path(token, credential):
    root = Path("/var/lib/pnc-sessions") if live else password.parent / "sessions"
    root.mkdir(mode=0o700, exist_ok=True)
    return root / hmac.digest(credential.encode(), token.encode(), "sha256").hex()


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
    return render_template(
        "index.html",
        demo=not live,
        drivers=DRIVERS,
        serial_drivers=SERIAL,
        systems=SYSTEMS,
    )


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
    if action == "save":
        request.max_content_length = 24576
    try:
        data = request.get_json()
    except RecursionError:
        abort(400)
    with auth_lock:
        now = time.monotonic()
        if action in ("login", "password"):
            while attempts and attempts[0] < now - 60:
                attempts.popleft()
            if len(attempts) >= 6:
                abort(429)
        if action == "login":
            attempts.append(now)
            credential = password.read_text().strip() if isinstance(data, str) else ""
            if (
                not isinstance(data, str)
                or not data or len(data) > 256
                or not check_password_hash(credential, data)
            ):
                abort(401)
            attempts.pop()
            token = secrets.token_urlsafe(32)
            session_path(token, credential).touch(mode=0o600, exist_ok=False)
            return dict(token=token)
        token = request.headers.get("X-Session")
        if not token or len(token) != 43:
            abort(401)
        session = session_path(token, password.read_text().strip())
        if not session.is_file():
            abort(401)
        if action == "password":
            attempts.append(now)
            try:
                if live:
                    response = json.loads(subprocess.run(
                        ["/usr/bin/sudo", "-n", "/usr/bin/python3", "-I",
                         "/opt/pnc/control.py", "rpc"],
                        input=json.dumps([action, data]), text=True,
                        capture_output=True, timeout=15, check=True,
                    ).stdout)
                else:
                    response = change_password(data, password, False)
            except (OSError, ValueError, subprocess.SubprocessError):
                return {"error": "helper"}, 500
            if response.get("changed") is True:
                attempts.pop()
                return response
            return response, 400
        if action == "logout":
            session.unlink()
            return {}
    try:
        if not live:
            response = rpc(Control(".demo"), action, data)
            if (
                action == "status"
                and "tls" not in response
                and Path(".demo/server.crt").is_file()
            ):
                response["tls"] = dict(
                    expires=lan.expiry(Path(".demo")), renewal="demo"
                )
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
        if action == "status" and "config" in response:
            response["tls"] = lan.diagnostics()
            response["host"] = os.getenv("PNC_IP", request.host.split(":")[0])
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
    p = getpass("Hasło administratora / Admin password: ")
    if not p:
        sys.exit("Hasło nie może być puste. / Password cannot be empty.")
    if len(p) > 256:
        sys.exit("Maksymalnie 256 znaków. / Maximum 256 characters.")
    if p != getpass("Powtórz / Repeat: "):
        sys.exit("Hasła różnią się. / Passwords do not match.")
    write(password, generate_password_hash(p, method="pbkdf2:sha256:1000000"))
