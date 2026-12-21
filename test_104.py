"""Regression tests for the USB lifecycle, password rotation and account cleanup."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app
import control
import nut_cleanup as nc
import nut_usb as usb


class USB(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        self.enterContext(patch.multiple(usb, PROC=root/"proc", SYS=root/"sys", DEV=root/"dev", BOOT=root/"boot",
                                       ROOT=root/"records", RULE=root/"rules"))
        usb.PROC.mkdir()
        (usb.PROC / str(os.getpid())).symlink_to("/proc/self")
        usb.BOOT.write_text("a")
        usb.RULE.write_text(''.join(
            f'ATTR{{idVendor}}=="{vid}", ATTR{{idProduct}}=="{pid}", MODE="664", GROUP="nut"\n'
            for vid, pid in (("0463", "ffff"), ("051d", "0002"))))
        self.enterContext(patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=110)))
        self.enterContext(patch("stat.S_ISCHR", return_value=True))
        # Ordinary temporary files have rdev 0. Model ownership without privileges.
        self.policy = [0, 23, 0o640]
        self.attrs = {}
        self.enterContext(patch("nut_usb.attributes", side_effect=lambda st: list(self.attrs[st.st_ino])))
        self.chown = self.enterContext(patch("os.chown", side_effect=self.setgroup))
        self.chmod = self.enterContext(patch("os.chmod", side_effect=self.setmode))
        self.run = self.enterContext(patch("subprocess.run", side_effect=self.command))

    def setgroup(self, path, uid, gid):
        self.assertEqual(uid, -1)
        self.attrs[os.stat(path).st_ino][1] = gid

    def setmode(self, path, mode):
        self.attrs[os.stat(path).st_ino][2] = mode

    def command(self, args, **kw):
        if args[:2] == ["udevadm", "trigger"]:
            path = Path(args[-1])
            if usb.RULE.exists():
                self.event(path)
            else:
                self.assertIn("--settle", args)
                self.attrs[usb.device(path)[1].stat().st_ino][:] = self.policy

        return SimpleNamespace(returncode=0)

    def plug(self, number=2, vid="0463", pid="ffff"):
        path = usb.SYS / f"2-{number}"
        path.mkdir(parents=True)
        for k, v in dict(idVendor=vid, idProduct=pid, devnum=number, busnum=2,
                         dev="0:0", serial="unit").items():
            (path / k).write_text(str(v))
        node = usb.device(path)[1]
        node.parent.mkdir(parents=True, exist_ok=True)
        node.touch()
        self.attrs[node.stat().st_ino] = [0, 23, 0o640]
        return path, self.attrs[node.stat().st_ino]

    def event(self, path):
        if usb.observe("before", path):
            self.attrs[usb.device(path)[1].stat().st_ino][:] = [0, 110, 0o664]
            usb.observe("after", path)

    def restore(self):
        rule = usb.RULE.read_bytes()
        usb.RULE.unlink()
        try:
            usb.restore()
        finally:
            usb.RULE.write_bytes(rule)

    def test_pending_boot_mode_and_custom_policy(self):
        usb.activate()
        usb.BOOT.write_text("reboot")
        path, attrs = self.plug()
        attrs[:] = [0, 0, 0o666]
        self.event(path)
        usb.activate()
        self.policy = [0, 0, 0o664]
        self.restore()
        self.assertEqual(attrs, self.policy)
        self.assertTrue(all(c.args[1] != 0o666 for c in self.chmod.call_args_list))
        usb.BOOT.write_text("another")
        attrs[:] = [0, 0, 0o666]
        self.event(path)
        self.policy = [0, 29, 0o660]
        self.restore()
        self.assertEqual(attrs, self.policy)

    def test_connected_multiple_and_unrelated(self):
        _, a = self.plug()
        _, b = self.plug(5, "051d", "0002")
        _, other = self.plug(9, "abcd", "1234")
        usb.activate()
        usb.activate()
        self.assertEqual(a, [0, 110, 0o664])
        self.assertEqual(other, [0, 23, 0o640])
        triggers = [x.args[0] for x in self.run.call_args_list if "trigger" in x.args[0]]
        self.assertEqual(len(triggers), 4)
        self.assertTrue(all("--subsystem-match=usb" in t for t in triggers))
        self.restore()
        self.assertEqual(a, other)
        self.assertEqual(b, other)
        self.restore()
        self.assertEqual(self.chown.call_count, 2)

    def test_late_and_reconnect(self):
        usb.activate()
        first, _ = self.plug()
        self.event(first)
        first.rename(usb.SYS.parent / "removed")
        second, attrs = self.plug(12)
        attrs[:] = [0, 0, 0o664]
        self.event(second)
        self.policy = [0, 0, 0o664]
        self.restore()
        self.assertEqual(attrs, [0, 0, 0o664])
        self.assertEqual(self.chown.call_count, 1)

    def test_boot_and_reused_number(self):
        path, attrs = self.plug()
        self.event(path)
        usb.BOOT.write_text("b")
        self.restore()
        self.chown.assert_not_called()
        self.policy = [0, 17, 0o600]
        attrs[:] = self.policy
        self.event(path)
        self.restore()
        self.assertEqual(attrs, [0, 17, 0o600])

    def test_changed_identity(self):
        path, _ = self.plug()
        self.event(path)
        for key in ("serial", "idVendor", "idProduct"):
            (path / key).write_text("0000")
            self.restore()
            self.chown.assert_not_called()

    def test_external_change(self):
        path, attrs = self.plug()
        self.event(path)
        attrs[2] = 0o600
        with self.assertRaises(ValueError):
            self.restore()
        self.chown.assert_not_called()

    def test_unconfirmed(self):
        path, attrs = self.plug()
        usb.observe("before", path)
        attrs[1] = 110
        with self.assertRaises(ValueError):
            self.restore()
        self.chown.assert_not_called()

    def test_in_use(self):
        path, _ = self.plug()
        self.event(path)
        with usb.device(path)[1].open(), self.assertRaises(ValueError):
            self.restore()
        self.chown.assert_not_called()

    def test_retry_after_chgrp(self):
        path, attrs = self.plug()
        self.event(path)
        self.chmod.side_effect = PermissionError()
        with self.assertRaises(PermissionError):
            self.restore()
        self.chmod.side_effect = self.setmode
        self.restore()
        self.assertEqual(attrs, [0, 23, 0o640])

    def test_permission_failure(self):
        self.plug()
        self.run.side_effect = lambda *a, **kw: SimpleNamespace(returncode=1)
        with self.assertRaises(PermissionError):
            usb.activate(False)


class Password(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = Path(t.name)/"admin"
        self.path.write_text(app.generate_password_hash("x"))
        self.enterContext(patch.multiple(app, live=False, password=self.path, attempts=app.deque()))
        self.client = app.app.test_client()
        self.current = self.login("x")
        self.data = dict(current="x", new="y", repeat="y")

    def login(self, value):
        return self.client.post("/api/login", json=value).json["token"]

    def submit(self, **changes):
        return self.client.post("/api/password", json={**self.data, **changes},
                                headers={"X-Session": self.current})

    def test_invalidate_all(self):
        second = self.login("x")
        self.assertTrue(self.submit().json["changed"])
        for token in (self.current, second):
            self.current = token
            self.assertEqual(self.submit().status_code, 401)
        self.assertEqual(self.client.post("/api/login", json="x").status_code, 401)
        self.assertTrue(self.login("y"))

    def test_validation(self):
        old = self.path.read_bytes()
        for invalid in [dict(new=""), dict(current=""), dict(repeat="z"),
                        dict(new="a"*257, repeat="a"*257), dict(current="wrong")]:
            self.assertEqual(self.submit(**invalid).status_code, 400)
        self.assertEqual(old, self.path.read_bytes())
        self.assertTrue(self.submit(new="ą"*256, repeat="ą"*256).json["changed"])

    def test_unauthorized(self):
        self.assertEqual(self.client.post("/api/password", json=self.data).status_code, 401)
        self.assertEqual(self.client.post("/api/password", json=self.data, headers={
            "Origin":"https://other.invalid", "X-Session":self.current}).status_code, 403)

    def test_rate(self):
        for _ in range(6):
            self.assertEqual(self.submit(current="bad").status_code, 400)
        self.assertEqual(self.submit().status_code, 429)

    def test_live_permissions(self):
        with patch("os.chown") as chown, patch("grp.getgrnam", return_value=SimpleNamespace(gr_gid=104)):
            self.assertTrue(control.change_password(self.data, self.path, True)["changed"])
            self.assertEqual(chown.call_args.args[1:], (0, 104))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)


class PNCAccount(unittest.TestCase):
    def test_shared_and_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"ledger"
            identity = dict(user=["pnc","x",129,130,"","/home/pnc","/usr/sbin/nologin"],
                            group=["pnc","x",130,[]])
            with patch.object(nc,"PNC_RECORD",path), patch.object(nc,"pnc_identity",
                    side_effect=lambda:identity.copy()), patch("pwd.getpwall",return_value=[]), patch(
                    "grp.getgrall",return_value=[]), patch.object(nc,"busy",return_value=False), patch.object(
                    nc,"referenced",return_value=True) as ref, patch("subprocess.run") as run:
                nc.record_pnc()
                with self.assertRaises(ValueError):
                    nc.purge_pnc()
                run.assert_not_called()
                ref.return_value=False
                run.side_effect=lambda cmd,**kw:identity.update(
                    {"user" if cmd[0]=="userdel" else "group":None})
                nc.purge_pnc()
                self.assertEqual([c.args[0] for c in run.call_args_list],
                                 [["userdel","pnc"],["groupdel","pnc"]])
