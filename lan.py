"""Generate a dedicated HTTPS identity and a validated Gunicorn environment."""

import ipaddress
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import urllib.request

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
    def openssl(*args):
        subprocess.run(["openssl", *args], check=True, cwd=directory)

    # The signing key is never retained or installed. Name constraints limit trust to one IP.
    openssl(
        "req",
        "-x509",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:P-256",
        "-nodes",
        "-keyout",
        "ca.key",
        "-out",
        "ca.crt",
        "-days",
        "365",
        "-subj",
        f"/CN=PNC {address} Lab CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE,pathlen:0",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-addext",
        f"nameConstraints=critical,permitted;IP:{address}/255.255.255.255,excluded;DNS:.",
    )
    openssl(
        "req",
        "-new",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:P-256",
        "-nodes",
        "-keyout",
        "server.key",
        "-out",
        "server.csr",
        "-subj",
        f"/CN={address}",
    )
    (directory / "extensions").write_text(
        f"basicConstraints=critical,CA:FALSE\nsubjectAltName=IP:{address}\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n"
    )
    openssl(
        "x509",
        "-req",
        "-in",
        "server.csr",
        "-CA",
        "ca.crt",
        "-CAkey",
        "ca.key",
        "-CAcreateserial",
        "-days",
        "364",
        "-extfile",
        "extensions",
        "-out",
        "server.crt",
    )
    openssl("verify", "-CAfile", "ca.crt", "-verify_ip", address, "server.crt")


def configure(address, port, clients):
    address, port, clients = check(address, port, clients)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        d = Path(tmp)
        identity(d, address)
        (d / "lan.env").write_text(
            f"PNC_IP={address}\nPNC_PORT={port}\nPNC_CLIENTS={clients}\n"
        )
        for name in ("ca.crt", "server.crt", "server.key", "lan.env"):
            subprocess.run(
                ["install", "-g", "pnc", "-m640", d / name, ROOT / name], check=True
            )
    print(f"https://{address}:{port}/")
    subprocess.run(
        [
            "openssl",
            "x509",
            "-in",
            ROOT / "ca.crt",
            "-noout",
            "-fingerprint",
            "-sha256",
        ],
        check=True,
    )


def probe():
    cfg = dict(
        line.split("=", 1) for line in (ROOT / "lan.env").read_text().splitlines()
    )
    ctx = ssl.create_default_context(cafile=str(ROOT / "ca.crt"))
    client = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx)
    )
    with client.open(f"https://{cfg['PNC_IP']}:{cfg['PNC_PORT']}/", timeout=3) as r:
        if b"ProxmoxNUTControl" not in r.read():
            raise RuntimeError("Invalid HTTPS response")


if __name__ == "__main__":
    os.umask(0o077)
    {"check": check, "configure": configure, "probe": probe}[sys.argv[1]](*sys.argv[2:])
