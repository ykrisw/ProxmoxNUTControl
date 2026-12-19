import tempfile, unittest, subprocess, sys, time
from unittest.mock import patch
from pathlib import Path
from control import DEFAULT, Control, decision, detect, render, validate
import app
from control import shutdown
from unittest.mock import Mock, call


class Policy(unittest.TestCase):
    @patch("control.run")
    def test_pve_shutdown(self, run):
        host = Mock(demo=False)
        shutdown(host)
        self.assertEqual(
            run.call_args_list,
            [
                call("systemctl", "is-active", "pve-guests.service"),
                call("systemctl", "poweroff", "--no-block"),
            ],
        )

    @patch("control.run", side_effect=subprocess.CalledProcessError(3, "systemctl"))
    def test_inactive_guests_block_shutdown(self, run):
        with self.assertRaises(subprocess.CalledProcessError):
            shutdown(Mock(demo=False))
        self.assertEqual(run.call_count, 1)

    def test_matrix(self):
        for mode, expected in {
            "off": "0000",
            "time": "0011",
            "charge": "0101",
            "any": "0111",
            "both": "0001",
        }.items():
            c = {**DEFAULT, "mode": mode}
            actual = "".join(
                str(int(decision(c, "OB DISCHRG", level, elapsed)))
                for elapsed in (299, 300)
                for level in (31, 30)
            )
            self.assertEqual(actual, expected)

    def test_invalid_reading(self):
        for level in (None, -1, float("nan"), 101):
            self.assertFalse(decision({**DEFAULT, "mode": "charge"}, "OB", level, 400))

    def test_mains(self):
        for status in ("OL", "OL OB", "OFF OB", "", "LB"):
            self.assertFalse(decision({**DEFAULT, "mode": "any"}, status, 1, 400))

    def test_driver(self):
        self.assertEqual(
            detect(' [nutdev1]\n driver = "usbhid-ups"\n driver = bad'), ["usbhid-ups"]
        )

    def test_reject(self):
        for option in [
            dict(listen="0.0.0.0"),
            dict(driver="xyz"),
            dict(name="x]\nfoo"),
            dict(seconds=True),
            dict(level=101),
            dict(mode="bad"),
            dict(users={"global": "a" * 13}),
            dict(users={"a": "x" * 13 + "\n"}),
        ]:
            with self.subTest(option=option), self.assertRaises(ValueError):
                validate({**DEFAULT, **option})

    def test_network(self):
        files = render(
            {
                **DEFAULT,
                "name": "qnapups",
                "listen": "192.168.1.2",
                "users": {"nas": "a" * 12},
            }
        )
        self.assertIn("[qnapups]", files["ups.conf"])
        self.assertIn("LISTEN 192.168.1.2 3493", files["upsd.conf"])
        self.assertIn("upsmon secondary", files["upsd.users"])


class Preview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.c = Control(self.root / ".demo")
        self.conf = {**DEFAULT, "users": {"nas": "Z" * 16}}

    def test_restore(self):
        self.c.request("save", self.conf)
        self.c.request("backup", {})
        self.c.request("save", {**self.conf, "users": {"nas": ""}, "name": "new"})
        self.assertEqual(self.c.read()["users"], self.conf["users"])
        self.assertNotIn("Z" * 16, str(self.c.status()))
        self.c.request("restore", {})
        self.assertEqual(self.c.read(), self.conf)
        self.assertEqual(self.c.backup.stat().st_mode & 0o777, 0o600)

    def test_rollback(self):
        self.c.apply(self.conf)
        with patch.object(
            self.c, "restart", side_effect=[ValueError(), None]
        ) as restart:
            with self.assertRaises(ValueError):
                self.c.apply({**self.conf, "name": "broken"})
            self.assertEqual(restart.call_count, 2)
        self.assertEqual(self.c.read(), self.conf)
        self.assertEqual(
            (self.c.root / "ups.conf").read_text(), render(self.conf)["ups.conf"]
        )

    def test_api(self):
        password = self.root / "admin"
        password.write_text(app.generate_password_hash("test-only"))
        app.attempts.clear()
        client = app.app.test_client()
        with patch.object(app, "live", False), patch.object(
            app, "password", password
        ), patch.object(app, "Control", return_value=self.c):
            self.assertEqual(client.post("/api/status", json={}).status_code, 401)
            self.assertEqual(client.post("/api/login", json="bad").status_code, 401)
            token = client.post("/api/login", json="test-only").json["token"]
            h = {"X-Session": token}
            for action, data, code in [
                ("save", self.conf, 200),
                ("status", {}, 200),
                ("shell", {}, 400),
                ("logout", {}, 200),
                ("status", {}, 401),
            ]:
                self.assertEqual(
                    client.post("/api/" + action, json=data, headers=h).status_code,
                    code,
                )

    def test_persistent_sessions(self):
        password = self.root / "admin"
        password.write_text(app.generate_password_hash("test-admin-123"))
        app.attempts.clear()
        client = app.app.test_client()

        def login():
            return {
                "X-Session": client.post("/api/login", json="test-admin-123").json[
                    "token"
                ]
            }

        def status(h):
            return client.post("/api/status", json={}, headers=h).status_code

        with patch.object(app, "password", password), patch.object(
            app, "Control", return_value=self.c
        ):
            first, other = login(), login()
            files = list((self.root / "sessions").iterdir())
            self.assertEqual(len(files), 2)
            for path in files:
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertNotIn(first["X-Session"], path.name + path.read_text())
            with patch("app.time.monotonic", return_value=10**12):
                self.assertEqual(status(first), 200)
            self.assertEqual(
                client.post("/api/logout", json={}, headers=first).status_code, 200
            )
            self.assertEqual(status(first), 401)
            self.assertEqual(status(other), 200)
            password.write_text(app.generate_password_hash("another-admin-123"))
            self.assertEqual(status(other), 401)

    def test_independent_guard(self):
        self.c.apply({**self.conf, "mode": "time", "seconds": 5})
        proc = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).with_name("control.py").resolve()),
                "demo",
            ],
            cwd=self.root,
        )

        def wait_for(predicate):
            for _ in range(100):
                self.assertIsNone(proc.poll())
                if predicate(self.c.status()):
                    return
                time.sleep(0.1)
            self.fail("guard timeout")

        try:
            self.c.request("simulate", dict(status="OB", charge=40))
            wait_for(lambda s: s["guard"] and s["guard"]["elapsed"] >= 2)
            self.c.request("simulate", dict(status="OL", charge=10))
            wait_for(lambda s: s["guard"]["elapsed"] == 0)
            self.assertFalse(self.c.status()["guard"]["fired"])
            self.c.request("simulate", dict(status="OB", charge=40))
            wait_for(lambda s: s["guard"]["fired"])
            self.assertEqual(
                sum("SIM POWER OFF" in line for line in self.c.status()["events"]), 1
            )
        finally:
            proc.terminate()
            proc.wait()
