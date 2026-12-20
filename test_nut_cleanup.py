"""Exercise the real ledger and filesystem with isolated accounts and procfs."""
import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import nut_cleanup as nc


class NutCleanup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.run_dir = root / "nut"
        self.sub = self.run_dir / "upssched"
        self.proc = root / "proc"
        self.boot = self.proc / "sys/kernel/random/boot_id"
        self.boot.parent.mkdir(parents=True)
        self.boot.write_text("a")
        self.enterContext(patch.multiple(nc, PROC=self.proc, RUN=self.run_dir,
                                         LEDGER=root / "ledger"))
        self.user = self.group = None
        self.uid, self.gid = 120, 121
        self.enterContext(patch("nut_cleanup.lookup", side_effect=lambda f:
                                self.user if f == nc.pwd.getpwnam else self.group))
        self.enterContext(patch("pwd.getpwall", return_value=[]))
        self.enterContext(patch("grp.getgrall", return_value=[]))
        self.ref = self.enterContext(patch("nut_cleanup.referenced", return_value=False))
        self.commands = self.enterContext(patch("subprocess.run", side_effect=self.delete))
        nc.record("before")
        self.user = ["nut", "x", self.uid, self.gid, "", "/var/lib/nut", "/usr/sbin/nologin"]
        self.group = ["nut", "x", self.gid, []]
        self.sub.mkdir(parents=True)
        real = nc.inventory

        def snapshot():
            data = real()
            for attrs in data["dirs"].values():
                attrs[:2] = [self.uid, self.gid]
            return data

        self.enterContext(patch("nut_cleanup.inventory", side_effect=snapshot))
        nc.record("after")

    def delete(self, cmd, **kwargs):
        if cmd == ["userdel", "nut"]:
            self.user = None
        elif cmd == ["groupdel", "nut"]:
            self.group = None
        else:
            self.fail(cmd)

    def retained(self):
        with contextlib.redirect_stderr(io.StringIO()) as log:
            nc.finish()
        self.assertIn("retained", log.getvalue())
        self.commands.assert_not_called()

    def test_owned(self):
        self.assertEqual(nc.LEDGER.stat().st_mode & 0o777, 0o600)
        nc.purge()
        self.assertFalse(nc.remaining(nc.inventory()))
        self.assertEqual(nc.purge(), "already clean")

    def test_before_install(self):
        import json
        nc.LEDGER.write_text(json.dumps(dict(before=nc.inventory(), after=nc.inventory())))
        self.retained()

    def test_no_proof(self):
        nc.LEDGER.write_text("{}")
        self.retained()
        nc.LEDGER.unlink()
        self.retained()

    def test_changed_user_or_shared_group(self):
        self.user[2] += 1
        self.retained()
        self.user[2] -= 1
        self.group[3].append("other")
        self.retained()

    def test_primary_group(self):
        from types import SimpleNamespace
        with patch("pwd.getpwall", return_value=[
                SimpleNamespace(pw_name="other", pw_uid=456, pw_gid=self.gid)]):
            self.retained()

    def test_nonempty(self):
        other = self.sub / "external"
        other.touch()
        self.retained()
        self.assertTrue(other.exists())

    def test_recreated_directory(self):
        self.sub.rename(self.run_dir / "old")
        self.sub.mkdir()
        self.retained()

    def test_symlink(self):
        self.sub.rmdir()
        self.sub.symlink_to(self.proc)
        self.retained()
        self.assertTrue(self.boot.exists())

    def test_reboot(self):
        self.boot.write_text("b")
        self.sub.rmdir()
        self.sub.mkdir()
        nc.purge()
        self.assertFalse(nc.remaining(nc.inventory()))

    def test_process(self):
        task = self.proc / "42/task/42"
        task.mkdir(parents=True)
        for status in ("Uid: 0 120 0 0", "Gid: 121", "Groups: 1 121"):
            (task / "status").write_text(status)
            self.retained()
        (task / "status").write_text("Uid: 0")
        (self.proc / "42/fd").mkdir()
        (self.proc / "42/fd/2").symlink_to(self.sub)
        self.retained()

    def test_reference_or_scan_error(self):
        self.ref.return_value = True
        self.retained()
        self.ref.side_effect = PermissionError()
        self.retained()

    def test_final_verification(self):
        self.commands.side_effect = None
        with contextlib.redirect_stderr(io.StringIO()) as log:
            nc.finish()
        self.assertIn("user, group", log.getvalue())


class ReferenceScan(unittest.TestCase):
    def test_real_find_and_inactive_unit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.multiple(nc, SCAN_ROOT=tmp, CONFIG=(tmp,)):
                self.assertTrue(nc.referenced(os.getuid(), os.getgid()))
                self.assertFalse(nc.referenced(999999, 999999))
                (root / "external.service").write_text("[Service]\nUser=nut\n")
                self.assertTrue(nc.referenced(999999, 999999))
