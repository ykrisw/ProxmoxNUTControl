import json
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from control import (
    Control,
    DEFAULT,
    SERIAL,
    Watchdog,
    change_unit,
    render,
    validate,
    redact,
)
from test_multi import network


class Connections(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ctl = Control(Path(tmp.name))
        self.v3 = network("secure")
        self.v3["network"] = dict(
            address="192.0.2.17",
            secName="monitor",
            authProtocol="SHA256",
            authPassword=secrets.token_hex(16),
            privPassword=secrets.token_hex(16),
        )
        base = dict(mode="off", seconds=300, level=30)
        self.wire = dict(base, name="wire", driver="blazer_ser", tty="/dev/ttyUSB0")
        self.apc = dict(
            base,
            name="nis",
            driver="apcupsd-ups",
            network=dict(address="192.0.2.18", port=3551),
        )
        self.cfg = dict(
            DEFAULT,
            extra=[
                network("old"),
                network("remote", "dummy-ups"),
                self.v3,
                self.apc,
                self.wire,
            ],
        )

    def test_mixed_upgrade(self):
        original = dict(DEFAULT, extra=self.cfg["extra"][:2])
        self.ctl.apply(original)
        for u in self.cfg["extra"][2:]:
            self.ctl.request("unit", dict(old="", unit=u))
        c = self.ctl.read()
        self.assertEqual(c["extra"], self.cfg["extra"])
        conf = render(c)["ups.conf"]
        for line in (
            "snmp_version = v2c",
            "snmp_version = v3",
            "secLevel = authPriv",
            "privProtocol = AES",
            "port = 192.0.2.18:3551",
            "port = /dev/ttyUSB0",
            "mode = repeater",
            "port = auto",
        ):
            self.assertIn(line, conf)
        self.ctl.request("backup", {})
        self.ctl.request("unit", dict(old="secure", host=True))
        self.assertEqual(self.ctl.read()["network"], self.v3["network"])
        self.ctl.request("restore", {})
        self.assertEqual(self.ctl.read(), c)

    def test_redaction_and_update(self):
        self.ctl.apply(self.cfg)
        for name in ("secure", "wire", "nis"):
            self.ctl.request("unit", dict(old=name, host=True))
            self.assertEqual(self.ctl.read()["name"], name)
            public = json.dumps(self.ctl.status())
            for key in ("authPassword", "privPassword"):
                self.assertNotIn(self.v3["network"][key], public)
                self.assertEqual(
                    redact("driver.parameter." + key + ": value", []), "[…]"
                )
        n = dict(self.v3["network"], authPassword="", privPassword="")

        def edit(**changes):
            return change_unit(
                self.cfg,
                dict(old="secure", unit=dict(self.v3, network=dict(n, **changes))),
            )

        self.assertEqual(edit()["extra"][2], self.v3)
        for change in (
            dict(address="192.0.2.19"),
            dict(secName="another"),
            dict(privPassword="short"),
            dict(authPassword='abcdefgh"\n driver = x'),
            dict(community="mix"),
            dict(authProtocol="bad"),
        ):
            with self.assertRaises(ValueError):
                edit(**change)

    def test_serial_validation(self):
        for driver in SERIAL:
            validate(
                dict(
                    DEFAULT,
                    driver=driver,
                    tty="/dev/serial/by-id/usb-Lab_101-if00-port0",
                )
            )
        for path in (
            "/etc/passwd",
            "/dev/tty0",
            "/dev/ttyS1\n[ups]",
            "/dev/serial/by-id/../../null",
            "/dev/serial/by-id/..",
        ):
            with self.assertRaises(ValueError):
                validate(dict(DEFAULT, driver="apcsmart", tty=path))
        for unit in (
            dict(self.wire, name="copy"),
            dict(self.wire, driver="usbhid-ups", name="mixed"),
            dict(self.wire, name="bad", network=self.apc["network"]),
        ):
            with self.assertRaises(ValueError):
                validate(dict(self.cfg, extra=[self.wire, unit]))

    def test_serial_alias_collision(self):
        c = dict(
            DEFAULT,
            extra=[
                self.wire,
                dict(self.wire, name="copy", tty="/dev/serial/by-id/usb-test"),
            ],
        )
        self.ctl.demo = False
        with patch("control.require_local"), patch.object(
            Path, "resolve", return_value=Path("/dev/ttyUSB0")
        ), patch.object(
            Path, "is_char_device", return_value=True
        ), self.assertRaisesRegex(
            ValueError, "tty"
        ):
            self.ctl.apply(c)

    def test_nis_validation(self):
        for bad in (0, 65536, True, "3551"):
            with self.assertRaises(ValueError):
                validate(
                    dict(
                        DEFAULT,
                        **dict(self.apc, network=dict(self.apc["network"], port=bad))
                    )
                )

    def test_history_flags(self):
        g = Watchdog(self.ctl, "boot")
        for i, flags in enumerate(
            ("OL", "OL CHRG", "OL CHRG", "BYPASS", "OB LB DISCHRG", "FSD OB LB")
        ):
            g.observe("ups", flags, i)
        lines = (self.ctl.root / "events").read_text()
        self.assertEqual(lines.count("OL CHRG"), 1)
        self.assertIn("UPS BYPASS", lines)
        self.assertIn("UPS FSD OB LB", lines)
