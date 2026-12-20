"""Non-root loopback integration with Debian NUT and a Net-SNMP RFC 1628 fixture."""

import select, threading
import asyncio, os, pwd, socket, subprocess, tempfile, time, secrets
from pathlib import Path
from contextlib import ExitStack
from bridge import Bridge
from control import DEFAULT, edit_device, render, routes, notify_clients

LIB = Path(os.getenv("NUT_LIB", "/lib/nut"))
USER = pwd.getpwuid(os.getuid()).pw_name


def port(kind=socket.SOCK_STREAM):
    with socket.socket(type=kind) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def spawn(stack, d, *args):
    env = dict(
        os.environ,
        NUT_CONFPATH=str(d),
        NUT_STATEPATH=str(d),
        NUT_PIDPATH=str(d),
        NUT_ALTPIDPATH=str(d),
        SNMP_PERSISTENT_DIR=str(d),
        MIBS="",
        HOME=str(d),
    )
    proc = subprocess.Popen(args, cwd=d, env=env, stdin=subprocess.DEVNULL)
    stack.callback(stop, proc)
    return proc


def start_driver(stack, d, driver, name):
    return spawn(stack, d, LIB / driver, "-a", name, "-u", USER, "-F")


def ready(name, listen, status):
    for attempt in range(60):
        resp = subprocess.run(
            ["upsc", f"{name}@127.0.0.1:{listen}", "ups.status"],
            capture_output=True,
            timeout=3,
        )
        if resp.returncode == 0 and resp.stdout.strip() == status:
            return
        time.sleep(0.3)
    raise RuntimeError(f"{name} not ready: {resp.stdout!r} {resp.stderr!r}")


def serve(stack, d, c, listen, token, replace):
    for filename, text in render(c, token).items():
        if filename == "upsd.conf":
            text = f"LISTEN 127.0.0.1 {listen}\n"
        if filename == "ups.conf":
            for old, new in replace:
                text = text.replace(old, new)
        (d / filename).write_text(text)
    (d / "test.dev").write_text(
        "ups.status: OL\nbattery.charge: 91\n"
        if c["name"] == "alpha"
        else "ups.status: OB\nbattery.charge: 42\n"
    )
    start_driver(stack, d, "dummy-ups", c["name"])
    return spawn(stack, d, LIB / "upsd", "-u", USER, "-F")


async def check_clients(mapping, listen, token, upstream):
    bridge = Bridge(mapping, listen)
    server = await asyncio.start_server(bridge.handle, "127.0.0.1", 0)
    endpoint = server.sockets[0].getsockname()[1]

    async def read(ip, alias, key="ups.status"):
        r, w = await asyncio.open_connection("127.0.0.1", endpoint, local_addr=(ip, 0))
        try:
            w.write(f"GET VAR {alias} {key}\n".encode())
            return (await r.readline()).decode().strip()
        finally:
            w.close()
            await w.wait_closed()

    async def states():
        return [
            await read(ip, alias)
            for g in mapping["groups"]
            for ip, alias in zip(g["ips"], ("qnapups", "ups"))
        ]

    async with server:
        before = await states()
        print("before", before, flush=True)
        assert all(s.endswith('"OL"') for s in before[:4]) and all(
            s.endswith('"OB"') for s in before[4:6]
        )
        assert len(before) == 8 and all(s.endswith('"OL"') for s in before[6:])
        for g, charge in zip(mapping["groups"], (91, 76, 42, 76)):
            for ip, alias in zip(g["ips"], ("qnapups", "ups")):
                assert (await read(ip, alias, "battery.charge")).endswith(f'"{charge}"')
        assert await read("127.0.0.2", "bravo") == "ERR ACCESS-DENIED"
        notify_clients("bravo", token, listen, 0)
        after = await states()
        assert [i for i, s in enumerate(after) if "FSD" in s] == [2, 3], after
        notify_clients("alpha", token, listen, 0)
        after = await states()
        assert [i for i, s in enumerate(after) if "FSD" in s] == [0, 1, 2, 3], after
        stop(upstream)
        lost = await states()
        assert (
            lost[:4] == after[:4]
            and lost[6:] == after[6:]
            and lost[4:6] == ["ERR DATA-STALE"] * 2
        ), lost
        print(
            "PASS 6 drivers including simulated serial, NIS, SNMPv2c and v3, 8 clients, isolated QNAP/DSM aliases, 2 FSD, upstream failure"
        )


def simulated_ports(stack):
    # Both peers stay local. No access to host serial devices.
    master, slave = os.openpty()
    stack.callback(os.close, master)
    stack.callback(os.close, slave)
    server = stack.enter_context(socket.socket())
    server.bind(("127.0.0.1", 0))
    server.listen()
    done = threading.Event()

    def respond():
        buf = b""
        while not done.is_set():
            readable, _, _ = select.select([master, server], [], [], 0.1)
            if master in readable:
                buf += os.read(master, 512)
                while b"\r" in buf:
                    query, buf = buf.split(b"\r", 1)
                    answer = {
                        b"Q1": b"(230.0 230.0 230.0 025 50.0 27.0 25.0 00001001\r",
                        b"F": b"#230.0 010 24.00 50.0\r",
                        b"I": b"#LAB             TEST       1.0       \r",
                    }.get(query)
                    if answer:
                        os.write(master, answer)
            if server in readable:
                with server.accept()[0] as conn:
                    conn.settimeout(2)
                    if conn.recv(8, socket.MSG_WAITALL) == b"\0\6status":
                        msg = b"STATUS   : ONLINE\n"
                        conn.sendall(len(msg).to_bytes(2, "big") + msg + b"\0\0")

    worker = threading.Thread(target=respond, daemon=True)
    worker.start()
    stack.callback(worker.join, 3)
    stack.callback(done.set)
    return os.ttyname(slave), server.getsockname()[1]


def main():
    if not os.getuid():
        raise SystemExit("Run as a normal user")
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        d = Path(tmp)
        up = d / "up"
        up.mkdir()
        auth, priv = secrets.token_hex(12), secrets.token_hex(12)
        snmp = port(socket.SOCK_DGRAM)
        (d / "snmp.conf.lab").write_text(f"""agentaddress udp:127.0.0.1:{snmp}
createUser monitor SHA-256 {auth} AES {priv}
rouser monitor priv
rocommunity testnet 127.0.0.1
sysObjectID .1.3.6.1.2.1.33
override .1.3.6.1.2.1.33.1.1.1.0 octet_str Lab
override .1.3.6.1.2.1.33.1.1.2.0 octet_str Device
override .1.3.6.1.2.1.33.1.2.1.0 integer 2
override .1.3.6.1.2.1.33.1.2.4.0 integer 76
override .1.3.6.1.2.1.33.1.4.1.0 integer 3
""")
        spawn(
            stack,
            d,
            os.getenv("SNMPD", "/usr/sbin/snmpd"),
            "-f",
            "-Lo",
            "-C",
            "-c",
            d / "snmp.conf.lab",
            "-p",
            d / "snmp.pid",
        )
        upstream_port = port()
        local = [("usbhid-ups", "dummy-ups"), ("port = auto", "port = test.dev")]
        token = secrets.token_hex(24)
        upstream = serve(
            stack, up, {**DEFAULT, "name": "source"}, upstream_port, token, local
        )
        ready("source", upstream_port, b"OB")
        listen = port()
        base = dict(level=30, mode="off", seconds=60)
        tty, nis = simulated_ports(stack)
        cfg = {
            **DEFAULT,
            "name": "alpha",
            "listen": "192.0.2.1",
            "extra": [
                dict(base, name="wire", driver="blazer_ser", tty="/dev/ttyS0"),
                dict(
                    base,
                    name="nis",
                    driver="apcupsd-ups",
                    network=dict(address="192.0.2.5", port=nis),
                ),
                dict(
                    base,
                    name="bravo",
                    driver="snmp-ups",
                    network=dict(address="192.0.2.2", community="testnet"),
                ),
                dict(
                    base,
                    name="charlie",
                    driver="dummy-ups",
                    network=dict(
                        address="192.0.2.3", remote="source", port=upstream_port
                    ),
                ),
                dict(
                    base,
                    name="delta",
                    driver="snmp-ups",
                    network=dict(
                        address="192.0.2.4",
                        secName="monitor",
                        authProtocol="SHA256",
                        authPassword=auth,
                        privPassword=priv,
                    ),
                ),
            ],
        }
        for i, group in enumerate(["alpha", "bravo", "charlie", "delta"]):
            for j, osname in enumerate(["QNAP QuTS hero", "Synology DSM"]):
                cfg = edit_device(
                    cfg,
                    dict(
                        name=osname,
                        os=osname,
                        ip=f"192.0.2.{i*2+j+10}",
                        user="",
                        password="",
                        old="",
                        ups=group,
                    ),
                )
        serve(
            stack,
            d,
            cfg,
            listen,
            token,
            local
            + [
                ("/dev/ttyS0", tty),
                ("192.0.2.5", "127.0.0.1"),
                ("192.0.2.4", f"127.0.0.1:{snmp}"),
                ("192.0.2.2", f"127.0.0.1:{snmp}"),
                ("192.0.2.3", "127.0.0.1"),
            ],
        )
        start_driver(stack, d, "snmp-ups", "bravo")
        start_driver(stack, d, "dummy-ups", "charlie")
        start_driver(stack, d, "snmp-ups", "delta")
        start_driver(stack, d, "blazer_ser", "wire")
        start_driver(stack, d, "apcupsd-ups", "nis")
        ready("wire", listen, b"OL")
        ready("nis", listen, b"OL")
        ready("delta", listen, b"OL")
        for name, status in zip(("alpha", "bravo", "charlie"), (b"OL", b"OL", b"OB")):
            ready(name, listen, status)
        mapping = routes(cfg)
        for i, g in enumerate(mapping["groups"]):
            g["ips"] = [f"127.0.0.{2*i+j+2}" for j in range(2)]
            if "upstream" in g:
                g["upstream"] = f"source@127.0.0.1:{upstream_port}"
        asyncio.run(
            asyncio.wait_for(check_clients(mapping, listen, token, upstream), 20)
        )


if __name__ == "__main__":
    main()
