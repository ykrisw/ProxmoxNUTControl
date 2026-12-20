"""Installer-only inventory. No paths or command arguments come from the ledger."""
import grp
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys

LEDGER = Path("/var/lib/pnc/nut-ownership.json")
RUN = Path("/run/nut")
PROC = Path("/proc")


def lookup(fn):
    try:
        return list(fn("nut"))
    except KeyError:
        return None


def inventory():
    dirs = {}
    for path in (RUN, RUN / "upssched"):
        try:
            st = path.lstat()
        except FileNotFoundError:
            break
        if not stat.S_ISDIR(st.st_mode) or path.is_mount():
            raise ValueError("unexpected runtime path")
        dirs[path.name] = [st.st_uid, st.st_gid, st.st_mode, st.st_dev, st.st_ino]
    return dict(user=lookup(pwd.getpwnam), group=lookup(grp.getgrnam), dirs=dirs,
                boot=(PROC / "sys/kernel/random/boot_id").read_text().strip())


def record(stage):
    if stage == "before":
        data = {}
    else:
        data = json.loads(LEDGER.read_text())
    data[stage] = inventory()
    with LEDGER.open("x" if stage == "before" else "w") as out:
        os.fchmod(out.fileno(), 0o600)
        json.dump(data, out)


def busy(uid, gid):
    for process in PROC.iterdir():
        if not process.name.isdigit():
            continue
        try:
            for task in (process / "task").iterdir():
                for line in (task / "status").read_text(errors="replace").splitlines():
                    field, _, values = line.partition(":")
                    if field in ("Uid", "Gid", "Groups"):
                        if str(uid if field == "Uid" else gid) in values.split():
                            return True
            for link in (process / "cwd", process / "root", *(process / "fd").iterdir()):
                try:
                    target = os.readlink(link)
                except FileNotFoundError:
                    continue
                if target == str(RUN) or target.startswith(str(RUN) + "/"):
                    return True
        except FileNotFoundError:
            if process.exists():
                return True
    return False


SCAN_ROOT = "/"
CONFIG = ("/etc/systemd", "/usr/lib/systemd/system", "/run/systemd/system",
          "/etc/tmpfiles.d", "/usr/lib/tmpfiles.d", "/etc/cron.d", "/etc/init.d",
          "/usr/local/lib/systemd/system", "/etc/sudoers.d", "/etc/cron.daily",
          "/etc/cron.hourly", "/etc/cron.weekly", "/etc/cron.monthly",
          "/var/spool/cron/crontabs", "/etc/supervisor")


def referenced(uid, gid):
    # Include mounted data and symlink ownership. Never follow symlinks.
    result = subprocess.run(
        ["find", SCAN_ROOT, "(", "-path", "/proc", "-o", "-path", "/sys", ")",
         "-prune", "-o", "!", "-path", str(RUN), "!", "-path", str(RUN / "upssched"),
         "(", "-uid", str(uid), "-o", "-gid", str(gid), ")", "-print", "-quit"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=120)
    if result.stdout:
        return True
    # Check inactive services, scheduled jobs and tmpfiles declarations too.
    pattern = re.compile(rb"(?<![\w.-])(?:nut|/run/nut)(?![\w.-])")
    for base in CONFIG:
        for root, _, files in os.walk(base, onerror=walk_error):
            for name in files:
                path = Path(root) / name
                if stat.S_ISREG(path.lstat().st_mode):
                    if any(pattern.search(line) for line in path.read_bytes().splitlines()
                           if not line.lstrip().startswith(b"#")):
                        return True
    return False


def walk_error(error):
    if not isinstance(error, FileNotFoundError):
        raise error


def cleanup(now, before, after):
    if before["user"] or before["group"] or before["dirs"]:
        return "pre-existing NUT resources"
    user, group = after["user"], after["group"]
    if not user or not group or user[5] != "/var/lib/nut" or group[3] or user[3] != group[2]:
        return "unconfirmed or shared identity"
    uid, gid = user[2:4]
    if not (0 < uid < 1000 and 0 < gid < 1000 and
            user[6] in ("/usr/sbin/nologin", "/bin/false", "/sbin/nologin")):
        return "unexpected system account"
    if (now["user"] and now["user"] != user) or (now["group"] and now["group"] != group):
        return "changed account"
    if any(p.pw_name != "nut" and (p.pw_uid == uid or p.pw_gid == gid)
           for p in pwd.getpwall()) or any(g.gr_name != "nut" and
           (g.gr_gid == gid or "nut" in g.gr_mem) for g in grp.getgrall()):
        return "shared account or group"
    for name, attrs in now["dirs"].items():
        # tmpfiles recreates the recorded runtime directories after boot.
        length = 5 if now["boot"] == after["boot"] else 3
        # Debian ships both root:nut and nut:nut tmpfiles rules for /run/nut.
        if length == 3 and name == "nut" and name in after["dirs"]:
            attrs = [after["dirs"][name][0], *attrs[1:]] if attrs[0] in (0, uid) else attrs
        if (attrs[:length] != after["dirs"].get(name, [])[:length]
                or attrs[0] not in (0, uid) or attrs[1] != gid):
            return "unverified runtime directory"
    if referenced(uid, gid) or busy(uid, gid) or inventory() != now:
        return "files, configuration, processes or changed resources"
    if now["dirs"]:
        fd = os.open(RUN, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if os.fstat(fd).st_ino != now["dirs"]["nut"][4]:
                return "changed runtime directory"
            if "upssched" in now["dirs"]:
                os.rmdir("upssched", dir_fd=fd)
            RUN.rmdir()  # Never remove contents.
        finally:
            os.close(fd)
    if now["user"]:
        subprocess.run(["userdel", "nut"], check=True)
    # Debian may already have removed the private group with userdel.
    if now["group"] and lookup(grp.getgrnam) == group:
        subprocess.run(["groupdel", "nut"], check=True)
    return "cleanup attempted"


def remaining(state):
    return [k for k in ("user", "group") if state[k]] + list(state["dirs"])


def purge():
    now = inventory()
    if remaining(now):
        if not LEDGER.exists():
            return "missing ownership record"
        data = json.loads(LEDGER.read_text())
        return cleanup(now, data["before"], data["after"])
    return "already clean"


def finish():
    try:
        reason = purge()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        reason = "incomplete verification or cleanup failure"
    try:
        left = remaining(inventory())
    except (OSError, ValueError):
        left = ["unknown or unsafe path"]
    if left:
        print("WARNING: NUT resources retained (" + reason + "): " + ", ".join(left),
              file=sys.stderr)
        return False
    else:
        print("Verified: no nut user, group, /run/nut or /run/nut/upssched")
        return True


if __name__ == "__main__":
    if sys.argv[1] == "purge":
        sys.exit(0 if finish() else 2)
    else:
        record(sys.argv[1])
