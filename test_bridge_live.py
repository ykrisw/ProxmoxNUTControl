"""Run via test-nut.sh against its isolated Debian upsd instance."""

import asyncio, sys
from unittest.mock import patch
from bridge import Bridge


async def main(stage):
    ip = "127.0.0.2"
    names = ["qnapups", "ups", "custom"]
    bridge = Bridge(
        dict(names=names, ips=[f"127.0.0.{i}" for i in range(2, 24)], dsm=[ip]), 13493
    )
    server = await asyncio.start_server(bridge.handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    async with server:
        for name in names:
            proc = await asyncio.create_subprocess_exec(
                "upsc",
                f"{name}@127.0.0.1:{port}",
                "ups.status",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            result, error = await proc.communicate()
            if stage == "lost":
                assert proc.returncode and (
                    b"stale" in error.lower() or b"not connected" in error.lower()
                ), error
            else:
                assert proc.returncode == 0 and stage.encode() in result, (
                    stage,
                    result,
                    error,
                )
                proc = await asyncio.create_subprocess_exec(
                    "upsc",
                    f"{name}@127.0.0.1:{port}",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                result, error = await proc.communicate()
                assert (
                    proc.returncode == 0 and b"ups.status: " + stage.encode() in result
                ), error
                assert (
                    b"battery.charge: " + (b"42" if stage == "OB" else b"55") in result
                )
        if stage != "OB":
            print(stage, "aliases PASS")
            return

        async def poll_client(i):
            r, w = await asyncio.open_connection(
                "127.0.0.1", port, local_addr=(f"127.0.0.{i}", 0)
            )
            w.write(b"GET VAR ups ups.status\n")
            assert await r.readline() == b'VAR ups ups.status "OB"\n'
            w.close()
            await w.wait_closed()

        await asyncio.gather(*(poll_client(i) for i in range(3, 24)))
        assert len(bridge.seen) == 21
        print("21 simultaneous clients PASS")

        async def connect():
            return await asyncio.open_connection("127.0.0.1", port, local_addr=(ip, 0))

        reader, writer = await connect()

        async def query(cmd, expected):
            writer.write(cmd.encode() + b"\n")
            response = await reader.readline()
            assert response.strip().startswith(expected.encode()), (
                cmd.split()[0],
                response[:42],
            )

        # Only advance the observation clock. TCP and upsd are real.
        with patch("bridge.time") as clock:
            for instant in (100, 125, 150, 175):
                clock.monotonic.return_value = instant
                await query("GET VAR qnapups ups.test.result", "ERR VAR-NOT-SUPPORTED")
                assert bridge.seen[ip] == [instant, "NUT"]
        bridge.seen.clear()
        await query("GET VAR custom ups.test.result", "ERR VAR-NOT-SUPPORTED")
        assert bridge.seen.pop(ip)[1] == "NUT"
        await query("GET VAR unknown ups.test.result", "ERR")
        await query("FSD qnapups", "ERR")
        await query("USERNAME missing_user", "OK")
        await query("PASSWORD invalid", "OK")
        await query("LOGIN qnapups", "ERR ACCESS-DENIED")
        assert ip not in bridge.seen
        print("QNAP unsupported variable and rejected commands PASS")
        await query("GET VAR ups battery.charge", 'VAR ups battery.charge "42"')
        writer.close()
        await writer.wait_closed()
        assert bridge.seen[ip][1] == "NUT"
        reader, writer = await connect()
        await query("LIST UPS", "BEGIN LIST UPS")
        for n in names:
            assert (await reader.readline()).startswith(
                b"UPS " + n.encode() + b' "Lab Test Device"'
            )
        assert await reader.readline() == b"END LIST UPS\n"
        await query("USERNAME pnc_notify", "ERR")
        await query("USERNAME monuser", "OK")
        await query("PASSWORD secret", "OK")
        await query("LOGIN ups", "OK")
        await query("GET NUMLOGINS custom", "NUMLOGINS custom 1")
        bridge.seen.clear()
        await bridge.poll()
        assert bridge.seen[ip][1] == "LOGIN"
        for cmd in [
            "FSD custom",
            "PRIMARY ups",
            "INSTCMD qnapups test.battery.start",
            "SET VAR ups ups.status OL",
            "GET VAR other ups.status",
        ]:
            await query(cmd, "ERR")
        await query("GET VAR custom ups.status", 'VAR custom ups.status "OB"')
        await query("LIST CLIENT custom", "BEGIN LIST CLIENT custom")
        assert (await reader.readline()).strip() == b"CLIENT custom 127.0.0.2"
        assert (await reader.readline()).strip() == b"END LIST CLIENT custom"
        await query("LOGOUT", "OK")
        writer.close()
        print("short polling, alias LOGIN, shared count, permissions PASS")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(sys.argv[1]), 12))
