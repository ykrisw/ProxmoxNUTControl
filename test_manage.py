"""Run a relocated copy as non-root. Only explicitly listed commands exist on PATH."""

import os
import shutil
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
        for name in ["app.py", "control.py"]:
            shutil.copy(name, r / name)
        for name in ["static", "templates", "systemd"]:
            shutil.copytree(name, r / name)
        for cmd in "dirname flock mv cp chmod touch rm mktemp".split():
            (r / "bin" / cmd).symlink_to(shutil.which(cmd))
        stub = r / "bin/stub"
        stub.write_text("""#!/bin/bash
cmd=${0##*/}
echo "$cmd $1" >> "$ROOT/ops"
case $cmd in
 pveversion) echo pve-manager/9.1 ;;
 dpkg-query|getent|pgrep) exit 1 ;;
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
   if [[ ${*: -1} == password ]]; then touch "$ROOT/etc/pnc/admin"; fi ;;
 ss) echo "${PORT:-}" ;;
esac
""")
        stub.chmod(0o700)
        for (
            cmd
        ) in "pveversion systemctl apt-get runuser useradd userdel visudo install chown python3 ss dpkg-query getent pgrep upsdrvsvcctl".split():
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
        self.invoke("install", "--clean-host")
        self.assertTrue((self.root / "var/lib/pnc/owned").exists())

    def test_lifecycle(self):
        self.invoke("check")
        self.invoke("install", success=False)
        self.install()
        self.invoke("install", "--clean-host", success=False)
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

    def test_conflicts(self):
        self.invoke("install", "--clean-host", success=False, port="busy")
        (self.root / "etc/nut").mkdir()
        self.invoke("install", "--clean-host", success=False)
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
