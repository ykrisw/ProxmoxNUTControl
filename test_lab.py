import ipaddress
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock, call
from app import app
from control import DEFAULT, Control, Watchdog, shutdown, validate
import lan


class HTTPS(unittest.TestCase):
    def test_bind(self):
        for ip, port, net in [
            ("0.0.0.0", "8443", "10.0.0.1/32"),
            ("10.0.0.1", "8443", "0.0.0.0/0"),
            ("10.0.0.1", "8006", "10.0.0.0/24"),
            ("10.0.0.1", "3493", "10.0.0.0/24"),
            ("10.0.0.1", "8443\n", "10.0.0.0/24"),
            ("10.0.0.1", "65536", "10.0.0.0/24"),
        ]:
            with self.subTest(port=port), self.assertRaises(ValueError):
                lan.validate(ip, port, net)
        self.assertEqual(
            lan.validate("10.0.0.1", "8443", "192.168.1.80")[2], "192.168.1.80/32"
        )

    def test_allowlist(self):
        client = app.test_client()
        with patch.dict(
            app.config,
            LAN=("10.0.0.1", "8443", ipaddress.ip_network("10.0.0.4/32")),
            TRUSTED_HOSTS=["10.0.0.1"],
        ):
            for url, remote, code in [
                ("https://10.0.0.1:8443", "10.0.0.4", 200),
                ("https://10.0.0.1:8443", "10.0.0.5", 403),
                ("http://10.0.0.1:8443", "10.0.0.4", 403),
                ("https://10.0.0.1:9443", "10.0.0.4", 403),
            ]:
                r = client.get(
                    "/",
                    base_url=url,
                    environ_overrides={"REMOTE_ADDR": remote},
                    headers={"X-Forwarded-For": "10.0.0.4"},
                )
                self.assertEqual(r.status_code, code)


class Emergency(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ctl = Control(Path(tmp.name))
        self.c = {**DEFAULT, "mode": "both", "seconds": 3600, "level": 1}
        self.ctl.apply(self.c)
        self.guard = Watchdog(self.ctl, "same")
        self.ob = {"ups.status": "OB", "battery.charge": "80"}

    def test_critical(self):
        for change in [
            {"ups.status": "OB LB"},
            {"battery.charge": "10"},
            {"battery.runtime": "60"},
        ]:
            self.assertEqual(
                self.guard.reason(self.c, {**self.ob, **change}, 1), "CRITICAL"
            )
        for v in [{"ups.status": "OL LB"}, {"ups.status": "OB CAL LB"}, self.ob]:
            self.assertIsNone(self.guard.reason(self.c, v, 2))
        self.assertIsNone(self.guard.reason(DEFAULT, {"ups.status": "OB LB"}, 3))

    def test_loss_and_restart(self):
        self.assertIsNone(self.guard.reason(self.c, {}, 0))
        self.guard.reason(self.c, self.ob, 1)
        self.assertIsNone(self.guard.reason(self.c, {}, 2))
        self.assertIsNone(self.guard.reason(self.c, {}, 61))
        fresh = Watchdog(self.ctl, "same")
        self.assertEqual(fresh.reason(self.c, {}, 62), "COMM LOST")
        self.assertIsNone(fresh.reason(self.c, {"ups.status": "OL"}, 63))
        self.assertIsNone(fresh.reason(self.c, {}, 200))

    def test_mains_at_deadline(self):
        self.guard.reason(self.c, self.ob, 1)
        self.guard.reason(self.c, {}, 2)
        with patch.object(self.ctl, "sample", side_effect=[{}, {"ups.status": "OL"}]):
            self.guard.tick()
        self.assertFalse(self.guard.fired)
        self.assertIsNone(self.guard.since)

    def test_lost_only_after_ob(self):
        self.guard.reason(self.c, self.ob, 1)
        self.guard.reason(self.c, {}, 2)
        with patch.object(self.ctl, "sample", return_value={}):
            self.guard.tick()
            self.guard.tick()
        self.assertTrue(self.guard.fired)
        self.assertEqual(
            (self.ctl.root / "events").read_text().count("SIM POWER OFF"), 1
        )

    def test_secret_and_reserved_name(self):
        with self.assertRaises(ValueError):
            validate({**self.c, "users": {"PNC_NOTIFY": "x" * 16}})
        self.assertNotIn("pnc_notify", str(self.ctl.status()))
        self.assertNotIn("instcmd", (self.ctl.nut / "upsd.users").read_text())

    @patch("control.os.path.lexists", return_value=True)
    @patch("control.run")
    def test_killpower_blocks(self, run, exists):
        with self.assertRaises(ValueError):
            shutdown(Mock(demo=False), "ups")
        run.assert_not_called()

    @patch("control.os.path.lexists", return_value=False)
    @patch("control.run")
    @patch("control.notify_clients", side_effect=OSError())
    def test_unreachable_upsd(self, notify, run, exists):
        self.ctl.demo = False
        shutdown(self.ctl, "ups", True)
        self.assertEqual(notify.call_args.kwargs["grace"], 0)
        self.assertEqual(
            run.call_args_list,
            [
                call("systemctl", "is-active", "pve-guests.service"),
                call("systemctl", "poweroff", "--no-block"),
            ],
        )

    @patch("control.os.path.lexists", side_effect=[False, True])
    @patch("control.run")
    @patch("control.notify_clients", return_value="CLIENT WAIT EXPIRED")
    def test_killpower_during_wait(self, notify, run, exists):
        self.ctl.demo = False
        with self.assertRaisesRegex(ValueError, "powerdown"):
            shutdown(self.ctl, "ups")
        self.assertEqual(notify.call_args.kwargs["grace"], 15)
        run.assert_called_once_with("systemctl", "is-active", "pve-guests.service")

    def test_remote_shutdown_blocks_maintenance(self):
        remote = dict(self.c, driver="dummy-ups")
        with patch.object(self.ctl, "sample", return_value={"ups.status": "FSD OL"}):
            with self.assertRaisesRegex(ValueError, "mains"):
                self.ctl.safe_change(remote)
            self.ctl.safe_change(self.c)
        with patch.object(self.ctl, "sample", return_value={"ups.status": "OL CHRG"}):
            self.ctl.safe_change(remote)


class RemoteStatus(unittest.IsolatedAsyncioTestCase):
    async def test_repeater_unavailable(self):
        from unittest.mock import AsyncMock
        from bridge import Bridge

        bridge = Bridge(dict(names=["local"], upstream="remote@192.0.2.1:3493"))
        for status in ("", "  ", "WAIT", "STALE", "OL STALE", "NOCOMM"):
            upstream = Mock(
                readline=AsyncMock(
                    return_value=f'VAR remote ups.status "{status}"\n'.encode()
                )
            )
            client = Mock(drain=AsyncMock())
            backend = Mock()
            with self.subTest(status=status), patch(
                "asyncio.open_connection", return_value=(upstream, Mock())
            ):
                await bridge.exchange(
                    b"GET VAR local ups.status",
                    b"local",
                    None,
                    backend,
                    client,
                    "192.0.2.2",
                )
                backend.write.assert_not_called()
                client.write.assert_called_once_with(b"ERR DATA-STALE\n")
