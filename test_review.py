import fcntl
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import app
from control import Control, DEFAULT, Watchdog, decision, validate, write


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ctl = Control(self.root)
        self.cfg = {**DEFAULT, "mode": "time", "seconds": 5}
        self.ctl.apply(self.cfg)
        self.guard = Watchdog(self.ctl, "boot")
        self.ctl.request("simulate", {"status": "OB", "charge": 40})
        self.guard.tick()

    def expired(self):
        self.guard.since = time.monotonic() - 10
        write(self.guard.path, json.dumps(["boot", "ups", self.guard.since]))

    def test_restart_service(self):
        self.expired()
        guard = Watchdog(self.ctl, "boot")
        guard.tick()
        self.assertTrue(guard.fired)

    def test_reboot_host(self):
        self.expired()
        guard = Watchdog(self.ctl, "next")
        guard.tick()
        self.assertFalse(guard.fired)
        self.assertEqual(self.ctl.status()["guard"]["elapsed"], 0)

    def test_disconnect_reconnect_ob(self):
        self.expired()
        with patch.object(
            self.ctl, "sample", side_effect=subprocess.TimeoutExpired("upsc", 5)
        ):
            self.guard.tick()
        self.assertFalse(self.guard.fired)
        self.assertEqual(self.ctl.status()["guard"]["source"], "unknown")
        self.guard.tick()
        self.assertTrue(self.guard.fired)

    def test_mains_during_final_check(self):
        self.expired()
        with patch.object(
            self.ctl, "sample", side_effect=[{"ups.status": "OB"}, {"ups.status": "OL"}]
        ):
            self.guard.tick()
        self.assertFalse(self.guard.fired)
        self.assertFalse(self.guard.path.exists())

    def test_conflicting_or_test_flags(self):
        for flag in ["CAL", "BYPASS", "WAIT", "STALE", "OL", "OFF"]:
            self.assertFalse(decision(self.cfg, "OB " + flag, 0, 200))

    def test_final_disconnect(self):
        self.expired()
        with patch.object(self.ctl, "sample", side_effect=[{"ups.status": "OB"}, {}]):
            self.guard.tick()
        self.assertFalse(self.guard.fired)
        self.assertIsNotNone(self.guard.since)

    def test_lock_during_shutdown(self):
        self.expired()
        with (self.root / "lock").open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                self.guard.tick()
        self.assertFalse(self.guard.fired)
        self.guard.tick()
        self.assertTrue(self.guard.fired)

    def test_shutdown_retry(self):
        self.expired()
        with patch("control.shutdown", side_effect=OSError()):
            with self.assertRaises(OSError):
                self.guard.tick()
        self.guard.tick()
        self.assertTrue(self.guard.fired)

    def test_interrupted_apply(self):
        original = (self.root / "ups.conf").read_text()
        with patch.object(self.ctl, "restart", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                self.ctl.apply({**self.cfg, "name": "new"})
        self.assertTrue(self.ctl.pending.exists())
        self.expired()
        self.guard.tick()
        self.assertFalse(self.guard.fired)
        Control(self.root).recover(False)
        self.assertEqual((self.root / "ups.conf").read_text(), original)
        self.assertFalse(self.ctl.pending.exists())
        self.assertEqual(self.ctl.read(), self.cfg)

    def test_failure_writing_config(self):
        def flaky(path, *args):
            if path == self.ctl.config and not getattr(flaky, "failed", False):
                flaky.failed = True
                raise OSError()
            write(path, *args)

        with patch("control.write", side_effect=flaky):
            with self.assertRaises(OSError):
                self.ctl.apply({**self.cfg, "name": "new"})
        self.assertEqual(self.ctl.read(), self.cfg)
        self.assertIn("[ups]", (self.root / "ups.conf").read_text())

    def test_invalid_restore(self):
        write(self.ctl.backup, json.dumps({**self.cfg, "users": {"a": "bad"}}))
        with self.assertRaises(ValueError):
            self.ctl.request("restore", {})
        self.assertEqual(self.ctl.read(), self.cfg)

    def test_validation(self):
        for extra in [
            dict(listen="127.0.0.2"),
            dict(listen="0.1.1.1"),
            dict(listen=123),
            dict(name=None),
            dict(users={"abc": "a" * 12, "ABC": "b" * 12}),
            dict(users={"test": None}),
            dict(unexpected=True),
        ]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                validate({**self.cfg, **extra})

    def test_no_live_simulator(self):
        self.ctl.demo = False
        with self.assertRaises(ValueError):
            self.ctl.request("simulate", {"status": "OB", "charge": 0})

    def test_foreign_lan_address(self):
        self.ctl.demo = False
        with patch("control.run", return_value="[]") as run:
            with self.assertRaises(ValueError):
                self.ctl.apply({**self.cfg, "listen": "192.0.2.3"})
            self.assertEqual(run.call_count, 1)
            self.assertFalse(self.ctl.pending.exists())

    def test_stale_heartbeat(self):
        self.ctl.state.write_text("invalid")
        self.assertIsNone(self.ctl.status()["guard"])

    def test_boot_recovery_after_commit_interruption(self):
        prior = {
            name: (self.root / name).read_text()
            for name in ["nut.conf", "ups.conf", "upsd.conf", "upsd.users"]
        }
        self.ctl.apply({**self.cfg, "name": "new"})
        write(self.ctl.pending, json.dumps(dict(files=prior, config=self.cfg)))
        with patch.object(self.ctl, "restart") as restart:
            self.ctl.recover(False)
            restart.assert_not_called()
        self.assertEqual(self.ctl.read(), self.cfg)
        self.assertEqual((self.root / "ups.conf").read_text(), prior["ups.conf"])

    def test_lan_readiness(self):
        self.ctl.demo = False
        with patch("control.run", return_value="ups.status: OL") as run:
            self.ctl.restart({**self.cfg, "listen": "192.0.2.3"})
            self.assertEqual(run.call_args.args, ("upsc", "ups@192.0.2.3"))

    def test_lan_failure(self):
        self.ctl.demo = False
        with patch(
            "control.run", side_effect=["", "", "", "ups.status: OL", ""]
        ), patch("control.time.monotonic", side_effect=[0, 1, 32]), patch(
            "control.time.sleep"
        ):
            with self.assertRaises(ValueError):
                self.ctl.restart({**self.cfg, "listen": "192.0.2.3"})


class Panel(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        app.sessions.clear()
        app.attempts.clear()

    def test_headers(self):
        r = self.client.get("/")
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")

    def test_host_origin(self):
        for headers, code in [
            ({"Host": "other.invalid"}, 400),
            ({"Origin": "https://other.invalid"}, 403),
            ({"Sec-Fetch-Site": "cross-site"}, 403),
        ]:
            self.assertEqual(
                self.client.post("/api/status", json={}, headers=headers).status_code,
                code,
            )

    def test_limits(self):
        self.assertEqual(self.client.post("/api/status", data="oops").status_code, 415)
        self.assertEqual(
            self.client.post("/api/login", json="X" * 17000).status_code, 413
        )

    def test_expired(self):
        app.sessions["old"] = time.monotonic() - 1
        self.assertEqual(
            self.client.post(
                "/api/restart", json={}, headers={"X-Session": "old"}
            ).status_code,
            401,
        )

    def test_throttle(self):
        for _ in range(6):
            self.assertEqual(self.client.post("/api/login", json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/login", json={}).status_code, 429)

    def test_unauthorized(self):
        with patch("app.subprocess.run") as run:
            for action in [
                "scan",
                "save",
                "backup",
                "restore",
                "restart",
                "simulate",
                "status",
            ]:
                self.assertEqual(
                    self.client.post("/api/" + action, json={}).status_code, 401
                )
            run.assert_not_called()
