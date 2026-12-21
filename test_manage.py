"""Run a relocated copy as non-root. Only explicitly listed commands exist on PATH."""

import os
import shutil
import sys
from unittest.mock import patch
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipIf(os.geteuid() == 0, "Never run the installer harness as root")
class Installer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        r = self.root = Path(temp.name)
        for name in [
            "etc/pve",
            "etc/sudoers.d",
            "etc/systemd/system",
            "run/pnc-guard",
            "bin",
            "opt",
            "var/lib",
        ]:
            (r / name).mkdir(parents=True, exist_ok=True)
        for name in ["nut_usb.py", "nut_cleanup.py", "app.py", "control.py", "lan.py", "bridge.py"]:
            shutil.copy(name, r / name)
        for name in ["static", "templates", "systemd"]:
            shutil.copytree(name, r / name)
        for cmd in "dirname flock mv cp cmp chmod touch rm rmdir mktemp".split():
            (r / "bin" / cmd).symlink_to(shutil.which(cmd))
        stub = r / "bin/stub"
        stub.write_text("""#!/bin/bash
cmd=${0##*/}
echo "$cmd $1" >> "$ROOT/ops"
case $cmd in
 pveversion) echo pve-manager/9.1 ;;
 apt-get)
   if [[ $1 == --no-remove && -f $ROOT/stop-apt ]]; then exit 1; fi
   if [[ $1 == --no-remove && -f $ROOT/packages ]]; then touch "$ROOT/installed"; fi
   if [[ $1 == -s && -f $ROOT/packages ]]; then
     if [[ $2 == --no-remove ]]; then
       echo 'Inst gunicorn (1)'
       echo 'Inst python3-flask [1] (2)'
       echo 'Inst libunused (1)'
       echo 'Inst libshared (1)'
     else
       for pkg in gunicorn python3-flask libunused unrelated; do echo "Remv $pkg [1]"; done
     fi
   fi ;;
 apt-mark) [[ $1 == -f="$ROOT"/var/lib/pnc/apt.* ]] ;;
 runuser) if [[ -f $ROOT/stop-ready ]]; then exit 1; fi ;;
 dpkg) if [[ $1 == --purge && -f $ROOT/stop-purge ]]; then exit 1; fi
   echo "$*" >> "$ROOT/dpkg-args"; if [[ -e $ROOT/dependency ]]; then exit 1; fi ;;
 dpkg-query)
   if [[ -f $ROOT/installed && ${*: -1} =~ ^(gunicorn|libunused|libshared)$ ]]; then echo installed; else exit 1; fi ;;
 getent|pgrep) exit 1 ;;
 systemctl)
   if [[ $1 == show ]]; then echo not-found; fi
   if [[ $1 == restart && -f $ROOT/fault ]]; then rm "$ROOT/fault"; exit 1; fi
   if [[ $1 == enable && $2 == --now ]]; then touch "$ROOT/run/pnc-guard/state"; fi ;;
 install)
   args=()
   while (($#)); do
     if [[ $1 == -g ]]; then shift 2; else args+=("$1"); shift; fi
   done
   /usr/bin/install "${args[@]}" ;;
 visudo) /bin/cat >/dev/null ;;
 python3)
   if [[ $2 == nut_cleanup.py ]]; then echo "$3" >> "$ROOT/ledger"; fi
   if [[ $3 == purge && -f $ROOT/retained ]]; then exit 2; fi
   if [[ $3 == configure ]]; then echo config > "$ROOT/etc/pnc/lan.env"; fi
   if [[ ${*: -1} == password ]]; then
     if [[ -f $ROOT/interrupt ]]; then exit 1; fi
     echo hash > "$ROOT/etc/pnc/admin"
   fi ;;
 ss) echo "${PORT:-}" ;;
esac
""")
        stub.chmod(0o700)
        for (
            cmd
        ) in "pveversion udevadm systemctl dpkg apt-get apt-mark runuser useradd userdel visudo install chown python3 ss dpkg-query getent pgrep upsdrvsvcctl".split():
            (r / "bin" / cmd).symlink_to(stub)
        script = Path("manage.sh").read_text().replace("$EUID == 0", "$EUID != 0")
        script = script.replace("/usr/sbin:/usr/bin:/sbin:/bin", str(r / "bin"))
        for name in ["/usr/bin/python3", "/usr/bin/pveversion"]:
            script = script.replace(name, str(r / "bin" / Path(name).name))
        for path in ["/opt/pnc", "/var/lib/pnc", "/etc/", "/run/"]:
            script = script.replace(path, str(r) + path)
        (r / "manage.sh").write_text(script)

    def invoke(self, *args, success=True, port=""):
        res = subprocess.run(
            ["/bin/bash", str(self.root / "manage.sh"), *args],
            env={"ROOT": str(self.root), "PORT": port},
            capture_output=True,
            text=True,
            timeout=8,
        )
        self.assertEqual(res.returncode == 0, success, res.stderr + res.stdout)
        return res

    def install(self):
        self.invoke("install", "--clean-host", "192.168.5.1", "8443", "192.168.5.10/32")
        self.assertTrue((self.root / "var/lib/pnc/owned").exists())

    def test_resume_packages_and_readiness(self):
        args = ("install", "--clean-host", "192.168.5.1", "8443", "192.168.5.10/32")
        for stage in ("stop-apt", "stop-ready"):
            stop = self.root / stage
            stop.touch()
            self.invoke(*args, success=False)
            self.assertTrue((self.root / "var/lib/pnc/installing").is_file())
            stop.unlink()
        admin = self.root / "etc/pnc/admin"
        admin.write_text("preserved")
        self.install()
        self.assertEqual(admin.read_text(), "preserved")
        self.assertFalse((self.root / "var/lib/pnc/installing").exists())

    def test_desktop_password_pipe(self):
        from werkzeug.security import check_password_hash
        stub = self.root / "bin/stub"
        stub.write_text(stub.read_text().replace(
            'echo hash > "$ROOT/etc/pnc/admin"',
            f'exec "{sys.executable}" "$ROOT/opt/pnc/app.py" password'
        ))
        source = self.root / "app.py"
        admin = self.root / "etc/pnc/admin"
        source.write_text(source.read_text().replace("/etc/pnc/admin", str(admin)))
        value = " ą $(id) & '% "
        result = subprocess.run(
            ["/bin/bash", str(self.root / "manage.sh"), "install", "--clean-host",
             "192.168.5.1", "8443", "192.168.5.10/32"],
            env={"ROOT":str(self.root), "PNC_DESKTOP":"1", "PORT":""},
            input=((value+"\n")*2).encode(), capture_output=True, timeout=12)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(value.encode(), result.stdout + result.stderr)
        self.assertTrue(check_password_hash(admin.read_text(), value))

    def test_real_admin_password(self):
        import app

        # Run the installer and real credential writer in the relocated tree.
        stub = self.root / "bin/stub"
        stub.write_text(stub.read_text().replace(
            'echo hash > "$ROOT/etc/pnc/admin"',
            f'exec "{sys.executable}" "$ROOT/opt/pnc/app.py" password < "$ROOT/input"'
        ))
        source = self.root / "app.py"
        admin = self.root / "etc/pnc/admin"
        source.write_text(source.read_text().replace("/etc/pnc/admin", str(admin)))
        entry = self.root / "input"
        entry.write_text("\n")
        self.invoke("install", "--clean-host", "192.168.5.1", "8443", "192.168.5.10/32",
                    success=False)
        self.assertFalse(admin.exists())
        entry.write_text("x\nx\n")
        self.install()
        self.assertTrue(admin.read_text().startswith("pbkdf2:sha256:1000000$"))
        with patch.object(app, "password", admin), patch.object(app, "live", False), patch.object(
            app, "attempts", app.deque()
        ):
            client = app.app.test_client()
            def login(value):
                return client.post("/api/login", json=value, base_url="https://localhost")

            token = login("x").json["token"]
            self.assertEqual(login("").status_code, 401)
            before = admin.read_bytes()
            for rejected in ("\n", "a\nb\n", "y" * 257 + "\n"):
                entry.write_text(rejected)
                self.invoke("password", success=False)
                self.assertEqual(admin.read_bytes(), before)
            for new in (" ", "ą! #", "z" * 256):
                entry.write_text(new + "\n" + new + "\n")
                self.invoke("password")
                self.assertEqual(login(new).status_code, 200)
            self.assertEqual(login("x").status_code, 401)
            self.assertEqual(client.post("/api/status", json={},
                headers={"X-Session": token}).status_code, 401)

    def test_interrupted(self):
        stop = self.root / "interrupt"
        stop.touch()
        self.invoke(
            "install",
            "--clean-host",
            "192.168.5.1",
            "8443",
            "192.168.5.10/32",
            success=False,
        )
        stop.unlink()
        self.assertIn("Resuming", self.invoke("check").stdout)
        nut = self.root / "etc/nut"
        nut.mkdir()
        (nut / "ups.conf").write_text("[foreign]\n")
        self.invoke("check", success=False)
        (nut / "ups.conf").write_text("# no UPS")
        self.install()
        self.invoke("check", success=False)
        (self.root / "etc/pnc/admin").unlink()
        self.install()

    def test_tls_lifecycle(self):
        self.install()
        units = self.root / "etc/systemd/system"
        folder = self.root / "etc/pnc"
        for file in ("server.crt", "server.key", "tls.backup", "tls.error"):
            (folder / file).write_text("original")
        self.invoke("update")
        self.assertEqual((folder / "server.crt").read_text(), "original")
        self.assertEqual((folder / "server.key").read_text(), "original")
        self.assertIn("OnCalendar=daily", (units / "pnc-tls.timer").read_text())
        self.assertIn("Persistent=true", (units / "pnc-tls.timer").read_text())
        self.assertIn("lan.py daily", (units / "pnc-tls.service").read_text())
        self.assertIn("lan.py recover", (units / "pnc-web.service").read_text())
        self.invoke("renew-tls")
        self.invoke("restore-tls")
        (folder / ".tls-abcdefgh").touch()
        stage = folder / ".pnc-stage-abcdefgh"
        stage.mkdir()
        (stage / "server.key").touch()
        self.invoke("uninstall", "--disable-protection", "--purge-nut")
        self.assertEqual((self.root / "ledger").read_text().splitlines(), ["before", "after", "pnc-record", "pnc-record", "pnc-purge", "purge"])
        self.assertFalse(folder.exists())
        self.assertFalse((self.root / "run/pnc-manage.lock").exists())
        self.assertFalse(list(units.glob("pnc-tls.*")))

    def test_lifecycle(self):
        self.invoke("check")
        self.invoke("install", success=False)
        self.install()
        self.invoke(
            "install",
            "--clean-host",
            "192.168.5.1",
            "8443",
            "192.168.5.10/32",
            success=False,
        )
        self.invoke("password")
        self.invoke("update")
        self.assertEqual(
            (self.root / "etc/sudoers.d/pnc").stat().st_mode & 0o777, 0o440
        )
        self.invoke("uninstall", success=False)
        self.invoke("uninstall", "--disable-protection")
        self.assertFalse((self.root / "opt/pnc").exists())
        self.assertFalse((self.root / "etc/sudoers.d/pnc").exists())
        self.assertFalse((self.root / "var/lib/pnc/owned").exists())
        self.assertTrue((self.root / "var/lib/pnc").exists())

    def test_upgrade_from_preview1(self):
        self.install()
        unit = self.root / "etc/systemd/system/pnc-link.service"
        bridge = self.root / "opt/pnc/bridge.py"
        unit.unlink()
        bridge.unlink()
        cfg = self.root / "var/lib/pnc/config.json"
        cfg.write_text('{"name":"legacy"}')
        self.invoke("update")
        self.assertTrue(unit.exists() and bridge.exists())
        self.assertEqual(cfg.read_text(), '{"name":"legacy"}')
        (cfg.parent / "routes").write_text("{}")
        self.invoke("uninstall", "--disable-protection")
        self.assertFalse(unit.exists())
        self.assertIn("systemctl restart", (self.root / "ops").read_text())

    def test_snmp_package_ownership(self):
        self.install()
        marker = self.root / "var/lib/pnc/managed-snmp"
        self.assertTrue(marker.is_file())
        self.invoke("uninstall", "--disable-protection", "--purge-nut")
        self.assertIn(
            "--purge nut-server nut-client nut-snmp",
            (self.root / "dpkg-args").read_text(),
        )
        self.install()
        marker.unlink()
        self.invoke("uninstall", "--disable-protection", "--purge-nut")
        self.assertEqual(
            (self.root / "dpkg-args").read_text().splitlines()[-1],
            "--purge nut-server nut-client",
        )

    def test_selective_dependencies(self):
        (self.root / "packages").touch()
        self.install()
        self.invoke("uninstall", "--disable-protection", "--purge-nut")
        self.assertEqual(
            (self.root / "dpkg-args").read_text().splitlines()[-1],
            "--purge nut-server nut-client nut-snmp gunicorn libunused",
        )
        self.assertFalse((self.root / "var/lib/pnc").exists())

    def test_check_lock(self):
        import fcntl
        lock = self.root / "run/pnc-manage.lock"
        self.invoke("check")
        self.assertFalse(lock.exists())
        with lock.open("a") as active:
            fcntl.flock(active, fcntl.LOCK_EX)
            self.invoke("check", success=False)
            self.assertTrue(lock.stat().st_ino == os.fstat(active.fileno()).st_ino)

    def test_purge_reinstall(self):
        self.install()
        self.invoke("lan", "192.168.5.1", "9443", "192.168.5.10/32")
        (self.root / "etc/nut").mkdir()
        (self.root / "etc/nut/ups.conf").touch()
        self.invoke("uninstall", "--disable-protection", "--purge-nut")
        for path in ("etc/nut", "var/lib/pnc", "etc/pnc", "opt/pnc"):
            self.assertFalse((self.root / path).exists())
        self.install()

    def test_retained_resources_reported(self):
        self.install()
        (self.root / "retained").touch()
        result = self.invoke("uninstall", "--disable-protection", "--purge-nut", success=False)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("No conflict detected", result.stdout)
        self.assertIn("requires review", result.stderr)
        self.assertTrue((self.root / "var/lib/pnc/managed-nut").exists())
        calls = (self.root / "dpkg-args").read_text()
        (self.root / "retained").unlink()
        self.invoke("uninstall", "--disable-protection", "--purge-nut")
        self.assertEqual(calls, (self.root / "dpkg-args").read_text())
        self.assertFalse((self.root / "var/lib/pnc").exists())
        self.install()

    def test_interrupted_package_purge(self):
        self.install()
        stop = self.root / "stop-purge"
        stop.touch()
        args = ("uninstall", "--disable-protection", "--purge-nut")
        self.invoke(*args, success=False)
        self.assertTrue((self.root / "var/lib/pnc/nut-stopped").exists())
        self.invoke("update", success=False)
        stop.unlink()
        self.invoke(*args)
        self.invoke("check")
        self.install()

    def test_abandon_install(self):
        for stage in ("stop-apt", "interrupt", "stop-ready"):
            with self.subTest(stage=stage):
                stop = self.root / stage
                stop.touch()
                self.invoke("install", "--clean-host", "192.168.5.1", "8443",
                            "192.168.5.10/32", success=False)
                stop.unlink()
                self.invoke("uninstall", "--disable-protection", "--purge-nut")
                self.assertFalse((self.root / "etc/udev/rules.d/61-pnc-usb.rules").exists())
                self.assertFalse((self.root / "var/lib/pnc").exists())
                self.invoke("check")
        self.install()

    def test_purge_guards(self):
        self.install()
        args = ("uninstall", "--disable-protection", "--purge-nut")
        (self.root / "dependency").touch()
        self.invoke(*args, success=False)
        (self.root / "dependency").unlink()
        (self.root / "etc/nut").mkdir()
        extra = self.root / "etc/nut/unrelated"
        extra.touch()
        self.invoke(*args, success=False)
        self.assertTrue(extra.exists())
        extra.unlink()
        (self.root / "var/lib/pnc/managed-nut").unlink()
        self.invoke(*args, success=False)
        self.assertTrue((self.root / "var/lib/pnc/owned").exists())

    def test_conflicts(self):
        self.invoke(
            "install",
            "--clean-host",
            "192.168.5.1",
            "8443",
            "192.168.5.10/32",
            success=False,
            port="busy",
        )
        (self.root / "etc/nut").mkdir()
        self.invoke(
            "install",
            "--clean-host",
            "192.168.5.1",
            "8443",
            "192.168.5.10/32",
            success=False,
        )
        self.assertNotIn("apt-get", (self.root / "ops").read_text())

    def test_cluster(self):
        (self.root / "etc/pve/corosync.conf").touch()
        self.invoke("check", success=False)

    def test_rollback(self):
        self.install()
        old = (self.root / "opt/pnc/app.py").read_bytes()
        (self.root / "app.py").write_text("# new")
        (self.root / "fault").touch()
        res = self.invoke("update", success=False)
        self.assertIn("Restoring", res.stderr)
        self.assertEqual((self.root / "opt/pnc/app.py").read_bytes(), old)
