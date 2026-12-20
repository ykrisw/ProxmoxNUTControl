"""Generate a dedicated HTTPS identity and a validated Gunicorn environment."""

import base64, datetime, grp, hashlib, time
import ipaddress
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import http.client

ROOT = Path("/etc/pnc")
PRIVATE = tuple(
    map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
)


def validate(address, port, clients):
    ip = ipaddress.IPv4Address(address)
    network = ipaddress.IPv4Network(clients)
    if not any(ip in n for n in PRIVATE) or not any(
        network.subnet_of(n) for n in PRIVATE
    ):
        raise ValueError("Use RFC1918 IPv4 addresses only")
    if (
        not port.isascii()
        or not port.isdecimal()
        or str(int(port)) != port
        or not 1024 <= int(port) <= 65535
        or int(port) in (3493, 8006)
    ):
        raise ValueError("Invalid or reserved HTTPS port")
    return str(ip), port, str(network)


def check(address, port, clients):
    address, port, clients = validate(address, port, clients)
    addresses = json.loads(
        subprocess.check_output(["ip", "-j", "-4", "address", "show", "up"])
    )
    if not any(
        item.get("local") == address
        for link in addresses
        for item in link.get("addr_info", [])
    ):
        raise ValueError("Address is not assigned to an active interface")
    if subprocess.check_output(["ss", "-Hlnt", f"sport = :{port}"]).strip():
        raise ValueError("HTTPS port in use")
    return address, port, clients


def identity(directory, address):
    address = ipaddress.IPv4Address(address)
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-nodes",
            "-days",
            str(ten_year_days(datetime.datetime.now(datetime.timezone.utc).date())),
            "-keyout",
            "server.key",
            "-out",
            "server.crt",
            "-subj",
            f"/CN={address}",
            "-addext",
            "basicConstraints=critical,CA:FALSE",
            "-addext",
            f"subjectAltName=IP:{address}",
            "-addext",
            "keyUsage=critical,digitalSignature",
            "-addext",
            "extendedKeyUsage=serverAuth",
        ],
        cwd=directory,
        check=True,
    )


def verify_pair(cert, key, address):
    if not cert.is_file() or not key.is_file():
        raise ValueError("Missing certificate or private key")
    if b"PRIVATE KEY" in cert.read_bytes():
        raise ValueError("Provide separate certificate and key files")
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert, key, password=lambda: b"")
    # The operator supplies the trust anchor. Check leaf validity, SAN and TLS purpose.
    subprocess.run(
        [
            "openssl",
            "verify",
            "-partial_chain",
            "-trusted",
            cert,
            "-purpose",
            "sslserver",
            "-verify_ip",
            address,
            cert,
        ],
        check=True,
    )


def options(address, args):
    if not args or args == ("--renew",):
        return None
    if len(args) != 3 or args[0] != "--tls":
        raise ValueError("Expected --tls /path/fullchain.pem /path/key.pem or --renew")
    cert, key = map(Path, args[1:])
    if not cert.is_absolute() or not key.is_absolute():
        raise ValueError("Use absolute TLS paths")
    verify_pair(cert, key, address)
    return cert, key


def settings():
    return dict(
        line.split("=", 1) for line in (ROOT / "lan.env").read_text().splitlines()
    )


def fingerprint():
    cfg = settings()
    print(f"https://{cfg['PNC_IP']}:{cfg['PNC_PORT']}/", flush=True)
    subprocess.run(
        [
            "openssl",
            "x509",
            "-in",
            ROOT / "server.crt",
            "-noout",
            "-fingerprint",
            "-sha256",
            "-enddate",
        ],
        check=True,
    )


def configure(address, port, clients, *args):
    address, port, clients = check(address, port, clients)
    pair = options(address, args)
    previous = settings() if (ROOT / "lan.env").exists() else {}
    custom = bool(previous) and not managed(previous)
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".pnc-stage-") as tmp:
        d = Path(tmp)
        files = ["lan.env"]
        if pair:
            for name, src in zip(("server.crt", "server.key"), pair):
                (d / name).write_bytes(src.read_bytes())
            custom = True
        elif args or not previous or (not custom and previous["PNC_IP"] != address):
            identity(d, address)
            custom = False
        if (d / "server.crt").exists():
            verify_pair(d / "server.crt", d / "server.key", address)
            files.extend(["server.crt", "server.key"])
        else:
            verify_pair(ROOT / "server.crt", ROOT / "server.key", address)
        (d / "lan.env").write_text(
            environment(
                address,
                port,
                clients,
                "custom" if custom else "generated",
                d if (d / "server.crt").exists() else ROOT,
                (int(time.time()) if args == ("--renew",) else
                 previous.get("PNC_RENEWED") if len(files) == 1 else None),
            )
        )
        for name in files:
            subprocess.run(
                ["install", "-g", "pnc", "-m640", d / name, ROOT / name], check=True
            )
        if "server.crt" in files:
            (ROOT / "tls.error").unlink(missing_ok=True)


def probe():
    cfg = settings()
    # Trust only the configured leaf for this local probe, including legacy CA-issued leaves.
    leaf = subprocess.check_output(
        ["openssl", "x509", "-in", ROOT / "server.crt", "-outform", "DER"]
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cadata=leaf)
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    conn = http.client.HTTPSConnection(
        cfg["PNC_IP"], int(cfg["PNC_PORT"]), context=ctx, timeout=3
    )
    try:
        conn.connect()
        if conn.sock.getpeercert(binary_form=True) != leaf:
            raise ssl.SSLError("Unexpected server certificate")
        conn.request("GET", "/")
        response = conn.getresponse()
        if response.status != 200 or b"ProxmoxNUTControl" not in response.read():
            raise RuntimeError("Invalid HTTPS response")
    finally:
        conn.close()


FILES = ("server.crt", "server.key", "lan.env")
WINDOW = 30 * 86400


def ten_year_days(today):
    try:
        end = today.replace(year=today.year + 10)
    except ValueError:  # February 29
        end = today.replace(year=today.year + 10, day=28)
    return (end - today).days


def expiry(folder=None):
    raw = subprocess.check_output(
        [
            "openssl",
            "x509",
            "-in",
            (folder or ROOT) / "server.crt",
            "-noout",
            "-enddate",
        ],
        text=True,
        stderr=subprocess.DEVNULL,
        timeout=5,
    )
    return ssl.cert_time_to_seconds(raw.strip().split("=", 1)[1])


def managed(cfg):
    if cfg.get("PNC_TLS") != "generated":
        return False
    # Older installations record the origin but have no certificate digest.
    digest = cfg.get("PNC_CERT_SHA256")
    if digest is not None:
        return digest == cert_digest(ROOT)
    # A legacy generated leaf has only the configured IP as subject and issuer.
    cert = ROOT / "server.crt"
    names = subprocess.check_output(
        [
            "openssl",
            "x509",
            "-in",
            cert,
            "-noout",
            "-subject",
            "-issuer",
            "-nameopt",
            "RFC2253",
        ],
        text=True,
        stderr=subprocess.DEVNULL,
        timeout=5,
    ).splitlines()
    return cert.read_bytes().count(b"BEGIN CERTIFICATE") == 1 and names == [
        f"{key}=CN={cfg['PNC_IP']}" for key in ("subject", "issuer")
    ]


def cert_digest(folder):
    return hashlib.sha256((folder / "server.crt").read_bytes()).hexdigest()


def diagnostics():
    result = {"expires": None, "renewal": "unknown"}
    try:
        result["expires"] = expiry()
        cfg = settings()
        if not managed(cfg):
            result["renewal"] = "manual"
        else:
            if cfg.get("PNC_RENEWED"):
                result["renewed"] = int(cfg["PNC_RENEWED"])
            error = ROOT / "tls.error"
            if error.exists():
                result["failed_at"] = int(error.stat().st_mtime)
            status = subprocess.check_output(
                ["systemctl", "show", "pnc-tls.timer", "-p", "ActiveState", "--value"],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            ).strip()
            last = subprocess.check_output(
                ["systemctl", "show", "pnc-tls.service", "-p", "Result", "--value"],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            ).strip()
            if status != "active":
                result["renewal"] = "inactive"
            elif last != "success":
                result["renewal"] = "failed"
            else:
                result["renewal"] = (
                    "due" if result["expires"] - time.time() <= WINDOW else "active"
                )
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return result


def sync_dir():
    fd = os.open(ROOT, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace_file(path, data, shared=False):
    # Stage on the same filesystem. Backups and transaction records stay root-only.
    fd, name = tempfile.mkstemp(dir=ROOT, prefix=".tls-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            if shared:
                os.fchown(fd, -1, grp.getgrnam("pnc").gr_gid)
                os.fchmod(fd, 0o640)
            os.fsync(fd)
        os.replace(name, path)
        sync_dir()
    finally:
        Path(name).unlink(missing_ok=True)


def snapshot(name):
    record = {
        k: (
            base64.b64encode((ROOT / k).read_bytes()).decode("ascii")
            if (ROOT / k).exists()
            else None
        )
        for k in FILES
    }
    replace_file(ROOT / name, json.dumps(record).encode())


def unpack(name):
    record = json.loads((ROOT / name).read_bytes())
    return {
        k: base64.b64decode(record[k], validate=True) if record[k] is not None else None
        for k in FILES
    }


def recover():
    pending = ROOT / "tls.pending"
    if pending.exists():
        for name, data in unpack("tls.pending").items():
            if data is None:
                (ROOT / name).unlink(missing_ok=True)
            else:
                replace_file(ROOT / name, data, True)
        pending.unlink()
        sync_dir()
        return True
    return False


def backup():
    if (ROOT / "tls.pending").exists():
        raise RuntimeError("HTTPS recovery pending")
    verify_pair(ROOT / "server.crt", ROOT / "server.key", settings()["PNC_IP"])
    snapshot("tls.backup")


def restart_web():
    subprocess.run(["systemctl", "restart", "pnc-web.service"], check=True, timeout=45)


def wait_web():
    for attempt in range(15):
        try:
            probe()
            return
        except (OSError, RuntimeError, http.client.HTTPException):
            if attempt == 14:
                raise
            time.sleep(1)


def rotate(restore=False, force=False):
    try:
        changed = _rotate(restore, force)
    except Exception as exc:
        print("HTTPS operation failed:", type(exc).__name__, file=sys.stderr)
        if not restore:
            replace_file(ROOT / "tls.error", b"Renewal failed")
        raise
    if changed:
        (ROOT / "tls.error").unlink(missing_ok=True)
        print("HTTPS certificate restored" if restore else "HTTPS certificate renewed")


def _rotate(restore, force):
    if recover():
        restart_web()
    cfg = settings()
    address, port, clients = validate(
        cfg["PNC_IP"], cfg["PNC_PORT"], cfg["PNC_CLIENTS"]
    )
    if not restore and not force:
        if not managed(cfg) or expiry() - time.time() > WINDOW:
            return
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        kind = "generated"
        if restore:
            old = unpack("tls.backup")
            saved = dict(
                line.split("=", 1) for line in old["lan.env"].decode().splitlines()
            )
            # Never change the current network or expand the access list.
            for k in FILES[:2]:
                (stage / k).write_bytes(old[k])
            if saved.get("PNC_TLS") != "generated" or saved.get(
                "PNC_CERT_SHA256", cert_digest(stage)
            ) != cert_digest(stage):
                kind = "custom"
        else:
            identity(stage, address)
        verify_pair(stage / "server.crt", stage / "server.key", address)
        renewed = saved.get("PNC_RENEWED") if restore else int(time.time())
        (stage / "lan.env").write_text(
            environment(address, port, clients, kind, stage, renewed)
        )
        snapshot("tls.pending")
        try:
            for k in FILES:
                replace_file(ROOT / k, (stage / k).read_bytes(), True)
            restart_web()
            wait_web()
            (ROOT / "tls.pending").unlink()
        except Exception:
            recover()
            print("Previous HTTPS files restored", file=sys.stderr)
            restart_web()
            raise
        sync_dir()
        return True


def environment(address, port, clients, kind, folder, renewed=None):
    return (
        f"PNC_IP={address}\nPNC_PORT={port}\nPNC_CLIENTS={clients}\nPNC_TLS={kind}\n"
        f"PNC_CERT_SHA256={cert_digest(folder)}\n"
        + (f"PNC_RENEWED={int(renewed)}\n" if renewed else "")
    )


def demo():
    global ROOT
    ROOT = Path(".demo")
    if not (ROOT / "server.crt").exists() or expiry() - time.time() <= WINDOW:
        identity(ROOT, "127.0.0.1")
    verify_pair(ROOT / "server.crt", ROOT / "server.key", "127.0.0.1")
    subprocess.run(
        [
            "openssl",
            "x509",
            "-in",
            ROOT / "server.crt",
            "-noout",
            "-fingerprint",
            "-sha256",
        ],
        check=True,
    )


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1] in (
        "daily",
        "renew-tls",
        "restore-tls",
        "backup",
        "recover",
        "demo",
    ):
        try:
            {
                "daily": rotate,
                "renew-tls": lambda: rotate(force=True),
                "restore-tls": lambda: rotate(restore=True),
                "backup": backup,
                "recover": recover,
                "demo": demo,
            }[sys.argv[1]]()
        except Exception:
            sys.exit(
                "HTTPS operation failed. Check certificate, permissions and pnc-web."
            )
    elif sys.argv[1] == "resume":
        cfg = settings()
        if validate(*sys.argv[2:5]) != (
            cfg["PNC_IP"],
            cfg["PNC_PORT"],
            cfg["PNC_CLIENTS"],
        ):
            sys.exit("Resume with the original LAN settings")
        verify_pair(ROOT / "server.crt", ROOT / "server.key", cfg["PNC_IP"])
    elif sys.argv[1] == "check":
        check(*sys.argv[2:5])
        options(sys.argv[2], tuple(sys.argv[5:]))
    else:
        {"configure": configure, "probe": probe, "fingerprint": fingerprint}[
            sys.argv[1]
        ](*sys.argv[2:])
