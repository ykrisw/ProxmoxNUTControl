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


PNC_RECORD = LEDGER.with_name("pnc-ownership.json")


def pnc_identity():
    result = {}
    for key, fn in (("user", pwd.getpwnam), ("group", grp.getgrnam)):
        try:
            result[key] = list(fn("pnc"))
        except KeyError:
            result[key] = None
    return result


def record_pnc():
    if not PNC_RECORD.exists():
        current = pnc_identity()
        if not current["user"] or not current["group"]:
            raise ValueError("pnc: missing user or group")
        atomic(PNC_RECORD, current)


def purge_pnc():
    current = pnc_identity()
    if not any(current.values()):
        return
    saved = json.loads(PNC_RECORD.read_bytes())
    user, group = saved["user"], saved["group"]
    uid, gid = user[2:4]
    if (not 0 < uid < 1000 or not 0 < gid < 1000 or group[2] != gid or group[3]
            or user[6] != "/usr/sbin/nologin"
            or any(val and val != saved[k] for k, val in current.items())):
        raise ValueError("pnc: changed or shared account / zmienione lub współdzielone konto")
    if any(p.pw_name != "pnc" and (p.pw_uid == uid or p.pw_gid == gid)
           for p in pwd.getpwall()) or any(g.gr_name != "pnc" and
           (g.gr_gid == gid or "pnc" in g.gr_mem) for g in grp.getgrall()):
        raise ValueError("pnc: shared UID/GID or group membership")
    if referenced(uid, gid, "pnc") or busy(uid, gid, "pnc") or current != pnc_identity():
        raise ValueError("pnc: still referenced or identity changed")
    if current["user"]:
        subprocess.run(["userdel", "pnc"], check=True)
    if current["group"] and pnc_identity()["group"] == group:
        subprocess.run(["groupdel", "pnc"], check=True)
    if any(pnc_identity().values()):
        raise ValueError("pnc: account or group remains")


def atomic(path, data):
    import tempfile
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(json.dumps(data).encode())
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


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
    atomic(LEDGER, data)


def busy(uid, gid, name="nut"):
    runtime = str(RUN) if name == "nut" else "/run/pnc-guard"
    for process in PROC.iterdir():
        if not process.name.isdigit():
            continue
        try:
            for task in (process / "task").iterdir():
                for line in (task / "status").read_text(errors="replace").splitlines():
                    field, _, values = line.partition(":")
                    if field in ("Uid", "Gid", "Groups"):
                        if str(uid if field == "Uid" else gid) in values.split():
                            print(f"{name}: PID {process.name}, {field}", file=sys.stderr)
                            return True
            for link in (process / "cwd", process / "root", *(process / "fd").iterdir()):
                try:
                    target = os.readlink(link)
                except FileNotFoundError:
                    continue
                if target == runtime or target.startswith(runtime + "/"):
                    print(f"{name}: PID {process.name}, {target}", file=sys.stderr)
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


def referenced(uid, gid, account="nut"):
    # Include mounted data and symlink ownership. Never follow symlinks.
    result = subprocess.run(
        ["find", SCAN_ROOT, "-ignore_readdir_race", "(", "-path", "/proc", "-o", "-path", "/sys", ")",
         "-prune", "-o", "!", "-path", str(RUN), "!", "-path", str(RUN / "upssched"),
         "(", "-uid", str(uid), "-o", "-gid", str(gid), ")", "-print", "-quit"],
        stdout=subprocess.PIPE, check=True, timeout=120)
    if result.stdout:
        print(f"{account}: UID/GID → {os.fsdecode(result.stdout).strip()}", file=sys.stderr)
        return True
    # Check inactive services, scheduled jobs and tmpfiles declarations too.
    pattern = re.compile(rb"(?<![\w.-])" + account.encode() + rb"(?![\w.-])")
    for base in CONFIG:
        for root, _, files in os.walk(base, onerror=walk_error):
            for name in files:
                path = Path(root) / name
                if stat.S_ISREG(path.lstat().st_mode):
                    if any(pattern.search(line) for line in path.read_bytes().splitlines()
                           if not line.lstrip().startswith(b"#")):
                        print(f"{account}: {path}", file=sys.stderr)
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
            return f"unverified runtime directory: {name}"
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
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as exc:
        reason = f"incomplete verification or cleanup failure: {exc}"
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
    if sys.argv[1] in ("pnc-record", "pnc-purge"):
        try:
            (record_pnc if sys.argv[1] == "pnc-record" else purge_pnc)()
        except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
            print(f"pnc: {exc}", file=sys.stderr)
            sys.exit(2)
    elif sys.argv[1] == "purge":
        sys.exit(0 if finish() else 2)
    else:
        record(sys.argv[1])
