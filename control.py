import socket, secrets
from concurrent.futures import ThreadPoolExecutor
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


def check(ok, reason="invalid"):
    if not ok:
        raise ValueError(reason)


SYSTEMS = (
    "QNAP QTS",
    "QNAP QuTS hero",
    "Synology DSM",
    "TrueNAS",
    "Windows",
    "macOS",
    "Linux",
    "Home Assistant",
    "Other",
)
FIXED = SYSTEMS[:3]


SERIAL = (
    "apcsmart",
    "blazer_ser",
    "bcmxcp",
    "mge-shut",
    "mge-utalk",
    "riello_ser",
    "tripplite",
    "tripplitesu",
    "powerpanel",
    "upscode2",
)
TTY = r"/dev/tty(?:S|USB|ACM)[0-9]{1,4}"
SNMP_SECRETS = ("community", "authPassword", "privPassword")
NETWORK = ("snmp-ups", "dummy-ups", "apcupsd-ups")
UNIT_KEYS = {"name", "driver", "usb", "network", "tty", "mode", "level", "seconds"}


def units(c):
    return [{k: c[k] for k in UNIT_KEYS if k in c}, *c.get("extra", [])]


def public_unit(u):
    return {
        **u,
        **(
            {
                "network": {
                    k: v for k, v in u["network"].items() if k not in SNMP_SECRETS
                }
            }
            if "network" in u
            else {}
        ),
    }


def target(u):
    n = u["network"]
    return f'{n["remote"]}@{n["address"]}:{n["port"]}'


def validate_source(u):
    if u["driver"] in SERIAL:
        check("usb" not in u and "network" not in u)
        check(
            isinstance(u.get("tty"), str)
            and re.fullmatch(
                TTY + r"|/dev/serial/by-id/[A-Za-z0-9_+-][A-Za-z0-9_+.-]{0,239}",
                u["tty"],
            ),
            "tty",
        )
        return
    check("tty" not in u)
    if u["driver"] not in NETWORK:
        check("network" not in u)
        return
    check("usb" not in u)
    n = u.get("network")
    check(isinstance(n, dict) and isinstance(n.get("address"), str))
    ip = ipaddress.IPv4Address(n["address"])
    check(
        not (
            ip.is_loopback
            or ip.is_multicast
            or ip.is_reserved
            or n["address"].startswith("0.")
        )
    )
    if u["driver"] == "snmp-ups":
        if "secName" in n:
            check(
                n.keys()
                == {
                    "address",
                    "secName",
                    "authProtocol",
                    "authPassword",
                    "privPassword",
                }
            )
            check(
                isinstance(n["secName"], str)
                and re.fullmatch("[A-Za-z0-9_.-]{1,32}", n["secName"]),
                "v3",
            )
            check(n["authProtocol"] in ("SHA", "SHA256", "SHA384", "SHA512"))
            for key in ("authPassword", "privPassword"):
                check(
                    isinstance(n[key], str)
                    and re.fullmatch(r"[A-Za-z0-9_.!@$%+=:,-]{8,128}", n[key]),
                    "v3",
                )
        else:
            check(n.keys() == {"address", "community"})
            check(
                isinstance(n["community"], str)
                and re.fullmatch("[A-Za-z0-9_.-]{1,128}", n["community"])
            )
        return
    check(
        n.keys()
        == (
            {"address", "port"}
            if u["driver"] == "apcupsd-ups"
            else {"address", "port", "remote"}
        )
    )
    check(type(n["port"]) is int and 1 <= n["port"] <= 65535)
    if u["driver"] == "dummy-ups":
        check(
            isinstance(n["remote"], str)
            and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,30}", n["remote"])
        )


def validate_fleet(c):
    extra = c.get("extra", [])
    check(isinstance(extra, list))
    names = set()
    endpoints = set()
    usb = []
    for u in extra:
        check(
            isinstance(u, dict)
            and u.keys() <= UNIT_KEYS
            and {"name", "driver", "mode", "level", "seconds"} <= u.keys()
        )
        validate({**DEFAULT, **u})
    for u in units(c):
        key = u["name"].lower()
        check(key not in names)
        names.add(key)
        if "tty" in u:
            check(u["tty"] not in endpoints, "tty")
            endpoints.add(u["tty"])
        elif "network" in u:
            endpoint = (
                target(u).lower()
                if u["driver"] == "dummy-ups"
                else (u["network"]["address"], u["network"].get("port", 161))
            )
            check(endpoint not in endpoints and u["network"]["address"] != c["listen"])
            endpoints.add(endpoint)
        else:
            usb.append(u)
    if len(usb) > 1:
        seen = {}
        for u in usb:
            meta = u.get("usb", {})
            pair = tuple(meta.get(k, "").lower() for k in ("vendorid", "productid"))
            serial = meta.get("serial", "").lower()
            if not all(pair) or u["driver"] in ("richcomm_usb", "bcmxcp_usb"):
                raise ValueError("identity")
            group = seen.setdefault(pair, set())
            if group and (not serial or "" in group or serial in group):
                raise ValueError("identity")
            group.add(serial)


def section(u):
    header = f'[{u["name"]}]\n driver = {u["driver"]}\n'
    if u["driver"] in SERIAL:
        return header + f' port = {u["tty"]}\n'
    if u["driver"] == "apcupsd-ups":
        n = u["network"]
        return header + f' port = {n["address"]}:{n["port"]}\n'
    if u["driver"] == "snmp-ups":
        n = u["network"]
        if "secName" in n:
            return (
                header
                + f' port = {n["address"]}\n snmp_version = v3\n pollfreq = 5\n mibs = auto\n secLevel = authPriv\n privProtocol = AES\n'
                + "".join(
                    f' {key} = "{n[key]}"\n'
                    for key in (
                        "secName",
                        "authProtocol",
                        "authPassword",
                        "privPassword",
                    )
                )
            )
        return (
            header
            + f' port = {n["address"]}\n snmp_version = v2c\n pollfreq = 5\n community = "{n["community"]}"\n mibs = auto\n'
        )
    if u["driver"] == "dummy-ups":
        return (
            header
            + f" port = {target(u)}\n mode = repeater\n repeater_disable_strict_start\n"
        )
    return header + " port = auto\n" + usb_options(u)


def keep_secret(unit, old):
    n = unit.get("network")
    previous = (old or {}).get("network", {})
    if (
        isinstance(n, dict)
        and n.get("address") == previous.get("address")
        and n.get("secName") == previous.get("secName")
    ):
        for key in SNMP_SECRETS:
            if n.get(key) == "" and key in previous:
                n[key] = previous[key]


def change_unit(c, data):
    check(isinstance(data, dict) and isinstance(data.get("old"), str))
    fleet = units(c)
    name = data["old"]
    idx = next((i for i, u in enumerate(fleet) if u["name"] == name), None)
    check(not name or idx is not None)
    devices = [{**d, "ups": d.get("ups", c["name"])} for d in c.get("devices", [])]
    if data.keys() == {"old", "unit"}:
        u = data["unit"]
        check(
            isinstance(u, dict)
            and u.keys() <= UNIT_KEYS
            and {"name", "driver", "seconds", "mode", "level"} <= u.keys()
        )
        if idx is None:
            fleet.append(u)
        else:
            keep_secret(u, fleet[idx])
            fleet[idx] = u
            for d in devices:
                if d["ups"] == name:
                    d["ups"] = u["name"]
    elif data == {"old": name, "host": True}:
        check(idx)
        fleet[0], fleet[idx] = fleet[idx], fleet[0]
    else:
        check(data.keys() == {"old"} and idx)
        if any(d["ups"] == name for d in devices):
            raise ValueError("assigned")
        fleet.pop(idx)
    base = {k: v for k, v in c.items() if k not in UNIT_KEYS | {"qnap_compat"}}
    return validate({**base, **fleet[0], "extra": fleet[1:], "devices": devices})


def routes(c):
    if not c.get("extra"):
        return single_routes(c)
    if c["listen"] == "127.0.0.1":
        return None
    groups = []
    for u in units(c):
        members = [
            d for d in c.get("devices", []) if d.get("ups", c["name"]) == u["name"]
        ]
        group = single_routes(
            {"listen": c["listen"], "users": c["users"], **u, "devices": members}
        )
        if group:
            groups.append(group)
    return dict(
        listen=c["listen"],
        groups=groups,
        names=[u["name"] for u in units(c)],
        dsm=[ip for g in groups for ip in g["dsm"]],
    )


def single_routes(c):
    devices = c.get("devices", [])
    if not devices or c["listen"] == "127.0.0.1":
        return None
    names = [c["name"]]
    dsm = []
    for d in devices:
        if d["os"] == FIXED[2]:
            dsm.append(d["ip"])
            names.append("ups")
        elif d["os"] in FIXED[:2]:
            names.append("qnapups")
    return dict(
        **({"upstream": target(c)} if c["driver"] == "dummy-ups" else {}),
        listen=c["listen"],
        names=list(dict.fromkeys(names)),
        ips=[d["ip"] for d in devices],
        dsm=dsm if not {"monuser", "upsmon"}.intersection(c["users"]) else [],
    )


def saved_config(c):
    # Accept legacy labels only when loading our own files.
    if isinstance(c, dict) and isinstance(c.get("devices"), list):
        for device in c["devices"]:
            if isinstance(device, dict) and device.get("os") in (
                "TrueNAS SCALE",
                "TrueNAS CORE",
            ):
                device["os"] = "TrueNAS"
    return validate(c)


def validate_devices(c):
    devices = c.get("devices", [])
    check(isinstance(devices, list) and len(devices) <= 64)
    addresses = {c["listen"]}
    for d in devices:
        check(
            isinstance(d, dict)
            and d.keys() - {"ups"} == {"name", "os", "ip", "user", "owned"}
        )
        check(all(isinstance(d[k], str) for k in ("name", "ip", "os", "user")))
        check(
            0 < len(d["name"]) <= 64 and d["name"].strip() and d["name"].isprintable()
        )
        check(d.get("ups", c["name"]) in [u["name"] for u in units(c)])
        check(d["os"] in SYSTEMS and type(d["owned"]) is bool)
        ip = ipaddress.IPv4Address(d["ip"])
        check(
            not (
                ip.is_loopback
                or ip.is_multicast
                or ip.is_reserved
                or d["ip"].startswith("0.")
            )
            and d["ip"] not in addresses
        )
        addresses.add(d["ip"])
        check(not d["user"] or d["user"] in c["users"])
        check(not d["owned"] or d["user"])
        if d["os"] in FIXED:
            check(not d["user"])
        if d["os"] == "TrueNAS":
            check(d["user"])
        if d["os"] == FIXED[2]:
            check(
                all(
                    u.lower() not in ("monuser", "upsmon") or u == u.lower()
                    for u in c["users"]
                )
            )


def edit_device(c, data):
    check(
        isinstance(data, dict)
        and set(data) - {"ups"}
        in ({"old"}, {"old", "name", "ip", "os", "user", "password"})
    )
    check(all(isinstance(v, str) for v in data.values()))
    devices = list(c.get("devices", []))
    users = c["users"].copy()
    old = next((d for d in devices if d["ip"] == data["old"]), None)
    check(bool(old) == bool(data["old"]))
    if old:
        devices.remove(old)
    if len(data) > 1:
        d = {k: data[k] for k in ("ip", "os", "name", "user")}
        if "ups" in data or c.get("extra") or (old and "ups" in old):
            d["ups"] = data.get("ups", (old or {}).get("ups", c["name"]))
        user = d["user"]
        secret = data["password"]
        check(user or not secret)
        d["owned"] = bool(
            user
            and (user not in users or (old and old["user"] == user and old["owned"]))
        )
        if user:
            if secret:
                check(
                    user not in users or (old and old["user"] == user and old["owned"])
                )
                users[user] = secret
            check(user in users and not any(v["user"] == user for v in devices))
        devices.append(d)
    else:
        check(old)
    if old and old["owned"] and not any(v["user"] == old["user"] for v in devices):
        users.pop(old["user"])
    return validate({**c, "devices": devices, "users": users})


def signals(path, devices, now):
    # Only accept bounded numeric timestamps and fixed labels from the LAN process.
    try:
        with os.fdopen(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as f:
            seen = json.loads(f.read(8192))
        result = {}
        check(isinstance(seen, dict))
        for d in devices:
            ip = d["ip"]
            if ip in seen:
                stamp, method = seen[ip]
                age = now - stamp
                if 0 <= age < 10**10 and method in ("LOGIN", "NUT"):
                    result[ip] = dict(age=int(age), method=method, connected=age < 30)
        return result
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return {}


def validate(c):
    # Optional fields preserve the Preview 1 and Preview 2 file formats.
    check(
        isinstance(c, dict)
        and c.keys() - {"qnap_compat", "usb", "devices", "extra", "network", "tty"}
        == DEFAULT.keys()
    )
    compat = c.get("qnap_compat", False)
    check(type(compat) is bool)
    check(isinstance(c["name"], str))
    check(
        re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,30}", c["name"])
        and c["name"].lower() != "global"
    )
    check(
        c["driver"] in DRIVERS + NETWORK + SERIAL
        and c["mode"] in ("off", "time", "charge", "any", "both")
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
    validate_source(c)
    if "extra" in c:
        validate_fleet(c)
    validate_devices(c)
    if "usb" in c:
        usb = c["usb"]
        check(isinstance(usb, dict) and usb.get("driver") == c["driver"])
        for key, value in usb.items():
            check(isinstance(value, str))
            if key == "serial":
                check(
                    c["driver"] not in ("bcmxcp_usb", "richcomm_usb")
                    and re.fullmatch("[a-zA-Z0-9_-]{1,128}", value)
                )
            elif key in ("vendorid", "productid"):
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
        "serial": "serial",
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
    users = c["users"].copy()
    if (routes(c) or {}).get("dsm"):
        users["upsmon"] = "secret"
    if c["listen"] != "127.0.0.1" and not routes(c):
        listen += f"LISTEN {c['listen']} 3493\n"
    return {
        "nut.conf": "MODE=netserver\n",
        "ups.conf": "".join(section(u) for u in units(c)),
        "upsd.conf": listen,
        "upsd.users": "".join(
            f"[{u}]\n password = {p}\n upsmon secondary\n" for u, p in users.items()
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
        or {"manufacturer", "model", "serial"} <= device.keys()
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
        try:
            serial = (matches[0] / "serial").read_text().strip()
            if device["driver"] not in ("bcmxcp_usb", "richcomm_usb") and re.fullmatch(
                "[a-zA-Z0-9_-]{1,128}", serial
            ):
                device.setdefault("serial", serial)
        except (OSError, UnicodeError):
            pass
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
            if fields["driver"] not in ("bcmxcp_usb", "richcomm_usb") and re.fullmatch(
                "[a-zA-Z0-9_-]{1,128}", fields.get("serial", "")
            ):
                device["serial"] = fields["serial"]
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
    return {
        "identity": "identity",
        "usb_permission": "usb_permission",
        "tty": "tty",
        "v3": "v3",
        "assigned": "assigned",
        "UPS offline": "offline",
        "mains": "mains",
        "address": "address",
    }.get(str(exc), "invalid")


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
    r"(?:auth|priv)password|community|(?<![a-z])pass(?:word|wd)?\b|secret|token|authorization|api[_-]?key|private[_-]?key|bearer\s|://[^/\s]+@",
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


def change_password(data, path, live):
    from werkzeug.security import check_password_hash, generate_password_hash

    if not isinstance(data, dict) or set(data) != {"current", "new", "repeat"}:
        return {"error": "invalid"}
    if not all(isinstance(v, str) and 1 <= len(v) <= 256 and
               not any(ch in v for ch in "\r\n") for v in data.values()):
        return {"error": "password_length"}
    if data["new"] != data["repeat"]:
        return {"error": "password_match"}
    if not check_password_hash(path.read_text().strip(), data["current"]):
        return {"error": "password_current"}
    hashed = generate_password_hash(data["new"], method="pbkdf2:sha256:1000000")
    write(path, hashed, admin=live)
    return {"changed": True}


def write(path, data, hostfile=False, *, admin=False):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if hostfile or admin:
            import grp

            os.chown(tmp, 0, grp.getgrnam("pnc" if admin else "nut").gr_gid)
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
        self.routes = self.root / "routes"
        self.pending = self.root / "pending.json"

    def read(self):
        return (
            saved_config(json.loads(self.config.read_text()))
            if self.config.exists()
            else DEFAULT
        )

    def log(self, event):
        with (self.root / "events").open("a") as f:
            print(time.strftime("%F %T"), event, file=f)

    def safe_change(self, c):
        for u in units(c):
            if u["mode"] != "off" and not maintenance_safe(u, self.sample(u)):
                raise ValueError("mains")

    def sample(self, c):
        if self.demo:
            sim = self.root / ("sim-" + c["name"] + ".json")
            if sim.exists():
                return json.loads(sim.read_text())
            return (
                json.loads(self.sim.read_text())
                if self.sim.exists() and ("listen" in c or not self.read().get("extra"))
                else {
                    "ups.status": "OL",
                    "battery.charge": "100",
                    "input.voltage": "230",
                    "ups.load": "22",
                }
            )
        if c["driver"] == "dummy-ups":
            raw = run("upsc", target(c), timeout=4)
            return dict(
                line.split(": ", 1) for line in raw.splitlines() if ": " in line
            )
        raw = run("upsc", c["name"] + "@127.0.0.1", timeout=5)
        return dict(line.split(": ", 1) for line in raw.splitlines() if ": " in line)

    def set_routes(self, c):
        cfg = routes(c) if c else None
        if cfg:
            write(self.routes, json.dumps(cfg))
        else:
            self.routes.unlink(missing_ok=True)

    def link_ready(self, c):
        if routes(c):
            run("systemctl", "is-active", "--quiet", "pnc-link")
            with socket.create_connection((c["listen"], 3493), timeout=2):
                pass
        return True

    def restart(self, c):
        if self.demo:
            return
        if routes(c) or self.routes.exists():
            run("systemctl", "stop", "pnc-link")
        self.set_routes(c)
        run("systemctl", "restart", "nut-driver-enumerator.service", timeout=60)
        run("systemctl", "restart", "nut-driver.target", timeout=60)
        run("systemctl", "restart", "nut-server", timeout=60)
        if routes(c):
            run("systemctl", "start", "pnc-link")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                if all(
                    self.sample(u).get("ups.status")
                    and (
                        u["driver"] != "dummy-ups"
                        or "ups.status:"
                        in run("upsc", u["name"] + "@127.0.0.1", timeout=3)
                    )
                    for u in units(c)
                ) and (
                    c.get("extra")
                    and self.link_ready(c)
                    or not c.get("extra")
                    and (
                        c["listen"] == "127.0.0.1"
                        or all(
                            "ups.status:"
                            in run("upsc", name + "@" + c["listen"], timeout=3)
                            for name in (routes(c) or {"names": [c["name"]]})["names"]
                        )
                    )
                ):
                    return
            except (OSError, subprocess.SubprocessError):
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
            saved_config(old)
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
        if not restart or old is None or self.demo:
            self.set_routes(old)
        self.pending.unlink()
        self.log("ROLLBACK")
        if restart:
            if self.config.exists():
                self.restart(self.read())
            elif not self.demo:
                run("systemctl", "stop", "pnc-link", "nut-server", "nut-driver.target")

    def apply(self, c):
        files = render(c, secrets.token_hex(24))
        if not self.demo:
            require_local(c["listen"])
            ports = set()
            for u in units(c):
                if "tty" in u:
                    port = Path(u["tty"]).resolve()
                    check(
                        re.fullmatch(TTY, str(port))
                        and port.is_char_device()
                        and port not in ports,
                        "tty",
                    )
                    ports.add(port)
            if any(u["driver"] == "dummy-ups" for u in units(c)):
                local = {
                    v.get("local")
                    for i in json.loads(run("ip", "-j", "-4", "address", "show"))
                    for v in i.get("addr_info", [])
                }
                check(
                    all(
                        u.get("network", {}).get("address") not in local
                        for u in units(c)
                    )
                )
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
            if not self.demo and any(u["driver"] in DRIVERS for u in units(c)):
                try:
                    if subprocess.run(["/usr/bin/python3", "-I", "/opt/pnc/nut_usb.py", "check"],
                                      capture_output=True, timeout=15).returncode == 3:
                        error = ValueError("usb_permission")
                        error.rollback = "done"
                        raise error from exc
                except (OSError, subprocess.SubprocessError):
                    pass
            exc.rollback = "done"
            raise
        self.pending.unlink()
        self.log("APPLY " + c["name"])

    def request(self, action, data):
        check(
            action
            in (
                "unit",
                "status",
                "device",
                "scan",
                "save",
                "backup",
                "restore",
                "restart",
            )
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
                and action in ("unit", "device", "save", "restore", "restart")
                and self.config.exists()
            ):
                self.safe_change(c)
            if action == "unit":
                check(self.config.exists())
                self.apply(change_unit(c, data))
            elif action == "device":
                check(self.config.exists())
                self.apply(edit_device(c, data))
            elif action == "save":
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
                check("extra" not in data)
                if "extra" in c:
                    data["extra"] = c["extra"]
                if (
                    "network" not in data
                    and "network" in c
                    and data.get("driver") == c["driver"]
                ):
                    data["network"] = c["network"]
                keep_secret(data, c)
                if "devices" in c:
                    data["devices"] = [
                        {**d, "ups": data["name"]} if d.get("ups") == c["name"] else d
                        for d in c["devices"]
                    ]
                else:
                    check("devices" not in data)
                if "usb" in c and c["driver"] == data.get("driver"):
                    data.setdefault("usb", c["usb"])
                self.apply(validate(data))
            elif action == "backup" and self.config.exists():
                if not self.demo:
                    run(
                        "/usr/bin/flock",
                        "-n",
                        "/run/pnc-manage.lock",
                        "/usr/bin/python3",
                        "-I",
                        "/opt/pnc/lan.py",
                        "backup",
                    )
                write(self.backup, json.dumps(c))
            elif action == "restore":
                self.apply(saved_config(json.loads(self.backup.read_text())))
            elif action == "restart" and self.config.exists():
                self.restart(c)
            elif action == "simulate" and self.demo:
                check(
                    data["status"] in ("OB", "OL") and 0 <= int(data["charge"]) <= 100
                )
                key = data.get("ups")
                check(key is None or key in [u["name"] for u in units(c)])
                write(
                    self.root / ("sim-" + key + ".json") if key else self.sim,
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

    def group_status(self, u):
        state = self.state.with_name("state-" + u["name"])
        heartbeat = None
        try:
            if 0 <= time.time() - state.stat().st_mtime < 15:
                heartbeat = json.loads(state.read_text())
        except (OSError, ValueError):
            pass
        try:
            raw = self.sample(u)
        except (OSError, subprocess.SubprocessError, UnicodeError):
            raw = {}
        keys = (
            "ups.status",
            "battery.charge",
            "ups.load",
            "input.voltage",
            "battery.runtime",
            "device.mfr",
            "device.model",
            "ups.mfr",
            "ups.model",
        )
        return dict(
            name=u["name"],
            guard=heartbeat,
            values={k: raw[k] for k in keys if k in raw},
        )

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
            for unit in UNITS + (["pnc-link"] if routes(c) else []):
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
        local = None
        last = state.with_name("last-local")
        try:
            if values.get("ups.status"):
                last.touch()
            age = time.time() - last.stat().st_mtime
            if age >= 0:
                local = dict(age=int(age), method="NUT", connected=age < 30)
        except OSError:
            if values.get("ups.status"):
                local = dict(age=0, method="NUT", connected=True)
        # Short passwords frequently coincide with a voltage, timestamp or status.
        masks = [p for p in c["users"].values() if len(p) >= 6]
        snmp_secrets = [
            v
            for u in units(c)
            for k, v in u.get("network", {}).items()
            if k in SNMP_SECRETS
        ]
        masks.extend(p for p in snmp_secrets if len(p) >= 6)
        public = {**c, "users": list(c["users"])}
        if "devices" in public:
            public["devices"] = [{"ups": c["name"], **d} for d in c["devices"]]
        if "network" in public:
            public["network"] = public_unit(c)["network"]
        groups = []
        if "extra" in c:
            public["extra"] = [public_unit(u) for u in c["extra"]]
            with ThreadPoolExecutor(max_workers=12) as pool:
                groups = list(pool.map(self.group_status, c["extra"]))
        return dict(
            config=public,
            groups=groups,
            local=local,
            signals=signals(
                self.root / "seen" if self.demo else Path("/run/pnc-link/seen"),
                c.get("devices", []),
                time.monotonic(),
            ),
            aliases=(routes(c) or {"names": [c["name"]]})["names"],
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
            journal=[
                redact(line, [*snmp_secrets, *c["users"].values()]) for line in journal
            ],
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


def fsd_secret(control):
    users = (control.nut / "upsd.users").read_text()
    match = re.search(r"(?m)^\[pnc_notify\]\n password = ([a-f0-9]{48})$", users)
    check(match)
    return match[1]


def group_fsd(control, name):
    if not control.demo:
        notify_clients(name, fsd_secret(control), grace=0)
    control.log("GROUP " + name + " FSD")


def check_killpower(control):
    if os.path.lexists("/etc/killpower"):
        control.log("BLOCKED: /etc/killpower")
        raise ValueError("Unsafe NUT powerdown flag")


def shutdown(control, name=None, urgent=False):
    if control.demo:
        control.log("SIM POWER OFF")
        return
    check_killpower(control)
    run("systemctl", "is-active", "pve-guests.service")
    if name:
        try:
            result = notify_clients(
                name, fsd_secret(control), grace=0 if urgent else 15
            )
            control.log("FSD " + result)
        except (OSError, ValueError):
            control.log("FSD NOT CONFIRMED")
    # Waiting for clients can take 15 seconds. Recheck before committing.
    check_killpower(control)
    control.log("POWER OFF")
    run("systemctl", "poweroff", "--no-block")


def source(status):
    flags = set(status.split())
    if flags & {"OFF", "CAL", "BYPASS", "WAIT", "STALE", "NOCOMM"} or (
        ("OB" in flags) == ("OL" in flags)
    ):
        return "unknown"
    return "battery" if "OB" in flags else "mains"


def maintenance_safe(unit, values):
    status = values.get("ups.status", "")
    # Local FSD can latch until upsd restarts. Remote FSD is an active
    # shutdown request even when the remote unit reports mains power.
    return source(status) == "mains" and not (
        unit["driver"] == "dummy-ups" and "FSD" in status.split()
    )


def level(values):
    try:
        return float(values.get("battery.charge", ""))
    except (TypeError, ValueError):
        return None


class Watchdog:
    """A monotonic timestamp is comparable only within a single kernel boot."""

    def __init__(self, control, boot=None, group=None):
        self.control = control
        self.boot = boot or Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        self.group = group
        self.children = {}
        self.jobs = {}
        self.path = control.root / ("outage-" + group if group else "outage")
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
        # Record flag changes even when the protection state has not changed.
        flags = " ".join(status.split())[:256] or "UNKNOWN"
        if self.last != (name, flags):
            self.control.log(
                (("GROUP " + self.group + " ") if self.group else "") + "UPS " + flags
            )
            self.last = (name, flags)
        if self.name != name or (state == "mains" and "FSD" not in status.split()):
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
        if (
            c["mode"] != "off"
            and c["driver"] == "dummy-ups"
            and "FSD" in status.split()
        ):
            return "UPSTREAM FSD"
        if c["mode"] == "off" or self.since is None:
            return None
        if self.lost is not None and now - self.lost >= 60:
            return "COMM LOST"
        if source(status) == "battery" and emergency(v):
            return "CRITICAL"
        if decision(c, status, level(v), now - self.since):
            return "POLICY"
        return None

    def tick(self, pool=None):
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
        active = {u["name"] for u in c.get("extra", [])}
        for key in set(self.children) - active:
            if key not in self.jobs or self.jobs[key].done():
                self.children.pop(key).path.unlink(missing_ok=True)
                self.jobs.pop(key, None)
                ctl.state.with_name("state-" + key).unlink(missing_ok=True)
        for u in c.get("extra", []):
            key = u["name"]
            if key not in self.children:
                self.children[key] = Watchdog(ctl, self.boot, key)
            child = self.children[key]
            if pool is None:
                child.evaluate(u, c)
            elif key not in self.jobs or self.jobs[key].done():
                self.jobs[key] = pool.submit(child.background, u, c)
        self.evaluate(c, c)

    def background(self, u, config):
        try:
            self.evaluate(u, config)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(self.group, type(exc).__name__, file=sys.stderr, flush=True)

    def evaluate(self, c, config):
        ctl = self.control
        values = self.measure(c)
        reason = self.reason(c, values, time.monotonic())
        if not self.fired and reason:
            with (ctl.root / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                if ctl.read() != config or ctl.pending.exists():
                    return
                values = self.measure(c)
                reason = self.reason(c, values, time.monotonic())
                if reason:
                    if self.group:
                        ctl.log("GROUP " + self.group + " SHUTDOWN " + reason)
                        group_fsd(ctl, self.group)
                    else:
                        ctl.log("SHUTDOWN " + reason)
                        shutdown(ctl, c["name"], reason != "POLICY")
                    self.fired = True
        now = time.monotonic()
        state = source(values.get("ups.status", ""))
        elapsed = int(now - self.since) if self.since is not None else 0
        write(
            ctl.state.with_name("state-" + self.group) if self.group else ctl.state,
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
    pool = ThreadPoolExecutor(max_workers=12)
    while True:
        try:
            monitor.tick(pool)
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
    elif sys.argv[1:] == ["direct"]:
        ctl = Control()
        cfg = ctl.read()
        direct = render({**cfg, "devices": []})
        write(ctl.nut / "upsd.conf", direct["upsd.conf"], True)
        if routes(cfg) and routes(cfg)["dsm"]:
            write(ctl.nut / "upsd.users", direct["upsd.users"], True)
        ctl.routes.unlink(missing_ok=True)
    elif sys.argv[1:] == ["preflight"]:
        ctl = Control()
        check(not ctl.pending.exists())
        if ctl.config.exists():
            cfg = ctl.read()
            for u in units(cfg):
                check(maintenance_safe(u, ctl.sample(u)))
    elif sys.argv[1:] == ["rpc"]:
        action, data = json.loads(sys.stdin.buffer.read(32768))
        if action == "password":
            with open("/run/pnc-manage.lock", "a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    result = change_password(data, Path("/etc/pnc/admin"), True)
                except BlockingIOError:
                    result = {"error": "busy"}
            print(json.dumps(result))
        else:
            print(json.dumps(rpc(Control(), action, data)))
