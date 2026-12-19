"""Non-root loopback integration with Debian NUT and a Net-SNMP RFC 1628 fixture."""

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
            s.endswith('"OB"') for s in before[4:]
        )
        for g, charge in zip(mapping["groups"], (91, 76, 42)):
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
        assert lost[:4] == after[:4] and lost[4:] == ["ERR DATA-STALE"] * 2, lost
        print(
            "PASS 3 drivers, 6 clients, isolated QNAP/DSM aliases, 2 FSD, upstream failure"
        )


def main():
    if not os.getuid():
        raise SystemExit("Run as a normal user")
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        d = Path(tmp)
        up = d / "up"
        up.mkdir()
        snmp = port(socket.SOCK_DGRAM)
        (d / "snmp.conf.lab").write_text(f"""agentaddress udp:127.0.0.1:{snmp}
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
        cfg = {
            **DEFAULT,
            "name": "alpha",
            "listen": "192.0.2.1",
            "extra": [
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
            ],
        }
        for i, group in enumerate(["alpha", "bravo", "charlie"]):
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
            local + [("192.0.2.2", f"127.0.0.1:{snmp}"), ("192.0.2.3", "127.0.0.1")],
        )
        start_driver(stack, d, "snmp-ups", "bravo")
        start_driver(stack, d, "dummy-ups", "charlie")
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
