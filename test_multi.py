"""No host services or hardware. Controlled samples and application files only."""

import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch, call

from control import (
    Control,
    Watchdog,
    DEFAULT,
    routes,
    render,
    validate,
    change_unit,
    edit_device,
    scan_devices,
    write,
)


def usb(name, serial):
    return dict(
        name=name,
        driver="usbhid-ups",
        mode="charge",
        level=35,
        seconds=300,
        usb=dict(driver="usbhid-ups", vendorid="0463", productid="ffff", serial=serial),
    )


def network(name, driver="snmp-ups"):
    n = (
        dict(address="192.0.2.211", community="LabOnlySecret")
        if driver == "snmp-ups"
        else dict(address="192.0.2.212", remote="src", port=3493)
    )
    return dict(
        name=name, driver=driver, network=n, mode="charge", level=35, seconds=300
    )


def fleet():
    return {
        **DEFAULT,
        **usb("alpha", "A1"),
        "extra": [usb("bravo", "A2"), usb("charlie", "A3")],
        "listen": "192.0.2.200",
    }


def member(i, group):
    return dict(
        old="",
        name="NAS",
        os="QNAP QuTS hero",
        user="",
        password="",
        ip=f"192.0.2.{i}",
        ups=group,
    )


class Fleet(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ctl = Control(self.root)
        self.cfg = fleet()
        self.ctl.apply(self.cfg)
        self.guard = Watchdog(self.ctl, "boot")

    def sample(self, group, status, charge=80):
        write(
            self.root / f"sim-{group}.json",
            json.dumps(
                {"ups.status": status, "battery.charge": str(charge)} if status else {}
            ),
        )

    def test_multi_ob_ol(self):
        self.sample("bravo", "OB", 75)
        self.guard.tick()
        b = self.guard.children["bravo"]
        self.assertIsNone(self.guard.since)
        self.assertIsNotNone(b.since)
        self.sample("charlie", "OB", 34)
        self.guard.tick()
        self.assertTrue(self.guard.children["charlie"].fired)
        self.assertFalse(b.fired)
        self.sample("bravo", "OB LB", 72)
        self.guard.tick()
        self.guard.tick()
        self.assertTrue(b.fired)
        log = (self.root / "events").read_text()
        self.assertEqual(log.count("GROUP bravo FSD"), 1)
        self.assertEqual(log.count("GROUP charlie FSD"), 1)
        self.assertNotIn("POWER OFF", log)
        self.sample("bravo", "OL")
        self.guard.tick()
        self.assertIsNone(b.since)
        self.assertIsNotNone(self.guard.children["charlie"].since)

    def test_host_early(self):
        self.sample("alpha", "OB", 34)
        self.sample("bravo", "OB", 80)
        self.guard.tick()
        self.assertTrue(self.guard.fired)
        self.assertFalse(self.guard.children["bravo"].fired)
        self.assertFalse(self.guard.children["charlie"].fired)
        log = (self.root / "events").read_text()
        self.assertNotIn(" FSD", log)
        self.assertEqual(log.count("SIM POWER OFF"), 1)

    def test_concurrent_thresholds(self):
        for name in ("alpha", "bravo", "charlie"):
            self.sample(name, "OB", 34)
        with patch("control.shutdown") as host, patch("control.group_fsd") as fsd:
            self.guard.tick()
            self.guard.tick()
        host.assert_called_once_with(self.ctl, "alpha", False)
        self.assertCountEqual(
            fsd.call_args_list, [call(self.ctl, k) for k in ("bravo", "charlie")]
        )

    def test_independent_loss_and_reboot(self):
        self.sample("bravo", "OB")
        self.guard.tick()
        self.sample("bravo", "")
        self.sample("charlie", "")
        self.guard.tick()
        b = self.guard.children["bravo"]
        self.assertIsNotNone(b.lost)
        self.assertIsNone(self.guard.children["charlie"].lost)
        now = time.monotonic()
        write(b.path, json.dumps(["boot", "bravo", now - 120, now - 65]))
        again = Watchdog(self.ctl, "boot")
        again.tick()
        self.assertTrue(again.children["bravo"].fired)
        self.assertFalse(again.fired)
        reboot = Watchdog(self.ctl, "next")
        reboot.tick()
        self.assertFalse(reboot.children["bravo"].fired)

    def test_background_workers(self):
        from concurrent.futures import ThreadPoolExecutor

        self.sample("bravo", "OB", 30)
        self.sample("charlie", "OB", 32)
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.guard.tick(pool)
            for job in self.guard.jobs.values():
                job.result(timeout=5)
        self.assertFalse(self.guard.fired)
        self.assertTrue(all(g.fired for g in self.guard.children.values()))

    def test_guard_preserved_during_config_change(self):
        self.sample("bravo", "OB", 30)
        old = self.cfg
        u = old["extra"][0]
        self.ctl.request("unit", dict(old="bravo", host=True))
        with patch("control.group_fsd") as send:
            Watchdog(self.ctl, "boot", "bravo").evaluate(u, old)
            send.assert_not_called()

    def test_rules(self):
        self.cfg["extra"][0].update(mode="both", seconds=60)
        self.cfg["extra"][1].update(mode="off")
        self.ctl.apply(self.cfg)
        self.sample("bravo", "OB", 20)
        self.sample("charlie", "OB LB", 1)
        self.guard.tick()
        b = self.guard.children["bravo"]
        self.assertFalse(b.fired)
        b.since -= 61
        self.guard.tick()
        self.assertTrue(b.fired)
        self.assertFalse(self.guard.children["charlie"].fired)

    def test_upgrade_rename_assignment_and_delete(self):
        legacy = {
            **DEFAULT,
            "name": "qnapups",
            "listen": "192.0.2.200",
            "qnap_compat": True,
            "users": {"admin": "abc123"},
        }
        d = member(10, "qnapups")
        d.pop("ups")
        legacy = edit_device(legacy, d)
        self.ctl.apply(legacy)
        self.assertEqual(self.ctl.status()["config"]["devices"][0]["ups"], "qnapups")
        self.ctl.request("backup", {})
        self.ctl.request("unit", dict(old="", unit=network("bravo")))
        cfg = self.ctl.read()
        self.assertEqual(cfg["devices"][0]["ups"], "qnapups")
        self.assertEqual(cfg["users"], legacy["users"])
        self.ctl.request("device", member(11, "bravo"))
        self.ctl.request("unit", dict(old="bravo", unit=network("delta")))
        self.assertEqual(self.ctl.read()["devices"][1]["ups"], "delta")
        with self.assertRaises(ValueError):
            self.ctl.request("unit", dict(old="delta"))
        self.ctl.request("unit", dict(old="delta", host=True))
        cfg = self.ctl.read()
        self.assertEqual(cfg["name"], "delta")
        self.assertEqual(cfg["devices"][0]["ups"], "qnapups")
        self.ctl.request("restore", {})
        self.assertEqual(self.ctl.read(), legacy)

    def test_reassign_host(self):
        self.ctl.request("unit", {"old": "bravo", "host": True})
        self.sample("alpha", "OB", 15)
        self.guard.tick()
        self.assertFalse(self.guard.fired)
        self.assertTrue(self.guard.children["alpha"].fired)
        with self.assertRaises(ValueError):
            self.ctl.request("unit", dict(old="bravo"))

    def test_snmp_and_remote(self):
        c = {**self.cfg, "extra": [network("snmp"), network("remote", "dummy-ups")]}
        self.ctl.apply(c)
        conf = render(c)["ups.conf"]
        self.assertIn("mode = repeater", conf)
        self.assertIn("port = src@192.0.2.212:3493", conf)
        self.assertIn("snmp_version = v2c", conf)
        self.assertNotIn("LabOnlySecret", json.dumps(self.ctl.status()))
        u = network("snmp")
        u["network"]["community"] = ""
        self.ctl.request("unit", dict(old="snmp", unit=u))
        self.assertEqual(self.ctl.read()["extra"][0], c["extra"][0])
        u = network("snmp")
        u["network"]["community"] = 'x"\n[unknown]'
        with self.assertRaises(ValueError):
            self.ctl.request("unit", dict(old="snmp", unit=u))

    def test_upstream_only(self):
        self.cfg["extra"][1] = network("remote", "dummy-ups")
        self.ctl.apply(self.cfg)
        self.sample("remote", "FSD OL")
        self.guard.tick()
        self.assertTrue(self.guard.children["remote"].fired)
        self.assertFalse(self.guard.fired)

    def test_identity(self):
        for key, value in (("serial", "a1"), ("serial", ".*"), ("productid", "FFFF\n")):
            c = fleet()
            c["extra"][0]["usb"][key] = value
            with self.assertRaises(ValueError):
                validate(c)
        c = fleet()
        del c["usb"]["serial"]
        with self.assertRaises(ValueError):
            validate(c)
        c["usb"]["vendorid"] = "051d"
        conf = render(c)["ups.conf"]
        self.assertEqual(conf.count("driver = usbhid-ups"), 3)
        self.assertIn('serial = "A2"', conf)
        self.assertIn('vendorid = "051d"', conf)

    def test_many(self):
        c = fleet()
        c["extra"] = [usb("unit" + str(i), "SN" + str(i)) for i in range(120)]
        self.assertEqual(render(c)["ups.conf"].count("driver ="), 121)

    def test_reject_unknown(self):
        with self.assertRaises(ValueError):
            edit_device(self.cfg, member(10, "other"))
        for unit in (usb("ALPHA", "new"), network("x"), network("x", "dummy-ups")):
            if "network" in unit:
                unit["network"]["address"] = "127.0.0.1"
            with self.assertRaises(ValueError):
                change_unit(self.cfg, dict(old="", unit=unit))

    def test_rollback_multi(self):
        with patch.object(
            self.ctl, "restart", side_effect=[ValueError("UPS offline"), None]
        ):
            with self.assertRaises(ValueError):
                self.ctl.request("unit", dict(old="bravo"))
        self.assertEqual(self.ctl.read(), self.cfg)
        self.assertEqual(
            (self.root / "ups.conf").read_text(), render(self.cfg)["ups.conf"]
        )

    def test_network_down(self):
        c = network("remote", "dummy-ups")
        self.ctl.demo = False
        with patch("control.run", side_effect=subprocess.TimeoutExpired("upsc", 4)):
            self.assertEqual(self.guard.measure(c), {})
