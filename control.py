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
    check(isinstance(c["name"], str))
    check(
        re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,30}", c["name"])
        and c["name"].lower() != "global"
    )
    check(
        c["driver"] in DRIVERS and c["mode"] in ("off", "time", "charge", "any", "both")
    )
    check(isinstance(c["listen"], str))
    ip = ipaddress.IPv4Address(c["listen"])
    check(
        str(ip) == c["listen"]
        and (not ip.is_loopback or c["listen"] == "127.0.0.1")
        and not c["listen"].startswith("0.")
        and not (ip.is_unspecified or ip.is_multicast or ip.is_reserved)
    )
    for k, a, b in [("seconds", 5, 86400), ("level", 1, 100)]:
        check(type(c[k]) is int and a <= c[k] <= b)
    check(isinstance(c["users"], dict) and len(c["users"]) <= 32)
    check(len({u.lower() for u in c["users"]}) == len(c["users"]))
    for u, p in c["users"].items():
        check(
            isinstance(p, str)
            and re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,30}", u)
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


def require_local(address):
    if address == "127.0.0.1":
        return
    interfaces = json.loads(run("ip", "-j", "-4", "address", "show", "up"))
    check(
        any(
            entry.get("local") == address
            for interface in interfaces
            for entry in interface.get("addr_info", [])
        )
    )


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
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(tmp).unlink(missing_ok=True)


def decision(c, status, charge, elapsed):
    if source(status) != "battery":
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
        self.state = (self.root if self.demo else Path("/run/pnc-guard")) / "state"
        self.pending = self.root / "pending.json"

    def read(self):
        return (
            validate(json.loads(self.config.read_text()))
            if self.config.exists()
            else DEFAULT
        )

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
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                if self.sample(c).get("ups.status") and (
                    c["listen"] == "127.0.0.1"
                    or "ups.status:"
                    in run("upsc", c["name"] + "@" + c["listen"], timeout=3)
                ):
                    return
            except subprocess.SubprocessError:
                pass
            time.sleep(1)
        raise ValueError("UPS offline")

    def recover(self, restart=True):
        if not self.pending.exists():
            return
        transaction = json.loads(self.pending.read_text())
        previous = transaction["files"]
        old = transaction["config"]
        if old is not None:
            validate(old)
        check(previous.keys() == render(DEFAULT).keys())
        for name, v in previous.items():
            path = self.nut / name
            if v is None:
                path.unlink(missing_ok=True)
            else:
                write(path, v, not self.demo)
        if old is None:
            self.config.unlink(missing_ok=True)
        else:
            write(self.config, json.dumps(old))
        self.pending.unlink()
        self.log("ROLLBACK")
        if restart:
            if self.config.exists():
                self.restart(self.read())
            elif not self.demo:
                run("systemctl", "stop", "nut-server", "nut-driver.target")

    def apply(self, c):
        files = render(c)
        if not self.demo:
            require_local(c["listen"])
        self.recover()
        previous = {
            name: (self.nut / name).read_text() if (self.nut / name).exists() else None
            for name in files
        }
        write(
            self.pending,
            json.dumps(
                dict(
                    files=previous, config=self.read() if self.config.exists() else None
                )
            ),
        )
        try:
            for name, v in files.items():
                write(self.nut / name, v, not self.demo)
            self.restart(c)
            write(self.config, json.dumps(c))
        except Exception:
            self.recover()
            raise
        self.pending.unlink()
        self.log("APPLY " + c["name"])

    def request(self, action, data):
        check(
            action in ("status", "scan", "save", "backup", "restore", "restart")
            or (action == "simulate" and self.demo)
        )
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
            self.recover()
            c = self.read()
            if action == "save":
                check(
                    isinstance(data, dict)
                    and isinstance(data.get("users"), dict)
                    and all(isinstance(p, str) for p in data["users"].values())
                )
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
        state = self.state
        heartbeat = None
        try:
            if 0 <= time.time() - state.stat().st_mtime < 15:
                heartbeat = json.loads(state.read_text())
        except (OSError, ValueError):
            pass
        return dict(
            config={**c, "users": list(c["users"])},
            configured=self.config.exists(),
            recovery_pending=self.pending.exists(),
            backup=self.backup.exists(),
            values=values,
            events=events,
            services=services,
            guard=heartbeat,
        )


def shutdown(control):
    if control.demo:
        control.log("SIM POWER OFF")
        return
    run("systemctl", "is-active", "pve-guests.service")
    control.log("POWER OFF")
    run("systemctl", "poweroff", "--no-block")


def source(status):
    flags = set(status.split())
    if flags & {"OFF", "CAL", "BYPASS", "WAIT", "STALE"} or (
        ("OB" in flags) == ("OL" in flags)
    ):
        return "unknown"
    return "battery" if "OB" in flags else "mains"


def level(values):
    try:
        return float(values.get("battery.charge", ""))
    except (TypeError, ValueError):
        return None


class Watchdog:
    """A monotonic timestamp is comparable only within a single kernel boot."""

    def __init__(self, control, boot=None):
        self.control = control
        self.boot = boot or Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        self.path = control.root / "outage"
        self.last = None
        self.fired = False
        self.name = self.since = None
        if self.path.exists():
            try:
                boot, name, since = json.loads(self.path.read_text())
                if boot == self.boot and 0 <= since <= time.monotonic():
                    self.name, self.since = name, since
            except (ValueError, TypeError):
                control.log("INVALID OUTAGE STATE")

    def observe(self, name, status, now):
        state = source(status)
        if self.last != (name, state):
            self.control.log("UPS " + (status if state != "unknown" else "UNKNOWN"))
            self.last = (name, state)
        if self.name != name or state == "mains":
            self.name = name
            self.since = None
            self.fired = False
            self.path.unlink(missing_ok=True)
        if state == "battery" and self.since is None:
            self.since = now
            write(self.path, json.dumps([self.boot, name, now]))
        return state

    def tick(self):
        ctl = self.control
        if ctl.pending.exists():
            # A dead writer releases its flock. Never race a running update.
            with (ctl.root / "lock").open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return
                if ctl.pending.exists():
                    if ctl.demo:
                        ctl.recover()
                    else:
                        # This unit can write /etc/nut, unlike the watchdog.
                        run("systemctl", "start", "--no-block", "pnc-repair.service")
                    return
        c = ctl.read()
        try:
            values = ctl.sample(c) if ctl.config.exists() else {}
        except (OSError, subprocess.SubprocessError, UnicodeError):
            values = {}
        now = time.monotonic()
        status = values.get("ups.status", "")
        state = self.observe(c["name"], status, now)
        elapsed = int(now - self.since) if self.since is not None else 0
        if not self.fired and decision(c, status, level(values), elapsed):
            with (ctl.root / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if ctl.read() != c or ctl.pending.exists():
                    return
                fresh = ctl.sample(c)
                status = fresh.get("ups.status", "")
                state = self.observe(c["name"], status, time.monotonic())
                if decision(c, status, level(fresh), elapsed):
                    shutdown(ctl)
                    self.fired = True
        write(
            ctl.state,
            json.dumps(
                dict(
                    source=state,
                    elapsed=elapsed if self.since is not None else 0,
                    fired=self.fired,
                )
            ),
        )


def guard(control):
    monitor = Watchdog(control)
    while True:
        try:
            monitor.tick()
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
            print(type(exc).__name__, file=sys.stderr, flush=True)
            control.state.unlink(missing_ok=True)
        time.sleep(2)


if __name__ == "__main__":
    if sys.argv[1:] == ["guard"]:
        guard(Control())
    elif sys.argv[1:] in (["recover"], ["repair"]):
        ctl = Control()
        with (ctl.root / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            ctl.recover(restart=sys.argv[1] == "repair")
    elif sys.argv[1:] == ["demo"]:
        guard(Control(".demo"))
    elif sys.argv[1:] == ["preflight"]:
        ctl = Control()
        check(not ctl.pending.exists())
        if ctl.config.exists():
            cfg = ctl.read()
            check(source(ctl.sample(cfg).get("ups.status", "")) == "mains")
    elif sys.argv[1:] == ["rpc"]:
        action, data = json.loads(sys.stdin.buffer.read(32768))
        print(json.dumps(Control().request(action, data)))
