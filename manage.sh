#!/bin/bash
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd "$(dirname "$0")"
fail(){ echo "$*" >&2; exit 1; }
[[ $EUID == 0 && -x /usr/bin/pveversion && -d /etc/pve ]] || fail 'Requires root on Proxmox VE'
systemctl is-active --quiet pve-guests || fail 'pve-guests is inactive'
base=/opt/pnc
state=/var/lib/pnc
admin=/etc/pnc/admin
units=/etc/systemd/system
rule=/etc/sudoers.d/pnc
conflict(){
  [[ ! -e /etc/nut && ! -e /usr/local/etc/nut ]] || return 0
  for package in nut nut-server nut-client; do
    if [[ $(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null || true) == installed ]]; then return 0; fi
  done
  command -v upsd >/dev/null || pgrep -x upsd >/dev/null || [[ -n $(ss -Hln 'sport = :3493') ]]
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
  install -m644 systemd/pnc-{web,guard}.service "$units/"
  echo 'pnc ALL=(root) NOPASSWD: /usr/bin/python3 -I /opt/pnc/control.py rpc' | visudo -cf -
  echo 'pnc ALL=(root) NOPASSWD: /usr/bin/python3 -I /opt/pnc/control.py rpc' > "$rule"
  chmod 440 "$rule"
  systemctl daemon-reload
}
case ${1:-} in
 check|install)
  if conflict; then fail 'Existing NUT or TCP 3493 conflict. No migration or overwrite.'; fi
  for path in "$base" "$state" /etc/pnc "$rule" "$units"/pnc-{web,guard}.service; do
    [[ ! -e $path && ! -L $path ]] || fail "Conflict: $path"
  done
  if getent passwd pnc >/dev/null || getent group pnc >/dev/null; then fail 'Account conflict'; fi
  [[ -z $(ss -Hln 'sport = :8099') ]] || fail 'TCP 8099 busy'
  if [[ $1 == check ]]; then echo 'No conflict detected'; exit 0; fi
  [[ ${2:-} == --clean-host ]] || fail 'Confirm with --clean-host'
  apt-get update
  apt-get install -y nut-server nut-client python3-flask gunicorn sudo
  command -v upsdrvsvcctl >/dev/null || fail 'NUT 2.8 required'
  systemctl mask --now nut-monitor.service
  systemctl enable nut.target nut-server.service
  useradd --system --user-group --no-create-home --shell /usr/sbin/nologin pnc
  install -d -m700 "$state"
  install -d -m750 -g pnc /etc/pnc
  deploy
  touch "$state/owned"
  password
  systemctl enable --now pnc-guard pnc-web
  ;;
 update|password|uninstall)
  [[ -f $state/owned ]] || fail 'Installation not owned by PNC'
  case $1 in
    password) password; systemctl restart pnc-web ;;
    update)
      systemctl stop pnc-web
      deploy
      systemctl restart pnc-guard pnc-web
      ;;
    uninstall)
      [[ ${2:-} == --disable-protection ]] || fail 'Confirm with --disable-protection'
      systemctl disable --now pnc-web pnc-guard
      rm -f "$rule" "$units"/pnc-{web,guard}.service "$admin"
      rm -rf "$base"
      userdel pnc
      systemctl daemon-reload
      echo 'Protection removed. NUT, its monitor mask and private configuration backups retained.'
      ;;
  esac ;;
 *) fail 'Usage: manage.sh check|install --clean-host|update|password|uninstall --disable-protection' ;;
esac
