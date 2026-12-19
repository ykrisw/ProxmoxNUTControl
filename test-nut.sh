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
accounts={"test":secrets.token_hex(12), "admin":secrets.token_hex(3),"upsmon":"secret","tiny":secrets.choice("0123456789"),"longpw":secrets.token_hex(251)[:501]}
config={**DEFAULT,"name":"qnapups","qnap_compat":True,"users":accounts,"usb":dict(driver=DEFAULT["driver"],manufacturer="Lab",model="Test Device",desc="Lab Test Device")}
for name,s in render(config,secrets.token_hex(24)).items():
    (d/name).write_text(s.replace(" 3493"," 13493").replace("usbhid-ups","dummy-ups").replace("port = auto","port = test.dev"))
PY
printf 'ups.status: OB\nbattery.charge: 42\n' > "$d/test.dev"
"${NUT_LIB:-/lib/nut}/dummy-ups" -a qnapups -u "$(id -un)" -F &
driver=$!
sleep 1
"${NUT_LIB:-/lib/nut}/upsd" -u "$(id -un)" -F &
server=$!
for attempt in {1..20}; do
  kill -0 "$server" "$driver"
  if [[ $(upsc qnapups@127.0.0.1:13493 battery.charge 2>/dev/null) == 42 ]]; then break; fi
  if ((attempt == 20)); then echo 'Initial data unavailable' >&2; exit 1; fi
  sleep 1
done
test "$(upsc qnapups@127.0.0.1:13493 battery.charge)" = 42
test "$(upsc qnapups@127.0.0.1:13493 ups.status)" = OB
python3 - <<'PY'
import socket, os
from pathlib import Path
def probe(username,password, valid):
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
        expect('UPS qnapups "Lab Test Device"')
        expect("END LIST UPS")
        query("USERNAME "+username,"OK")
        query("PASSWORD "+password,"OK")
        query("LOGIN qnapups","OK" if valid else "ERR ACCESS-DENIED")
        if valid:
            query("PRIMARY qnapups","ERR ACCESS-DENIED")
            query("FSD qnapups","ERR ACCESS-DENIED")
            query('SET VAR qnapups ups.status "OL"',"ERR ACCESS-DENIED")
            query("GET VAR qnapups ups.status",'VAR qnapups ups.status "OB"')
            query("LOGOUT","OK")

users=(Path(os.environ["NUT_CONFPATH"])/"upsd.users").read_text()
for username in ("test","admin","tiny","longpw"):
    password=users.split("["+username+"]")[1].split("password = ")[1].splitlines()[0]
    if username=="admin" and len(password)!=6:
        raise RuntimeError("QNAP password length")
    probe(username,password+"x",False)
    probe(username,password,True)
    print(username,"secondary PASS")
PY
python3 test_bridge_live.py OB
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
python3 test_bridge_live.py lost
# dummy-ups has no instant commands. Advertise a harmless test command to
# the same real upsd over a temporary driver socket and check its ACL.
python3 - <<'PY'
import os, socket, time
from pathlib import Path
d=Path(os.environ["NUT_CONFPATH"])
path=d/"dummy-ups-qnapups"
path.unlink(missing_ok=True)
with socket.socket(socket.AF_UNIX) as driver:
    driver.bind(str(path))
    driver.listen(1)
    driver.settimeout(20)
    conn,_=driver.accept()
    with conn, socket.create_connection(("127.0.0.1",13493),timeout=3) as client:
        conn.sendall(b'SETINFO ups.status "OB"\nADDCMD test.battery.start\nDATAOK\nDUMPDONE\n')
        stream=client.makefile("rb")
        def request(cmd):
            client.sendall((cmd+"\n").encode())
            return stream.readline(512).strip()
        for _ in range(30):
            if request("LIST CMD qnapups")==b"BEGIN LIST CMD qnapups":
                commands=[]
                while True:
                    line=stream.readline(512).strip()
                    if not line or line.startswith(b"END LIST"):break
                    commands.append(line)
                if b"CMD qnapups test.battery.start" in commands:break
            time.sleep(.1)
        else: raise RuntimeError("Test command unavailable")
        users=(d/"upsd.users").read_text()
        password=users.split("[admin]")[1].split("password = ")[1].splitlines()[0]
        for cmd in ("USERNAME admin","PASSWORD "+password,"LOGIN qnapups"):
            if request(cmd)!=b"OK":raise RuntimeError("Secondary login failed")
        if request("INSTCMD qnapups test.battery.start")!=b"ERR ACCESS-DENIED":
            raise RuntimeError("Expected command access denial")
        print("admin INSTCMD denied PASS")
path.unlink(missing_ok=True)
PY
printf 'ups.status: OL\nbattery.charge: 55\n' > "$d/test.dev"
"${NUT_LIB:-/lib/nut}/dummy-ups" -a qnapups -u "$(id -un)" -F &
driver=$!
for attempt in {1..20}; do
  if [[ $(upsc qnapups@127.0.0.1:13493 ups.status 2>/dev/null) == OL && $(upsc qnapups@127.0.0.1:13493 battery.charge 2>/dev/null) == 55 ]]; then break; fi
  if ((attempt == 20)); then echo 'Reconnection failed' >&2; exit 1; fi
  sleep 1
done
test "$(upsc qnapups@127.0.0.1:13493 battery.charge)" = 55
python3 test_bridge_live.py OL
python3 - <<'PY'
from control import *
users=(Path(os.environ["NUT_CONFPATH"])/"upsd.users").read_text()
secret=users.split("password = ")[-1].splitlines()[0]
with socket.create_connection(("127.0.0.1",13493),timeout=3) as sock:
    stream=sock.makefile("rb")
    def command(req,prefix):
        sock.sendall((req+"\n").encode())
        if not stream.readline().startswith(prefix):
            raise RuntimeError("NUT protocol error "+req.split()[0])
    command("LOGIN qnapups",b"ERR")
    command("USERNAME test",b"OK")
    command("PASSWORD "+users.split("password = ")[1].splitlines()[0],b"OK")
    command("LOGIN qnapups",b"OK")
    from verify_qnap import logged_in
    if not logged_in("127.0.0.1",13493) or logged_in("192.0.2.9",13493):
        raise RuntimeError("Client address mismatch")
    if notify_clients("qnapups",secret,13493,1)!="CLIENT WAIT EXPIRED":
        raise RuntimeError("Secondary was not counted")
    command("GET VAR qnapups ups.status",b'VAR qnapups ups.status "FSD')
    command("LOGOUT",b"OK")
PY
python3 test_bridge_live.py FSD
echo PASS
