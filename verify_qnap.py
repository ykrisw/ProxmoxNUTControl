"""Check an observed NUT client address, without claiming device identity."""

import argparse
from ipaddress import IPv4Address
import socket


def logged_in(address, port=3493, host="127.0.0.1"):
    address = IPv4Address(address)
    with socket.create_connection((host, port), timeout=3) as sock, sock.makefile(
        "rb"
    ) as stream:
        sock.sendall(b"LIST CLIENT qnapups\n")
        if stream.readline(512).strip() != b"BEGIN LIST CLIENT qnapups":
            raise ValueError("Missing qnapups or unsupported LIST CLIENT")
        found = False
        for _ in range(1024):
            line = stream.readline(512).decode("ascii").strip()
            if line == "END LIST CLIENT qnapups":
                return found
            if not line.startswith("CLIENT qnapups "):
                raise ValueError("Unexpected response")
            if line.split()[-1].strip('"') == str(address):
                found = True
        raise ValueError("Incomplete client list")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=IPv4Address)
    parser.add_argument("--host", type=IPv4Address, help="LAN address of the PNC host")
    args = parser.parse_args()
    if not logged_in(args.client, host=str(args.host or "127.0.0.1")):
        raise SystemExit(
            "No logged-in client at this IP. Anonymous polling cannot be ruled out."
        )
    print(
        "NUT LOGIN present at this IP on qnapups. Firmware and shutdown behavior unverified."
    )
