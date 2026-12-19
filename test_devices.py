import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from bridge import Bridge
from control import (
    Control,
    DEFAULT,
    SYSTEMS,
    edit_device,
    render,
    routes,
    signals,
    validate,
)

BASE = {**DEFAULT, "listen": "192.168.8.1", "name": "lab"}


def device(i, os="Linux", user="", password="", old=""):
    return dict(
        name=f"Host {i}",
        ip=f"192.168.8.{i}",
        os=os,
        user=user,
        password=password,
        old=old,
    )


class Devices(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.c = Control(tmp.name)
        self.c.apply(BASE)

    def test_profiles(self):
        c = BASE
        for i, os in enumerate(SYSTEMS, 2):
            user = f"tester{i}" if os.startswith("TrueNAS") else ""
            c = edit_device(c, device(i, os, user, "x" if user else ""))
        cfg = routes(c)
        self.assertEqual(cfg["names"], ["lab", "qnapups", "ups"])
        self.assertEqual(cfg["dsm"], ["192.168.8.4"])
        files = render(c)
        self.assertEqual(files["ups.conf"].count("driver ="), 1)
        self.assertEqual(files["upsd.conf"], "LISTEN 127.0.0.1 3493\n")
        self.assertEqual(files["upsd.users"].count("upsmon secondary"), 2)
        self.assertNotIn("admin", files["upsd.users"])
        self.assertNotIn("FSD", files["upsd.users"])
        self.assertNotIn("secret", json.dumps(cfg))
        c = edit_device(c, dict(old=cfg["dsm"][0]))
        self.assertNotIn("[upsmon]", render(c)["upsd.users"])
        self.assertNotIn("ups", routes(c)["names"])

    def test_saved_truenas(self):
        for label in ("TrueNAS SCALE", "TrueNAS CORE"):
            cfg = edit_device(BASE, device(2, "TrueNAS", "nas", "x"))
            cfg["devices"][0]["os"] = label
            raw = json.dumps(cfg)
            self.c.config.write_text(raw)
            self.c.backup.write_text(raw)
            self.assertEqual(self.c.status()["config"]["devices"][0]["os"], "TrueNAS")
            self.assertEqual(self.c.config.read_text(), raw)
            self.c.request("restore", {})
            cfg["devices"][0]["os"] = "TrueNAS"
            self.assertEqual(self.c.read(), cfg)

    def test_reuse(self):
        c = {**BASE, "users": {"admin": "abcd", "backup": "z"}}
        d = device(2, "Linux", "backup")
        assigned = edit_device(c, d)
        self.assertEqual(edit_device(assigned, dict(old=d["ip"]))["users"], c["users"])
        with self.assertRaises(ValueError):
            edit_device(c, {**d, "password": "no"})

    def test_update_preserves_preview1(self):
        c = {
            **BASE,
            "name": "qnapups",
            "qnap_compat": True,
            "users": {"admin": "abcdef"},
        }
        self.c.apply(c)
        self.c.request("device", device(2, "QNAP QTS"))
        self.assertEqual(routes(self.c.read())["names"], ["qnapups"])
        self.c.request("device", device(3, "Synology DSM"))
        self.assertEqual(self.c.read()["users"], c["users"])
        self.assertNotIn("abcdef", json.dumps(self.c.status()))

    def test_account_lifecycle(self):
        d = device(2, "TrueNAS", "nas", "a")
        self.c.request("device", d)
        self.c.request("backup", {})
        self.c.request("device", device(3, "TrueNAS", "nas", "", d["ip"]))
        self.assertEqual(self.c.read()["users"], {"nas": "a"})
        self.c.request("device", dict(old="192.168.8.3"))
        self.assertEqual(self.c.read()["users"], {})
        self.c.request("restore", {})
        self.assertEqual(self.c.read()["devices"][0]["ip"], d["ip"])
        self.c.request("save", {**BASE, "users": {"nas": ""}, "level": 55})
        self.assertEqual(self.c.read()["devices"][0]["ip"], d["ip"])

    def test_reject(self):
        c = edit_device(BASE, device(2))
        for bad in (
            device(2),
            device(1),
            device(3, "Bogus"),
            device(3, "QNAP QTS", "foo", "123"),
            device(3, "Linux", "pnc_notify", "x"),
            device(3, "TrueNAS"),
            device(3, "TrueNAS CORE", "nas", "x"),
            device(3, "TrueNAS SCALE", "nas", "x"),
            {**device(3), "ip": "127.0.0.1"},
            {**device(3), "name": "bad\nname"},
            {**device(3), "owned": True},
            dict(old=""),
        ):
            with self.assertRaises(ValueError):
                edit_device(c, bad)

    def test_interrupt_restore_routes(self):
        old = edit_device(BASE, device(2, "Synology DSM"))
        self.c.apply(old)
        with patch.object(
            self.c, "restart", side_effect=KeyboardInterrupt()
        ), self.assertRaises(KeyboardInterrupt):
            self.c.apply(edit_device(old, device(3, "QNAP QTS")))
        self.c.recover(False)
        self.assertEqual(json.loads(self.c.routes.read_text()), routes(old))
        self.assertNotIn("qnapups", self.c.routes.read_text())

    def test_alias_readiness(self):
        c = edit_device(
            edit_device(BASE, device(2, "Synology DSM")), device(3, "QNAP QTS")
        )
        self.c.demo = False
        with patch("control.run", return_value="ups.status: OL") as run:
            self.c.restart(c)
        self.assertEqual(json.loads(self.c.routes.read_text()), routes(c))
        targets = [
            call.args[1] for call in run.call_args_list if call.args[0] == "upsc"
        ]
        self.assertEqual(
            targets,
            [
                "lab@127.0.0.1",
                "lab@192.168.8.1",
                "ups@192.168.8.1",
                "qnapups@192.168.8.1",
            ],
        )
        with patch("control.run", return_value="ups.status: OL") as run:
            self.c.restart(BASE)
        self.assertFalse(self.c.routes.exists())
        self.assertEqual(run.call_args_list[0].args, ("systemctl", "stop", "pnc-link"))

    def test_monitor(self):
        path = self.root / "seen"
        devices = [device(i) for i in range(2, 32)]
        seen = {d["ip"]: [120, "NUT"] for d in devices}
        path.write_text(json.dumps(seen))
        self.assertEqual(len(signals(path, devices, 149.999)), 30)
        self.assertTrue(
            all(v["connected"] for v in signals(path, devices, 149.999).values())
        )
        self.assertFalse(
            any(v["connected"] for v in signals(path, devices, 150).values())
        )
        seen[devices[0]["ip"]] = [151, "LOGIN"]
        path.write_text(json.dumps(seen))
        self.assertEqual(
            sum(v["connected"] for v in signals(path, devices, 152).values()), 1
        )
        self.assertFalse(self.c.pending.exists())

    def test_metadata_only(self):
        c = edit_device(BASE, device(2, "Synology DSM"))
        b = Bridge(routes(c))
        ip = c["devices"][0]["ip"]
        for bad in (
            b"USERNAME pnc_notify",
            b"FSD lab",
            b"PRIMARY ups",
            b"GET VAR unknown ups.status",
            b"LOGIN ups\0",
            b"PASSWORD a\nFSD ups",
            b"INSTCMD lab test",
        ):
            self.assertIsNone(b.route(bad, ip))
        self.assertIsNone(b.route(b"USERNAME monuser", "192.168.8.22"))
        self.assertIsNone(b.route(b"USERNAME upsmon", "192.168.8.22"))
        self.assertEqual(b.route(b"USERNAME monuser", ip), (b"USERNAME upsmon", None))
        self.assertEqual(
            b.route(b"GET VAR ups ups.status", ip), (b"GET VAR lab ups.status", b"ups")
        )
        self.assertEqual(
            b.translate(b'VAR lab ups.model "lab ups lab"\n', b"ups"),
            b'VAR ups ups.model "lab ups lab"\n',
        )
        b.record("192.168.8.22", "NUT")
        self.assertEqual(b.seen, {})
        b.record(ip, "NUT")
        self.assertEqual(list(b.seen), [ip])
