"""Observe NUT's udev changes per kernel device instance. Never replay by bus ID."""
import contextlib
import grp
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

PROC = Path("/proc")
SYS = Path("/sys/bus/usb/devices")
DEV = Path("/dev/bus/usb")
ROOT = Path("/run/pnc-usb")
BOOT = Path("/proc/sys/kernel/random/boot_id")
RULE = Path("/usr/lib/udev/rules.d/62-nut-usbups.rules")


def supported():
    pairs = {}
    for line in RULE.read_text().splitlines():
        if line.lstrip().startswith("#") or 'GROUP="nut"' not in line:
            continue
        ids = dict(re.findall(r'ATTR\{(idVendor|idProduct)\}=="([\da-fA-F]{4})"', line))
        mode = re.search(r'MODE="(0?[0-7]{3})"', line)
        if len(ids) == 2 and mode:
            pairs[(ids["idVendor"].lower(), ids["idProduct"].lower())] = int(mode[1], 8)
    if not pairs:
        raise ValueError(f"Unsupported NUT rules: {RULE}")
    return pairs


def device(path):
    pair = tuple((path / k).read_text().strip().lower() for k in ("idVendor", "idProduct"))
    bus, number = (int((path / k).read_text()) for k in ("busnum", "devnum"))
    return pair, DEV / f"{bus:03d}/{number:03d}"


def present():
    for path in SYS.glob("*"):
        try:
            pair, node = device(path)
        except FileNotFoundError:
            continue
        yield path, pair, node


def attributes(st):
    return [st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode)]


@contextlib.contextmanager
def opened(path, pair, node):
    # Pin the inode without opening the USB interface or trusting any ledger path.
    fd = os.open(node, os.O_NOFOLLOW | os.O_PATH)
    try:
        st = os.fstat(fd)
        serial = path / "serial"
        if not stat.S_ISCHR(st.st_mode) or (path / "dev").read_text().strip() != (
            f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
        ) or device(path) != (pair, node):
            raise ValueError(f"{node}: USB identity mismatch")
        identity = [BOOT.read_text().strip(), str(path.resolve()), *pair, st.st_rdev,
                    st.st_dev, st.st_ino, path.stat().st_ino,
                    hashlib.sha256(serial.read_bytes()).hexdigest() if serial.exists() else None]
        key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        yield fd, ROOT / (key + ".json"), attributes(st)
    finally:
        os.close(fd)


def save(file, data):
    ROOT.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
        tmp.write(json.dumps(data).encode())
    os.replace(tmp.name, file)


def observe(stage, path):
    pair, node = device(path)
    mode = supported().get(pair)
    if mode is None:
        return False
    with opened(path, pair, node) as (fd, file, current):
        if stage == "before":
            if not file.exists():
                # PROGRAM runs before udev commits its pending MODE/GROUP.
                # This is identity evidence, not a final system permissions policy.
                save(file, {"original": current})
        elif file.exists():
            data = json.loads(file.read_bytes())
            expected = [data["original"][0], grp.getgrnam("nut").gr_gid, mode]
            if current == expected and current != data["original"]:
                data["applied"] = current
                save(file, data)
    return True


def activate(refresh=True):
    pairs = supported()
    if refresh:
        subprocess.run(["udevadm", "control", "--reload-rules"], check=True)
        for path, pair, node in present():
            if pair not in pairs:
                continue
            observe("before", path)
            subprocess.run(["udevadm", "trigger", "--action=add", "--subsystem-match=usb",
                            "--attr-match=idVendor=" + pair[0], "--attr-match=idProduct=" + pair[1],
                            str(path.resolve())], check=True)
        subprocess.run(["udevadm", "settle", "--timeout=30"], check=True)
    for path, pair, node in present():
        if pair not in pairs:
            continue
        if refresh:
            observe("after", path)
        if subprocess.run(["runuser", "-u", "nut", "--", "/usr/bin/test",
                           "-r", str(node), "-a", "-w", str(node)]).returncode:
            raise PermissionError(f"{node} {':'.join(pair)}: nut needs read/write access. "
                                  "Sprawdź lokalne reguły / Check local udev rules.")


def restore():
    if not ROOT.exists():
        return
    for path, pair, node in present():
        with opened(path, pair, node) as (fd, file, current):
            if not file.exists():
                continue
            data = json.loads(file.read_bytes())
            original = data["original"]
            if current == data.get("restored", original) and not data.get("restoring"):
                continue
            applied = data.get("applied")
            if not applied or applied[0] != original[0] or applied[1] != grp.getgrnam("nut").gr_gid:
                raise ValueError(f"{node}: no confirmed NUT change / brak potwierdzenia")
            intermediate = [*original[:2], applied[2]]
            if current != applied and not (data.get("restoring") and current in (intermediate, [*original[:2], 0o600])):
                raise ValueError(f"{node}: permissions changed externally / obca zmiana uprawnień")
            for proc in PROC.glob("[0-9]*"):
                try:
                    for link in (proc / "fd").iterdir():
                        if proc.name == str(os.getpid()) and link.name == str(fd):
                            continue
                        try:
                            target = os.readlink(link)
                        except FileNotFoundError:
                            continue
                        if target == str(node):
                            raise ValueError(f"{node}: in use / używane, PID {proc.name}")
                except FileNotFoundError:
                    continue
            if RULE.exists():
                raise ValueError(f"{node}: NUT rules still present")
            data["restoring"] = True
            save(file, data)
            pinned = f"/proc/self/fd/{fd}"
            if attributes(os.fstat(fd)) != current:
                raise ValueError(f"{node}: concurrent change")
            if current[1] != original[1]:
                os.chown(pinned, -1, original[1])
            # Legacy records may contain the kernel's initial 0666. Never replay
            # that transient mode. Only the post-purge rules decide final access.
            os.chmod(pinned, 0o600)
            if not os.path.samestat(os.fstat(fd), node.lstat()) or device(path) != (pair, node):
                raise ValueError(f"{node}: device replaced")
            subprocess.run(["udevadm", "trigger", "--action=add", "--settle",
                            "--subsystem-match=usb", "--attr-match=idVendor=" + pair[0],
                            "--attr-match=idProduct=" + pair[1], str(path.resolve())], check=True)
            subprocess.run(["udevadm", "settle", "--timeout=30"], check=True)
            final = attributes(os.fstat(fd))
            if (not os.path.samestat(os.fstat(fd), node.lstat()) or device(path) != (pair, node)
                    or final[1] == applied[1]):
                raise ValueError(f"{node}: restoration failed")
            del data["restoring"]
            data["restored"] = final
            save(file, data)
            print(f"{node}: przywrócono uprawnienia / permissions restored")


if __name__ == "__main__":
    action = sys.argv[1]
    try:
        if action in ("before", "after"):
            if not RULE.is_file() or not observe(action, Path("/sys" + os.environ["DEVPATH"])):
                sys.exit(1)
        elif action == "restore":
            restore()
        else:
            activate(action == "activate")
    except PermissionError as exc:
        print(exc, file=sys.stderr)
        sys.exit(3)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"NUT USB ({action}): {exc}")
