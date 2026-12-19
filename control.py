import fcntl, ipaddress, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path

DRIVERS = (
    "usbhid-ups",
    "blazer_usb",
    "nutdrv_qx",
    "bcmxcp_usb",
    "richcomm_usb",
    "tripplite_usb",
)
DEFAULT = dict(
    name="ups",
    driver=DRIVERS[0],
    listen="127.0.0.1",
    users={},
    mode="off",
    seconds=300,
    level=30,
)
UNITS = ["nut-server", "pnc-guard"]


def check(ok):
    if not ok:
        raise ValueError("invalid")


def validate(c):
    check(isinstance(c, dict) and c.keys() == DEFAULT.keys())
    check(
        re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,30}", c["name"])
        and c["name"].lower() != "global"
    )
    check(
        c["driver"] in DRIVERS and c["mode"] in ("off", "time", "charge", "any", "both")
    )
    ip = ipaddress.IPv4Address(c["listen"])
    check(
        str(ip) == c["listen"]
        and not (ip.is_unspecified or ip.is_multicast or ip.is_reserved)
    )
    for k, a, b in [("seconds", 5, 86400), ("level", 1, 100)]:
        check(type(c[k]) is int and a <= c[k] <= b)
    check(isinstance(c["users"], dict) and len(c["users"]) <= 32)
    for u, p in c["users"].items():
        check(
            re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,30}", u)
            and u.lower() != "global"
            and re.fullmatch("[a-zA-Z0-9_.-]{12,80}", p)
        )
    return c


def render(c):
    validate(c)
    listen = "LISTEN 127.0.0.1 3493\n"
    if c["listen"] != "127.0.0.1":
        listen += f"LISTEN {c['listen']} 3493\n"
    return {
        "nut.conf": "MODE=netserver\n",
        "ups.conf": f"[{c['name']}]\n driver = {c['driver']}\n port = auto\n",
        "upsd.conf": listen,
        "upsd.users": "".join(
            f"[{u}]\n password = {p}\n upsmon secondary\n"
            for u, p in c["users"].items()
        ),
    }


def run(*args, timeout=15):
    return subprocess.run(
        args, capture_output=True, text=True, check=True, timeout=timeout
    ).stdout


def detect(raw):
    return [
        d for d in re.findall(r'^\s*driver\s*=\s*"?([\w-]+)', raw, re.M) if d in DRIVERS
    ]


def write(path, data, hostfile=False):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if hostfile:
            import grp

            os.chown(tmp, 0, grp.getgrnam("nut").gr_gid)
            os.chmod(tmp, 0o640)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def decision(c, status, charge, elapsed):
    flags = status.split()
    if "OB" not in flags or "OL" in flags or "OFF" in flags:
        return False
    timer = elapsed >= c["seconds"]
    low = charge is not None and 0 <= charge <= c["level"]
    return dict(
        off=False, time=timer, charge=low, any=timer or low, both=timer and low
    )[c["mode"]]


class Control:
    def __init__(self, demo=None):
        self.demo = demo is not None
        self.root = Path(demo) if self.demo else Path("/var/lib/pnc")
        self.root.mkdir(mode=0o700, exist_ok=True)
        self.nut = self.root if self.demo else Path("/etc/nut")
        self.config = self.root / "config.json"
        self.backup = self.root / "backup.json"
        self.sim = self.root / "sim.json"

    def read(self):
        return json.loads(self.config.read_text()) if self.config.exists() else DEFAULT

    def log(self, event):
        with (self.root / "events").open("a") as f:
            print(time.strftime("%F %T"), event, file=f)

    def sample(self, c):
        if self.demo:
            return (
                json.loads(self.sim.read_text())
                if self.sim.exists()
                else {
                    "ups.status": "OL",
                    "battery.charge": "100",
                    "input.voltage": "230",
                    "ups.load": "22",
                }
            )
        raw = run("upsc", c["name"] + "@127.0.0.1", timeout=5)
        return dict(line.split(": ", 1) for line in raw.splitlines() if ": " in line)

    def restart(self, c):
        if self.demo:
            return
        run("systemctl", "restart", "nut-driver-enumerator.service", timeout=60)
        run("systemctl", "restart", "nut-driver.target", timeout=60)
        run("systemctl", "restart", "nut-server", timeout=60)
        for i in range(12):
            try:
                if self.sample(c).get("ups.status"):
                    return
            except subprocess.SubprocessError:
                pass
            time.sleep(1)
        raise ValueError("UPS offline")

    def apply(self, c):
        files = render(c)
        old = self.read()
        previous = {
            p: p.read_text() if p.exists() else None
            for p in (self.nut / k for k in files)
        }
        try:
            for k, v in files.items():
                write(self.nut / k, v, not self.demo)
            self.restart(c)
            write(self.config, json.dumps(c))
        except Exception:
            for p, v in previous.items():
                if v is None:
                    p.unlink(missing_ok=True)
                else:
                    write(p, v, not self.demo)
            self.log("ROLLBACK")
            if self.config.exists():
                self.restart(old)
            elif not self.demo:
                run("systemctl", "stop", "nut-server", "nut-driver.target")
            raise
        self.log("APPLY " + c["name"])

    def request(self, action, data):
        if action == "status":
            return self.status()
        if action == "scan":
            return {
                "drivers": (
                    [DRIVERS[0]] if self.demo else detect(run("nut-scanner", "-U"))
                )
            }
        with (self.root / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            c = self.read()
            if action == "save":
                check(isinstance(data, dict) and isinstance(data.get("users"), dict))
                data["users"] = {
                    u: p or c["users"].get(u) for u, p in data["users"].items()
                }
                self.apply(validate(data))
            elif action == "backup" and self.config.exists():
                write(self.backup, json.dumps(c))
            elif action == "restore":
                self.apply(json.loads(self.backup.read_text()))
            elif action == "restart" and self.config.exists():
                self.restart(c)
            elif action == "simulate" and self.demo:
                check(
                    data["status"] in ("OB", "OL") and 0 <= int(data["charge"]) <= 100
                )
                write(
                    self.sim,
                    json.dumps(
                        {
                            "ups.status": data["status"],
                            "battery.charge": str(int(data["charge"])),
                            "ups.load": "22",
                            "input.voltage": "230" if data["status"] == "OL" else "0",
                        }
                    ),
                )
            else:
                raise ValueError()
            self.log(action.upper())
            return {"ok": True}

    def status(self):
        c = self.read()
        try:
            values = self.sample(c) if self.demo or self.config.exists() else {}
        except (OSError, subprocess.SubprocessError):
            values = {}
        logs = self.root / "events"
        events = []
        if logs.exists():
            with logs.open("rb") as stream:
                stream.seek(max(0, logs.stat().st_size - 8192))
                events = stream.read().decode(errors="replace").splitlines()[-40:]
        services = {}
        if not self.demo:
            for unit in UNITS:
                services[unit] = run(
                    "systemctl", "show", "-p", "ActiveState", "--value", unit
                ).strip()
            events += run(
                "journalctl",
                "-u",
                "nut-server",
                "-u",
                "pnc-guard",
                "-n",
                "15",
                "--no-pager",
            ).splitlines()
        state = self.root / "state"
        return dict(
            config={**c, "users": list(c["users"])},
            configured=self.config.exists(),
            backup=self.backup.exists(),
            values=values,
            events=events,
            services=services,
            guard=(
                json.loads(state.read_text())
                if state.exists() and time.time() - state.stat().st_mtime < 15
                else None
            ),
        )


def shutdown(control):
    if control.demo:
        control.log("SIM POWER OFF")
        return
    run("systemctl", "is-active", "pve-guests.service")
    control.log("POWER OFF")
    run("systemctl", "poweroff", "--no-block")


def guard(control):
    since = last = None
    fired = False
    while True:
        try:
            c = control.read()
            v = control.sample(c) if control.config.exists() else {}
            status = v.get("ups.status", "")
            if last != (c["name"], status):
                control.log("UPS " + (status or "?"))
                if last and last[0] != c["name"]:
                    since = None
                last = (c["name"], status)
            if (
                "OB" not in status.split()
                or "OL" in status.split()
                or "OFF" in status.split()
            ):
                since = None
                fired = False
            elif since is None:
                since = time.monotonic()
            elapsed = int(time.monotonic() - since) if since is not None else 0
            try:
                charge = float(v.get("battery.charge", ""))
            except ValueError:
                charge = None
            if not fired and decision(c, status, charge, elapsed):
                # Do not act on an old sample after a configuration or mains change.
                with (control.root / "lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if control.read() != c:
                        continue
                    fresh = control.sample(c)
                    try:
                        current = float(fresh.get("battery.charge", ""))
                    except ValueError:
                        current = None
                    if not decision(c, fresh.get("ups.status", ""), current, elapsed):
                        since = None
                        continue
                    shutdown(control)
                fired = True
            write(
                control.root / "state", json.dumps(dict(elapsed=elapsed, fired=fired))
            )
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            since = None
            print(type(exc).__name__, file=sys.stderr, flush=True)
            (control.root / "state").unlink(missing_ok=True)
        time.sleep(2)


if __name__ == "__main__":
    if sys.argv[1:] == ["guard"]:
        guard(Control())
    elif sys.argv[1:] == ["demo"]:
        guard(Control(".demo"))
    elif sys.argv[1:] == ["rpc"]:
        action, data = json.loads(sys.stdin.buffer.read(32768))
        print(json.dumps(Control().request(action, data)))
