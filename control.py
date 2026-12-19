import socket, secrets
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
UNITS = ["nut-server", "pnc-guard", "pve-guests"]


def check(ok):
    if not ok:
        raise ValueError("invalid")


def validate(c):
    # Older configurations and backups have no compatibility flag.
    check(isinstance(c, dict) and c.keys() - {"qnap_compat", "usb"} == DEFAULT.keys())
    compat = c.get("qnap_compat", False)
    check(type(compat) is bool)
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
    if compat:
        check(c["name"] == "qnapups" and "admin" in c["users"])
    for u, p in c["users"].items():
        check(
            isinstance(p, str)
            and re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,30}", u)
            and u.lower() not in ("global", "pnc_notify")
            and 1 <= len(p) <= 501
            and re.fullmatch("[a-zA-Z0-9_.-]+", p)
        )
    if "usb" in c:
        usb = c["usb"]
        check(isinstance(usb, dict) and usb.get("driver") == c["driver"])
        for key, value in usb.items():
            check(isinstance(value, str))
            if key in ("vendorid", "productid"):
                check(re.fullmatch("[a-fA-F0-9]{4}", value))
            else:
                check(
                    key in ("driver", "manufacturer", "model", "desc")
                    and value
                    and value == usb_text(value)
                )
    return c


def usb_text(value):
    return " ".join(re.sub(r'[^ -~]|["#\\]', " ", value).split())[:180].strip()


def usb_options(c):
    usb = c.get("usb", {})
    # These two drivers do not accept USB regex selectors.
    prefix = "default.ups." if c["driver"] in ("bcmxcp_usb", "richcomm_usb") else ""
    names = {
        "manufacturer": "default.device.mfr",
        "model": "default.device.model",
        "desc": "desc",
        "vendorid": prefix + "vendorid",
        "productid": prefix + "productid",
    }
    return "".join(
        f' {option} = "{usb[key]}"\n' for key, option in names.items() if key in usb
    )


def render(c, secret=None):
    validate(c)
    listen = "LISTEN 127.0.0.1 3493\n"
    if c["listen"] != "127.0.0.1":
        listen += f"LISTEN {c['listen']} 3493\n"
    return {
        "nut.conf": "MODE=netserver\n",
        "ups.conf": f"[{c['name']}]\n driver = {c['driver']}\n port = auto\n"
        + usb_options(c),
        "upsd.conf": listen,
        "upsd.users": "".join(
            f"[{u}]\n password = {p}\n upsmon secondary\n"
            for u, p in c["users"].items()
        )
        + (f"[pnc_notify]\n password = {secret}\n actions = FSD\n" if secret else ""),
    }


def run(*args, timeout=15):
    return subprocess.run(
        args, capture_output=True, text=True, check=True, timeout=timeout
    ).stdout


def usb_labels(device, root):
    # A running driver may already own the interface. Only use a unique ID pair.
    if (
        not {"vendorid", "productid"} <= device.keys()
        or {"manufacturer", "model"} <= device.keys()
    ):
        return

    def attribute(path, key):
        try:
            return usb_text((path / key).read_text(errors="replace"))
        except OSError:
            return ""

    matches = [
        path
        for path in root.glob("*")
        if attribute(path, "idVendor").lower() == device["vendorid"]
        and attribute(path, "idProduct").lower() == device["productid"]
    ]
    if len(matches) == 1:
        for key, source in (("manufacturer", "manufacturer"), ("model", "product")):
            label = attribute(matches[0], source)
            if label:
                device.setdefault(key, label)


def scan_devices(raw, sysfs=None):
    devices = []
    for block in re.split(r"(?m)^[ \t]*\[[^\n]+\]", raw):
        fields = {}
        for key, quoted, plain in re.findall(
            r'(?m)^[ \t]*(\w+)[ \t]*=[ \t]*(?:"([^"\n]*)"|([^#\n]*))', block
        ):
            fields.setdefault(key, (quoted or plain).strip())
        if fields.get("driver"):
            device = {"driver": fields["driver"]}
            for key, alias in (
                ("manufacturer", "vendor"),
                ("model", "product"),
                ("desc", "desc"),
            ):
                label = usb_text(fields.get(key) or fields.get(alias, ""))
                if label:
                    device[key] = label
            for key in ("vendorid", "productid"):
                code = fields.get(key, "").lower().removeprefix("0x")
                if re.fullmatch("[0-9a-f]{4}", code):
                    device[key] = code
            if sysfs is not None:
                usb_labels(device, sysfs)
            make, model = device.get("manufacturer", ""), device.get("model", "")
            desc = (
                model
                if model.lower().startswith(make.lower())
                else usb_text(make + " " + model)
            )
            if desc:
                device.setdefault("desc", desc)
            devices.append(device)
    return devices


def detect(raw):
    return [item["driver"] for item in scan_devices(raw) if item["driver"] in DRIVERS]


def error_code(exc):
    if isinstance(exc, BlockingIOError):
        return "busy"
    if isinstance(exc, PermissionError):
        return "permission"
    if isinstance(exc, subprocess.TimeoutExpired):
        return "timeout"
    if isinstance(exc, subprocess.CalledProcessError):
        cmd = exc.cmd
        if cmd[0] == "upsc":
            detail = str(exc.stderr).lower()
            for text, code in (
                ("data stale", "stale"),
                ("driver not connected", "disconnected"),
                ("unknown ups", "unknown_ups"),
                ("connection refused", "refused"),
            ):
                if text in detail:
                    return code
        if cmd[0] == "systemctl" and cmd[-1] in (
            "nut-server",
            "nut-driver.target",
            "nut-driver-enumerator.service",
        ):
            return "server" if cmd[-1] == "nut-server" else "driver"
        return {
            "nut-scanner": "scanner",
            "upsc": "offline",
            "journalctl": "journal",
            "systemctl": "service",
        }.get(cmd[0], "command")
    if isinstance(exc, FileNotFoundError):
        return "missing"
    if isinstance(exc, OSError):
        return "io"
    if isinstance(exc, ipaddress.AddressValueError):
        return "address"
    return {"UPS offline": "offline", "mains": "mains", "address": "address"}.get(
        str(exc), "invalid"
    )


def rpc(control, action, data):
    try:
        return control.request(action, data)
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        return {"error": error_code(exc), "rollback": getattr(exc, "rollback", None)}


SENSITIVE = re.compile(
    r"(?<![a-z])pass(?:word|wd)?\b|secret|token|authorization|api[_-]?key|private[_-]?key|bearer\s|://[^/\s]+@",
    re.I,
)


def redact(line, passwords):
    if SENSITIVE.search(line) or any(p in line for p in passwords):
        return "[…]"
    return re.sub(r"\b[0-9a-fA-F]{48}\b", "[…]", line)


def require_local(address):
    if address == "127.0.0.1":
        return
    interfaces = json.loads(run("ip", "-j", "-4", "address", "show", "up"))
    if not any(
        entry.get("local") == address
        for interface in interfaces
        for entry in interface.get("addr_info", [])
    ):
        raise ValueError("address")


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
        files = render(c, secrets.token_hex(24))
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
        except Exception as exc:
            try:
                self.recover()
            except Exception as recovery:
                recovery.rollback = "failed"
                raise
            exc.rollback = "done"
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
            devices = scan_devices(
                'driver = "usbhid-ups"' if self.demo else run("nut-scanner", "-U"),
                sysfs=None if self.demo else Path("/sys/bus/usb/devices"),
            )
            return {
                "devices": devices,
                "drivers": [d["driver"] for d in devices if d["driver"] in DRIVERS],
            }
        with (self.root / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.recover()
            c = self.read()
            if (
                not self.demo
                and action in ("save", "restore", "restart")
                and self.config.exists()
                and c["mode"] != "off"
            ):
                if source(self.sample(c).get("ups.status", "")) != "mains":
                    raise ValueError("mains")
            if action == "save":
                check(
                    isinstance(data, dict)
                    and isinstance(data.get("users"), dict)
                    and all(isinstance(p, str) for p in data["users"].values())
                )
                if data.get("qnap_compat") and not c.get("qnap_compat"):
                    check(data["users"].get("admin"))
                data["users"] = {
                    u: p or c["users"].get(u) for u, p in data["users"].items()
                }
                if "usb" in c and c["driver"] == data.get("driver"):
                    data.setdefault("usb", c["usb"])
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
        except (OSError, subprocess.SubprocessError) as exc:
            values = {}
            read_error = error_code(exc)
        else:
            read_error = None
        logs = self.root / "events"
        events = []
        if logs.exists():
            with logs.open("rb") as stream:
                stream.seek(max(0, logs.stat().st_size - 8192))
                events = stream.read().decode(errors="replace").splitlines()[-40:]
        services = {}
        journal = []
        journal_error = None
        if not self.demo:
            for unit in UNITS:
                services[unit] = run(
                    "systemctl", "show", "-p", "ActiveState", "--value", unit
                ).strip()
            try:
                journal = run(
                    "journalctl",
                    "-u",
                    "nut-server",
                    "-u",
                    "pnc-guard",
                    "-n",
                    "15",
                    "--no-pager",
                ).splitlines()
            except (OSError, subprocess.SubprocessError) as exc:
                journal_error = error_code(exc)
        state = self.state
        heartbeat = None
        try:
            if 0 <= time.time() - state.stat().st_mtime < 15:
                heartbeat = json.loads(state.read_text())
        except (OSError, ValueError):
            pass
        # Short passwords frequently coincide with a voltage, timestamp or status.
        masks = [p for p in c["users"].values() if len(p) >= 6]
        return dict(
            config={**c, "users": list(c["users"])},
            configured=self.config.exists(),
            recovery_pending=self.pending.exists(),
            backup=self.backup.exists(),
            values={
                k: v
                for k, v in values.items()
                if not SENSITIVE.search(k) and redact(str(v), masks) != "[…]"
            },
            read_error=read_error,
            events=[redact(line, masks) for line in events],
            journal_error=journal_error,
            journal=[redact(line, c["users"].values()) for line in journal],
            services=services,
            guard=heartbeat,
        )


def notify_clients(name, secret, port=3493, grace=15):
    """Set upsd's software FSD flag. Never send a UPS command or write a killpower flag."""
    with socket.create_connection(
        ("127.0.0.1", port), timeout=2
    ) as sock, sock.makefile("rb") as stream:

        def send(command):
            sock.sendall((command + "\n").encode("ascii"))
            return stream.readline(512).decode("ascii").strip()

        for command in ("USERNAME pnc_notify", "PASSWORD " + secret, "FSD " + name):
            if not send(command).startswith("OK"):
                raise ValueError("FSD rejected")
        deadline = time.monotonic() + grace
        while grace:
            reply = send("GET NUMLOGINS " + name).split()
            check(len(reply) == 3 and reply[:2] == ["NUMLOGINS", name])
            if int(reply[2]) == 0:
                return "CLIENTS LOGGED OUT"
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "CLIENT WAIT EXPIRED"
            time.sleep(min(1, remaining))
        return "EMERGENCY NO WAIT"


def emergency(values):
    charge = level(values)
    try:
        runtime = float(values.get("battery.runtime", ""))
    except (TypeError, ValueError):
        runtime = None
    return (
        "LB" in values.get("ups.status", "").split()
        or (charge is not None and 0 <= charge <= 10)
        or (runtime is not None and 0 <= runtime <= 60)
    )


def shutdown(control, name=None, urgent=False):
    if control.demo:
        control.log("SIM POWER OFF")
        return
    if os.path.lexists("/etc/killpower"):
        control.log("BLOCKED: /etc/killpower")
        raise ValueError("Unsafe NUT powerdown flag")
    run("systemctl", "is-active", "pve-guests.service")
    if name:
        try:
            users = (control.nut / "upsd.users").read_text()
            match = re.search(
                r"(?m)^\[pnc_notify\]\n password = ([a-f0-9]{48})$", users
            )
            check(match)
            result = notify_clients(name, match[1], grace=0 if urgent else 15)
            control.log("FSD " + result)
        except (OSError, ValueError):
            control.log("FSD NOT CONFIRMED")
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
        self.name = self.since = self.lost = None
        if self.path.exists():
            try:
                boot, name, since, *rest = json.loads(self.path.read_text())
                if boot == self.boot and 0 <= since <= time.monotonic():
                    self.name, self.since = name, since
                    if (
                        rest
                        and isinstance(rest[0], (float, int))
                        and since <= rest[0] <= time.monotonic()
                    ):
                        self.lost = rest[0]
            except (ValueError, TypeError):
                control.log("INVALID OUTAGE STATE")

    def observe(self, name, status, now):
        state = source(status)
        if self.last != (name, state):
            self.control.log("UPS " + (status if state != "unknown" else "UNKNOWN"))
            self.last = (name, state)
        if self.name != name or state == "mains":
            self.name = name
            self.since = self.lost = None
            self.fired = False
            self.path.unlink(missing_ok=True)
        if state == "battery" and self.since is None:
            self.since = now
            write(self.path, json.dumps([self.boot, name, now]))
        if self.since is not None:
            lost = (
                (self.lost if self.lost is not None else now)
                if not status.strip()
                else None
            )
            if lost != self.lost:
                self.lost = lost
                write(self.path, json.dumps([self.boot, name, self.since, lost]))
        return state

    def measure(self, c):
        try:
            return self.control.sample(c) if self.control.config.exists() else {}
        except (OSError, subprocess.SubprocessError, UnicodeError):
            return {}

    def reason(self, c, v, now):
        status = v.get("ups.status", "")
        self.observe(c["name"], status, now)
        if c["mode"] == "off" or self.since is None:
            return None
        if self.lost is not None and now - self.lost >= 60:
            return "COMM LOST"
        if source(status) == "battery" and emergency(v):
            return "CRITICAL"
        if decision(c, status, level(v), now - self.since):
            return "POLICY"
        return None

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
        values = self.measure(c)
        reason = self.reason(c, values, time.monotonic())
        if not self.fired and reason:
            with (ctl.root / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if ctl.read() != c or ctl.pending.exists():
                    return
                values = self.measure(c)
                reason = self.reason(c, values, time.monotonic())
                if reason:
                    ctl.log("SHUTDOWN " + reason)
                    shutdown(ctl, c["name"], reason != "POLICY")
                    self.fired = True
        now = time.monotonic()
        state = source(values.get("ups.status", ""))
        elapsed = int(now - self.since) if self.since is not None else 0
        write(
            ctl.state,
            json.dumps(
                dict(
                    source=state,
                    lost=int(now - self.lost) if self.lost is not None else None,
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
        print(json.dumps(rpc(Control(), action, data)))
