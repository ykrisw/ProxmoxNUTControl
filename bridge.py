"""NUT LAN endpoint. One backend connection per client, one physical UPS."""

import asyncio
import json
import os
from pathlib import Path
import re
import time


class Bridge:
    def __init__(self, routes, port=3493):
        self.groups = None
        self.upstream = routes.get("upstream")
        self.port = port
        self.names = [name.encode("ascii") for name in routes["names"]]
        self.physical = self.names[0]
        self.sources = {
            ip: f"127.42.0.{i}" for i, ip in enumerate(routes.get("ips", []), 1)
        }
        self.reverse = {v: k for k, v in self.sources.items()}
        self.dsm = routes.get("dsm", [])
        self.seen = {}
        self.active = 0
        if "groups" in routes:
            self.groups = []
            self.by_ip = {}
            for config in routes["groups"]:
                group = Bridge({**config, "dsm": routes["dsm"]}, port)
                group.seen = self.seen
                self.groups.append(group)
                for ip in group.sources:
                    if ip in self.by_ip:
                        raise ValueError("duplicate client")
                    self.by_ip[ip] = group

    async def backend(self, ip=None):
        return await asyncio.wait_for(
            asyncio.open_connection(
                "127.0.0.1",
                self.port,
                local_addr=(self.sources.get(ip, "127.0.0.1"), 0),
                limit=8192,
            ),
            3,
        )

    def record(self, ip, method):
        if ip in self.sources:
            self.seen[ip] = [time.monotonic(), method]

    async def poll(self):
        if self.groups is not None:
            await asyncio.gather(
                *(g.poll() for g in self.groups), return_exceptions=True
            )
            return
        reader, writer = await self.backend()
        try:
            writer.write(b"LIST CLIENT " + self.physical + b"\n")
            prefix = b"CLIENT " + self.physical + b" "
            while line := await reader.readline():
                if line.startswith(prefix):
                    address = line[len(prefix) :].strip().strip(b'"').decode("ascii")
                    self.record(self.reverse.get(address), "LOGIN")
                elif line.startswith((b"END ", b"ERR ")):
                    break
        finally:
            writer.close()

    async def monitor(self, path):
        while True:
            start = time.monotonic()
            try:
                await asyncio.wait_for(self.poll(), 4)
            except (ValueError, OSError, asyncio.TimeoutError):
                pass
            for i in range(5):
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.seen))
                tmp.replace(path)
                await asyncio.sleep(max(0, start + i + 1 - time.monotonic()))

    def route(self, line, ip):
        # Parse a strict subset, never interpolate the remainder as a new command.
        parts = line.split()
        if not parts or b"\0" in line or b"\n" in line.rstrip(b"\r\n"):
            return None
        verb = parts[0].upper()
        if verb in (b"USERNAME", b"PASSWORD"):
            if len(parts) != 2 or not re.fullmatch(rb"[A-Za-z0-9_.-]{1,501}", parts[1]):
                return None
            if verb == b"USERNAME":
                if parts[1].lower() == b"pnc_notify":
                    return None
                if self.dsm and parts[1].lower() in (b"upsmon", b"monuser"):
                    if ip not in self.dsm:
                        return None
                    parts[1] = b"upsmon"
            return verb + b" " + parts[1], None
        if (
            verb in (b"VER", b"NETVER", b"PROTVER", b"HELP", b"LOGOUT")
            and len(parts) == 1
        ):
            return verb, None
        if verb == b"LOGIN" and len(parts) == 2:
            index = 1
        elif verb in (b"GET", b"LIST") and len(parts) >= 2:
            parts[1] = parts[1].upper()
            if parts[1] == b"UPS" and verb == b"LIST" and len(parts) == 2:
                return b"LIST UPS", None
            if len(parts) not in (3, 4) or not re.fullmatch(rb"[A-Z]+", parts[1]):
                return None
            if len(parts) == 4 and not re.fullmatch(rb"[a-zA-Z0-9._-]+", parts[3]):
                return None
            index = 2
        else:
            return None
        alias = parts[index]
        if alias not in self.names:
            return None
        parts[0] = verb
        parts[index] = self.physical
        return b" ".join(parts), alias

    def translate(self, line, alias):
        # Only replace a protocol identifier, never a value, description or status.
        if line.startswith(b"UPS " + self.physical + b" "):
            return b"".join(
                b"UPS " + name + line[4 + len(self.physical) :] for name in self.names
            )
        if line.startswith(b"UPS "):
            return b""
        if not alias or line.startswith((b"ERR ", b"OK")):
            return line
        fields = line.rstrip(b"\r\n").split(b" ")
        idx = 3 if line.startswith((b"BEGIN LIST ", b"END LIST ")) else 1
        if len(fields) > idx and fields[idx] == self.physical:
            fields[idx] = alias
            if fields[0] == b"CLIENT" and len(fields) == 3:
                ip = self.reverse.get(fields[2].strip(b'"').decode("ascii"))
                if ip:
                    fields[2] = ip.encode()
        return b" ".join(fields) + b"\n"

    async def fresh(self):
        # The Debian 2.8 repeater can retain its last values after a disconnect.
        name, endpoint = self.upstream.split("@")
        host, port = endpoint.split(":")
        r, w = await asyncio.open_connection(host, int(port), limit=2048)
        try:
            w.write(b"GET VAR " + name.encode() + b" ups.status\n")
            result = await r.readline()
            prefix = b"VAR " + name.encode() + b' ups.status "'
            if not result.startswith(prefix) or not result.endswith(b'"\n'):
                return False
            flags = result[len(prefix) : -2].split()
            return bool(flags) and not {b"WAIT", b"STALE", b"NOCOMM"}.intersection(
                flags
            )
        finally:
            w.close()

    async def exchange(self, request, alias, reader, writer, client, ip):
        if self.upstream and request.startswith((b"GET VAR ", b"LIST VAR ")):
            try:
                ok = await asyncio.wait_for(self.fresh(), 3)
            except (OSError, ValueError, asyncio.TimeoutError):
                ok = False
            if not ok:
                client.write(b"ERR DATA-STALE\n")
                await client.drain()
                return
        writer.write(request + b"\n")
        await writer.drain()
        listing = False
        while True:
            line = await reader.readline()
            if not line or not line.endswith(b"\n"):
                raise ConnectionError()
            client.write(self.translate(line, alias))
            await client.drain()
            if line.startswith(b"BEGIN LIST "):
                listing = True
            if not listing or line.startswith((b"END LIST ", b"ERR ")):
                break
        # A routed GET VAR can confirm contact even without a sensor value.
        if line.startswith(b"ERR "):
            if (
                alias in self.names
                and line.rstrip(b"\r\n") == b"ERR VAR-NOT-SUPPORTED"
                and request.startswith(b"GET VAR " + self.physical + b" ")
                and len(request.split()) == 4
            ):
                self.record(ip, "NUT")
        elif request.startswith((b"GET ", b"LIST ", b"LOGIN ")):
            self.record(ip, "LOGIN" if request.startswith(b"LOGIN ") else "NUT")

    async def handle(self, client, out):
        if self.active >= 128:
            out.close()
            return
        self.active += 1
        writer = None
        try:
            ip = out.get_extra_info("peername")[0]
            if self.groups is not None:
                group = self.by_ip.get(ip)
                if group:
                    await group.handle(client, out)
                return
            reader, writer = await self.backend(ip)
            while raw := await asyncio.wait_for(client.readline(), 300):
                if not raw.endswith(b"\n"):
                    break
                msg = self.route(raw, ip)
                if msg is None:
                    out.write(
                        b"ERR FEATURE-NOT-SUPPORTED\n"
                        if raw.strip().upper() == b"STARTTLS"
                        else b"ERR ACCESS-DENIED\n"
                    )
                    await asyncio.wait_for(out.drain(), 5)
                    continue
                await asyncio.wait_for(self.exchange(*msg, reader, writer, out, ip), 10)
                if msg[0] == b"LOGOUT":
                    break
                del msg, raw
        except (ValueError, OSError, asyncio.TimeoutError):
            pass
        finally:
            self.active -= 1
            if writer:
                writer.close()
            out.close()


async def main():
    cfg = json.loads((Path(os.environ["CREDENTIALS_DIRECTORY"]) / "routes").read_text())
    bridge = Bridge(cfg)
    server = await asyncio.start_server(bridge.handle, cfg["listen"], 3493, limit=2048)
    async with server:
        await bridge.monitor(Path("/run/pnc-link/seen"))


if __name__ == "__main__":
    asyncio.run(main())
