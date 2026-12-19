"""Generate a dedicated HTTPS identity and a validated Gunicorn environment."""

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
            "365",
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
    custom = previous.get("PNC_TLS") == "custom"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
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
            f"PNC_IP={address}\nPNC_PORT={port}\nPNC_CLIENTS={clients}\n"
            f"PNC_TLS={'custom' if custom else 'generated'}\n"
        )
        for name in files:
            subprocess.run(
                ["install", "-g", "pnc", "-m640", d / name, ROOT / name], check=True
            )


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


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1] == "resume":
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
