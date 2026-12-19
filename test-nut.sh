#!/bin/bash
# Run as a normal user with Debian NUT binaries, port 13493.
set -eu
[[ $EUID != 0 ]]
d=$(mktemp -d)
export NUT_CONFPATH=$d NUT_STATEPATH=$d NUT_ALTPIDPATH=$d NUT_PIDPATH=$d
trap 'for p in ${server:-} ${driver:-}; do kill "$p" || true; done; wait; rm -rf "$d"' EXIT
python3 - <<'PY'
from control import *
d=Path(os.environ['NUT_CONFPATH'])
for name,s in render({**DEFAULT,"name":"qnapups","users":{"test":os.urandom(12).hex()}}).items():
    (d/name).write_text(s.replace("3493","13493").replace("usbhid-ups","dummy-ups").replace("port = auto","port = test.dev"))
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
echo PASS
