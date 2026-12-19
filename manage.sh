#!/bin/bash
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd "$(dirname "$0")"
fail(){ echo "$*" >&2; exit 1; }
[[ $EUID == 0 && -x /usr/bin/pveversion && -d /etc/pve ]] || fail 'Requires root on Proxmox VE'
base=/opt/pnc
state=/var/lib/pnc
admin=/etc/pnc/admin
units=/etc/systemd/system
rule=/etc/sudoers.d/pnc
services=(pnc-web.service pnc-guard.service pnc-recover.service pnc-repair.service)
network=nut-server.service.d/pnc-network.conf
driver=nut-driver@.service.d/pnc-driver.conf
assets=("${services[@]}" "$network" "$driver")
exec 9>/run/pnc-manage.lock
flock -n 9 || fail 'Another management operation is running'
platform(){
  [[ $(pveversion) == pve-manager/9.* ]] || fail 'Requires PVE 9'
  [[ ! -e /etc/pve/corosync.conf ]] || fail 'Standalone nodes only'
  systemctl is-active --quiet pve-guests || fail 'pve-guests is inactive'
  for path in app.py control.py templates/index.html static/{app.js,style.css} systemd/pnc-{network,driver}.conf systemd/pnc-{guard,web,recover,repair}.service; do
    [[ -s $path ]] || fail "Missing $path"
  done
  /usr/bin/python3 -I -c 'import ast,pathlib; [ast.parse(pathlib.Path(f).read_text()) for f in ("app.py","control.py")]'
}
conflict(){
  local package ports unit
  [[ ! -e /etc/nut && ! -L /etc/nut && ! -e /usr/local/etc/nut ]] || return 0
  for package in nut nut-server nut-client; do
    if [[ $(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null || true) == installed ]]; then return 0; fi
  done
  for unit in nut-monitor nut-server nut-driver-enumerator pnc-web pnc-guard pnc-recover pnc-repair; do
    [[ $(systemctl show "$unit.service" -p LoadState --value) == not-found ]] || return 0
  done
  ports=$(ss -Hlnt 'sport = :3493 or sport = :8099') || fail 'Cannot check ports'
  command -v upsd >/dev/null || pgrep -x 'upsd|upsmon' >/dev/null || [[ -n $ports ]]
}
password(){
  PNC_HOST=yes /usr/bin/python3 "$base/app.py" password
  chown root:pnc "$admin"
  chmod 640 "$admin"
}
deploy(){
  install -d -m755 "$base"/{templates,static}
  install -m644 app.py control.py "$base/"
  install -m644 templates/index.html "$base/templates/"
  install -m644 static/{app.js,style.css} "$base/static/"
  install -m644 systemd/pnc-{web,guard,recover,repair}.service "$units/"
  install -D -m644 systemd/pnc-network.conf "$units/$network"
  install -D -m644 systemd/pnc-driver.conf "$units/$driver"
  local policy='pnc ALL=(root) NOPASSWD: /usr/bin/python3 -I /opt/pnc/control.py rpc'
  echo "$policy" | visudo -cf -
  echo "$policy" | install -m440 /dev/stdin "$rule.tmp"
  mv -f "$rule.tmp" "$rule"
  systemctl daemon-reload
  systemctl enable pnc-recover.service
}
ready(){
  local attempt
  for attempt in {1..15}; do
    if systemctl is-active --quiet pnc-web && systemctl is-active --quiet pnc-guard &&
      [[ -f /run/pnc-guard/state ]] &&
      /usr/bin/python3 -I -c 'import urllib.request as u; assert b"ProxmoxNUTControl" in u.build_opener(u.ProxyHandler({})).open("http://127.0.0.1:8099/",timeout=2).read()' 2>/dev/null; then
      runuser -u pnc -- /usr/bin/sudo -n /usr/bin/python3 -I /opt/pnc/control.py rpc <<< '["status",{}]' >/dev/null
      return
    fi
    if ((attempt < 15)); then sleep 1; fi
  done
  echo 'Check journalctl -u pnc-web -u pnc-guard' >&2
  return 1
}
rollback(){
  trap - ERR
  echo 'Update failed. Restoring previous version.' >&2
  systemctl stop pnc-web || true
  cp -a "$snapshot/app/." "$base/"
  cp -a "$snapshot/rule" "$rule"
  for unit in "${assets[@]}"; do
    if [[ -f $snapshot/$unit ]]; then
      cp -a "$snapshot/$unit" "$units/"
    else
      if [[ $unit == *.service ]]; then systemctl disable "$unit" || true; fi
      rm -f "$units/$unit"
    fi
  done
  systemctl daemon-reload
  systemctl restart pnc-guard pnc-web
  exit 1
}
case ${1:-} in
 check|install)
  platform
  if conflict; then fail 'NUT, service or port conflict. No migration or overwrite.'; fi
  for path in "$units/$network" "$units/$driver" "$base" "$state" /etc/pnc "$rule" "$units"/pnc-{web,guard,recover,repair}.service; do
    [[ ! -e $path && ! -L $path ]] || fail "Conflict: $path"
  done
  if getent passwd pnc >/dev/null || getent group pnc >/dev/null; then fail 'Account conflict'; fi
  if [[ $1 == check ]]; then echo 'No conflict detected'; exit 0; fi
  [[ ${2:-} == --clean-host ]] || fail 'Confirm with --clean-host'
  apt-get update
  apt-get --no-remove install -y nut-server nut-client python3-flask gunicorn sudo
  command -v upsdrvsvcctl >/dev/null || fail 'NUT 2.8 required'
  systemctl mask --now nut-monitor.service
  systemctl enable nut.target nut-driver.target nut-driver-enumerator.service nut-server.service
  useradd --system --user-group --no-create-home --shell /usr/sbin/nologin pnc
  install -d -m700 "$state"
  install -d -m750 -g pnc /etc/pnc
  deploy
  touch "$state/owned"
  password
  systemctl enable --now pnc-guard pnc-web
  ready
  ;;
 update|password|uninstall)
  [[ -f $state/owned && ! -L $base && -d $base ]] || fail 'Installation not owned by PNC'
  case $1 in
    password) password; systemctl enable --now pnc-guard pnc-web; systemctl restart pnc-web; ready ;;
    update)
      platform
      /usr/bin/python3 -I control.py preflight
      snapshot=$(mktemp -d "$state/update.XXXXXX")
      cp -a "$base" "$snapshot/app"
      cp -a "$rule" "$snapshot/rule"
      for unit in "${assets[@]}"; do
        if [[ -e $units/$unit ]]; then install -D -m644 "$units/$unit" "$snapshot/$unit"; fi
      done
      set -E
      trap rollback ERR
      systemctl stop pnc-web
      /usr/bin/python3 -I control.py preflight
      deploy
      systemctl restart pnc-guard pnc-web
      ready
      trap - ERR
      rm -rf "$snapshot"
      ;;
    uninstall)
      [[ ${2:-} == --disable-protection ]] || fail 'Confirm with --disable-protection'
      [[ ! -e $state/pending.json ]] || fail 'Recover configuration first'
      systemctl disable --now pnc-web pnc-guard
      if [[ -f $units/pnc-recover.service ]]; then systemctl disable pnc-recover; fi
      rm -f "$units/$network" "$units/$driver" "$rule" "$units"/pnc-{web,guard,recover,repair}.service "$admin" "$state/owned"
      rm -rf "$base"
      userdel pnc
      systemctl daemon-reload
      echo 'Protection removed. NUT, its monitor mask and private configuration backups retained.'
      ;;
  esac ;;
 *) fail 'Usage: manage.sh check|install --clean-host|update|password|uninstall --disable-protection' ;;
esac
