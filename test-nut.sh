#!/bin/bash
# Run as a normal user with Debian NUT binaries, port 13493.
set -euo pipefail
[[ $EUID != 0 ]]
d=$(mktemp -d)
export NUT_CONFPATH=$d NUT_STATEPATH=$d NUT_ALTPIDPATH=$d NUT_PIDPATH=$d
cleanup(){
  local pid
  for pid in ${server:-} ${driver:-}; do kill "$pid" || true; done
  wait
  rm -rf "$d"
}
trap cleanup EXIT
python3 - <<'PY'
from control import *
d=Path(os.environ['NUT_CONFPATH'])
for name,s in render({**DEFAULT,"name":"qnapups","users":{"test":os.urandom(12).hex()}}).items():
    (d/name).write_text(s.replace(" 3493"," 13493").replace("usbhid-ups","dummy-ups").replace("port = auto","port = test.dev"))
PY
printf 'ups.status: OB\nbattery.charge: 42\n' > "$d/test.dev"
"${NUT_LIB:-/lib/nut}/dummy-ups" -a qnapups -u "$(id -un)" -F &
driver=$!
sleep 1
"${NUT_LIB:-/lib/nut}/upsd" -u "$(id -un)" -F &
server=$!
sleep 2
kill -0 "$server" "$driver"
test "$(upsc qnapups@127.0.0.1:13493 battery.charge)" = 42
test "$(upsc qnapups@127.0.0.1:13493 ups.status)" = OB
python3 - <<'PY'
import socket, os
from pathlib import Path
def probe(password, valid):
    with socket.create_connection(("127.0.0.1",13493),timeout=3) as sock:
        stream=sock.makefile("rb")
        def expect(prefix):
            response=stream.readline().decode().strip()
            if not response.startswith(prefix):
                raise RuntimeError(f"expected {prefix}, got {response.split()[:1]}")
        def query(cmd, prefix):
            sock.sendall((cmd+"\n").encode())
            expect(prefix)
        query("LIST UPS","BEGIN LIST UPS")
        expect("UPS qnapups ")
        expect("END LIST UPS")
        query("USERNAME test","OK")
        query("PASSWORD "+password,"OK")
        query("LOGIN qnapups","OK" if valid else "ERR")
        if valid:
            query("PRIMARY qnapups","ERR")
            query("GET VAR qnapups ups.status",'VAR qnapups ups.status "OB"')
            query("LOGOUT","OK")
probe("invalid",False)
users=(Path(os.environ["NUT_CONFPATH"])/"upsd.users").read_text()
probe(users.split("password = ")[1].splitlines()[0],True)
PY
kill "$driver"
wait "$driver" || true
driver=
for attempt in {1..20}; do
  if ! upsc qnapups@127.0.0.1:13493 ups.status >"$d/check" 2>&1; then
    grep -Eiq 'stale|driver not connected' "$d/check"
    break
  fi
  if ((attempt == 20)); then echo 'Disconnected driver still reports live data' >&2; exit 1; fi
  sleep 1
done
printf 'ups.status: OL\nbattery.charge: 55\n' > "$d/test.dev"
"${NUT_LIB:-/lib/nut}/dummy-ups" -a qnapups -u "$(id -un)" -F &
driver=$!
for attempt in {1..20}; do
  if [[ $(upsc qnapups@127.0.0.1:13493 ups.status 2>/dev/null) == OL ]]; then break; fi
  if ((attempt == 20)); then echo 'Reconnection failed' >&2; exit 1; fi
  sleep 1
done
test "$(upsc qnapups@127.0.0.1:13493 battery.charge)" = 55
echo PASS
