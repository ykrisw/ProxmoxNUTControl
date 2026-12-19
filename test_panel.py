"""Panel metadata and error responses, without probing hardware."""

import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from control import Control, DEFAULT, error_code, rpc, scan_devices


class PanelData(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ctl = Control(tmp.name)
        self.ctl.apply(
            {
                **DEFAULT,
                "name": "qnapups",
                "mode": "charge",
                "level": 35,
                "users": {"nas": "NotForDisplay"},
            }
        )

    def test_eaton_usb(self):
        devices = scan_devices("""[nutdev1]
    driver = "usbhid-ups"
    port = "auto"
    vendor = "Eaton"
    product = "Ellipse PRO 1600"
    serial = "private"
[nutdev2]
    driver = blazer_usb
    manufacturer = "Other"
    model = "Lab UPS"
""")
        self.assertEqual(
            devices,
            [
                dict(
                    driver="usbhid-ups", manufacturer="Eaton", model="Ellipse PRO 1600"
                ),
                dict(driver="blazer_usb", manufacturer="Other", model="Lab UPS"),
            ],
        )
        self.assertEqual(scan_devices("Scanning USB bus."), [])

    def test_scan_and_empty(self):
        self.ctl.demo = False
        with patch("control.run", side_effect=["", '[nutdev1]\n driver="usbhid-ups"']):
            self.assertEqual(
                self.ctl.request("scan", {}), {"drivers": [], "devices": []}
            )
            self.assertEqual(self.ctl.request("scan", {})["drivers"], ["usbhid-ups"])

    def test_safe_causes(self):
        for reason, code in [
            ("Data stale", "stale"),
            ("Driver not connected", "disconnected"),
            ("Unknown UPS", "unknown_ups"),
            ("Connection refused", "refused"),
        ]:
            exc = subprocess.CalledProcessError(
                1, ["upsc"], stderr=reason + " token=NotForDisplay"
            )
            self.assertEqual(error_code(exc), code)
        with patch.object(self.ctl, "sample", side_effect=exc):
            result = self.ctl.status()
            self.assertEqual(result["read_error"], "refused")
            self.assertNotIn("NotForDisplay", json.dumps(result))

    def test_rollback_response(self):
        with patch.object(
            self.ctl, "restart", side_effect=[ValueError("UPS offline"), None]
        ):
            result = rpc(self.ctl, "save", dict(DEFAULT))
        self.assertEqual(result, {"error": "offline", "rollback": "done"})
        self.assertEqual(self.ctl.read()["level"], 35)
        self.assertEqual(self.ctl.read()["name"], "qnapups")

    def test_recovery_failure(self):
        with patch.object(self.ctl, "restart", side_effect=ValueError("UPS offline")):
            result = rpc(self.ctl, "save", dict(DEFAULT))
        self.assertEqual(result, {"error": "offline", "rollback": "failed"})

    def test_journal_separate(self):
        self.ctl.demo = False
        self.ctl.log("UPS OB DISCHRG")

        def run(*args, **kw):
            if args[0] == "systemctl":
                return "active"
            if args[0] == "upsc":
                return "ups.status: BYPASS\nbattery.runtime: 1892\ndriver.parameter.password: hidden"
            return "systemd: Original message\ntoken=private\nNotForDisplay"

        with patch("control.run", side_effect=run):
            s = self.ctl.status()
        self.assertEqual(
            s["values"], {"ups.status": "BYPASS", "battery.runtime": "1892"}
        )
        self.assertIn("systemd: Original message", s["journal"])
        self.assertNotIn("systemd", str(s["events"]))
        self.assertIn("UPS OB DISCHRG", str(s["events"]))
        for secret in ["private", "NotForDisplay", "hidden"]:
            self.assertNotIn(secret, json.dumps(s))
