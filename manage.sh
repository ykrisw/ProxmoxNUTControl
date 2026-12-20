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
services=(pnc-tls.timer pnc-tls.service pnc-web.service pnc-guard.service pnc-recover.service pnc-repair.service pnc-link.service)
network=nut-server.service.d/pnc-network.conf
driver=nut-driver@.service.d/pnc-driver.conf
assets=("${services[@]}" "$network" "$driver")
exec 9>/run/pnc-manage.lock
flock -n 9 || fail 'Another management operation is running'
platform(){
  [[ $(pveversion) == pve-manager/9.* ]] || fail 'Requires PVE 9'
  [[ ! -e /etc/killpower && ! -L /etc/killpower ]] || fail "Unsafe NUT powerdown flag"
  [[ ! -e /etc/pve/corosync.conf ]] || fail 'Standalone nodes only'
  systemctl is-active --quiet pve-guests || fail 'pve-guests is inactive'
  for path in nut_cleanup.py app.py control.py lan.py bridge.py templates/index.html static/{app.js,style.css} systemd/pnc-{network,driver}.conf systemd/pnc-{guard,web,recover,repair,link,tls}.service systemd/pnc-tls.timer; do
    [[ -s $path ]] || fail "Missing $path"
  done
  /usr/bin/python3 -I -c 'import ast,pathlib; [ast.parse(pathlib.Path(f).read_text()) for f in ("app.py","control.py","bridge.py","lan.py")]'
}
resume_check(){
  local path line account ports
  [[ -O $state && ! -L $state && ! -e $state/config.json && ! -e $state/pending.json ]] || fail 'Existing installation or pending recovery'
  for path in "$base" "$state/installing" "$state/managed-nut" /etc/pnc "$admin" /etc/nut "$rule"; do
    [[ ! -L $path ]] || fail "Unexpected symlink: $path"
  done
  if [[ ! -f $state/installing ]]; then
    # Preview 1 before the progress marker, interrupted at TLS/password setup.
    [[ -f $state/owned && -f $state/managed-nut && $(<"$state/managed-nut") == 'nut-server nut-client' &&
       -f $base/app.py && -f $rule && ! -e $admin ]] || fail 'Existing installation'
  fi
  ports=$(ss -Hlnt 'sport = :3493') || fail 'Cannot check ports'
  [[ ! -e /usr/local/etc/nut && -z $ports ]] || fail 'NUT conflict'
  if pgrep -x 'upsd|upsmon' >/dev/null; then fail 'NUT running'; fi
  for path in /etc/nut/{ups.conf,upsd.users,nut.conf,upsd.conf,upsmon.conf}; do
    [[ ! -L $path ]] || fail "Unexpected symlink: $path"
    [[ -e $path ]] || continue
    while IFS= read -r line || [[ -n $line ]]; do
      [[ $line =~ ^[[:space:]]*(#|$) ]] && continue
      if [[ $line =~ ^[[:space:]]*(\[|MONITOR|LISTEN|MODE[[:space:]]*=) && ! $line =~ ^[[:space:]]*MODE=none[[:space:]]*$ ]]; then
        fail "Existing NUT configuration: $path"
      fi
    done < "$path"
  done
  if account=$(getent passwd pnc); then
    [[ $account == pnc:*:/usr/sbin/nologin && ( -f $state/creating-user || -f $state/owned ) ]] || fail 'Account conflict'
  fi
  echo 'Resuming interrupted installation'
}
conflict(){
  local package ports unit
  [[ ! -e /etc/nut && ! -L /etc/nut && ! -e /usr/local/etc/nut ]] || return 0
  for package in nut nut-server nut-client nut-snmp; do
    if [[ $(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null || true) == installed ]]; then return 0; fi
  done
  for unit in nut-monitor nut-server nut-driver-enumerator pnc-web pnc-guard pnc-recover pnc-repair pnc-link pnc-tls; do
    [[ $(systemctl show "$unit.service" -p LoadState --value) == not-found ]] || return 0
  done
  for unit in "$units"/nut-driver@*.service.d "$units"/nut-driver.target.wants/nut-driver@*.service "$units"/nut-monitor.service; do
    [[ ! -e $unit && ! -L $unit ]] || return 0
  done
  ports=$(ss -Hlnt 'sport = :3493') || fail 'Cannot check ports'
  command -v upsd >/dev/null || pgrep -x 'upsd|upsmon' >/dev/null || [[ -n $ports ]]
}
password(){
  PNC_HOST=yes /usr/bin/python3 "$base/app.py" password
  chown root:pnc "$admin"
  chmod 640 "$admin"
}
deploy(){
  install -d -m755 "$base"/{templates,static}
  install -m644 app.py control.py lan.py bridge.py "$base/"
  install -m644 templates/index.html "$base/templates/"
  install -m644 static/{app.js,style.css} "$base/static/"
  install -m644 systemd/pnc-{web,guard,recover,repair,link,tls}.service systemd/pnc-tls.timer "$units/"
  install -D -m644 systemd/pnc-network.conf "$units/$network"
  install -D -m644 systemd/pnc-driver.conf "$units/$driver"
  local policy='pnc ALL=(root) NOPASSWD: /usr/bin/python3 -I /opt/pnc/control.py rpc'
  echo "$policy" | visudo -cf -
  echo "$policy" | install -m440 /dev/stdin "$rule.tmp"
  mv -f "$rule.tmp" "$rule"
  systemctl daemon-reload
  systemctl enable pnc-recover.service pnc-link.service
}
ready(){
  local attempt
  for attempt in {1..15}; do
    if systemctl is-active --quiet pnc-web && systemctl is-active --quiet pnc-guard &&
      [[ -f /run/pnc-guard/state ]] &&
      /usr/bin/python3 -I "$base/lan.py" probe 2>/dev/null; then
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
      cp -a "$snapshot/$unit" "$units/$unit"
    else
      if [[ $unit == *.timer ]]; then systemctl disable --now "$unit" || true; fi
      if [[ $unit == *.service ]]; then systemctl disable "$unit" || true; fi
      rm -f "$units/$unit"
    fi
  done
  systemctl daemon-reload
  if [[ -f $state/routes ]]; then systemctl restart pnc-link; fi
  systemctl restart pnc-guard pnc-web
  exit 1
}
# Record only new packages, excluding upgrades and residual configurations.
install_packages(){
  local plan op pkg version rest status rc=0
  local -a candidates=()
  plan=$(LC_ALL=C apt-get -s --no-remove install "$@")
  while read -r op pkg version rest; do
    [[ $op == Inst && $version == "("* && $pkg =~ ^[a-z0-9][a-z0-9.+:-]+$ ]] || continue
    status=$(dpkg-query -W -f='${db:Status-Status}' "$pkg" 2>/dev/null || true)
    if [[ -z $status || $status == not-installed ]]; then
      candidates+=("$pkg")
    fi
  done <<< "$plan"
  apt-get --no-remove install -y "$@" || rc=$?
  for pkg in "${candidates[@]}"; do
    if [[ $(dpkg-query -W -f='${db:Status-Status}' "$pkg" 2>/dev/null || true) == installed ]]; then
      echo "$pkg" >> "$state/new-packages"
    fi
  done
  return "$rc"
}
# Simulate removal using a private copy of APT's automatic flags. Never run
# a global autoremove or change package selection on the host.
unused_packages(){
  local flags plan op pkg rest
  local -A added=()
  local -a roots=("${packages[@]}")
  [[ -s $state/new-packages ]] || return 0
  while read -r pkg; do
    [[ $pkg =~ ^[a-z0-9][a-z0-9.+:-]+$ ]] || continue
    added[$pkg]=1
  done < "$state/new-packages"
  for pkg in gunicorn python3-flask; do
    if [[ -n ${added[$pkg]:-} ]]; then roots+=("$pkg"); fi
  done
  flags=$(mktemp "$state/apt.XXXXXX")
  if [[ -f /var/lib/apt/extended_states ]]; then cp /var/lib/apt/extended_states "$flags"; fi
  apt-mark -f="$flags" auto "${roots[@]}" >/dev/null
  plan=$(LC_ALL=C apt-get -s -o "Dir::State::extended_states=$flags" autoremove)
  rm -f "$flags"
  while read -r op pkg rest; do
    [[ $op == Remv && $pkg =~ ^[a-z0-9][a-z0-9.+:-]+$ ]] || continue
    case ${pkg%%:*} in
      nut-server|nut-client|nut-snmp|sudo|openssl|pve-*|proxmox-*) continue ;;
    esac
    if [[ -n ${added[$pkg]:-} ]]; then packages+=("$pkg"); fi
  done <<< "$plan"
}
# Only installations which recorded ownership before the first configuration
# may purge. Never pass package names read from disk directly to dpkg.
install_snmp(){
  if [[ $(dpkg-query -W -f='${db:Status-Status}' nut-snmp 2>/dev/null || true) != installed ]]; then
    touch "$state/managed-snmp"
    install_packages nut-snmp
  fi
}
packages=(nut-server nut-client)
purge_check(){
  if [[ -f $state/managed-snmp ]]; then packages+=(nut-snmp); fi
  [[ -f $state/managed-nut && $(<"$state/managed-nut") == 'nut-server nut-client' ]] || fail 'No NUT ownership record'
  [[ ! -L /etc/nut && ! -L /etc/pnc && ! -L $state ]] || fail 'Unexpected symlink'
  local path
  for path in /etc/nut/* /etc/nut/.[!.]* /etc/nut/..?*; do
    [[ -e $path || -L $path ]] || continue
    [[ -f $path && ! -L $path ]] || fail "Unexpected NUT file: $path"
    case ${path##*/} in
      nut.conf|ups.conf|upsd.conf|upsd.users|upsmon.conf|upssched.conf) ;;
      *) fail "Preserve unmanaged file before purge: $path" ;;
    esac
  done
  unused_packages
  dpkg --no-act --purge "${packages[@]}"
}
purge_nut(){
  local path name
  systemctl stop nut-driver-enumerator.path nut.target nut-server.service nut-driver.target
  systemctl unmask nut-monitor.service
  for path in "$units"/nut-driver.target.wants/nut-driver@*.service; do
    [[ -L $path ]] || continue
    name=${path##*/}
    systemctl disable --now "$name"
  done
  for path in "$units"/nut-driver@*.service.d; do
    [[ -d $path && ! -L $path ]] || continue
    rm -f "$path"/nut-driver-enumerator-generated{,-checksum}.conf
    rmdir "$path" 2>/dev/null || true
  done
  dpkg --purge "${packages[@]}"
  if [[ -d /etc/nut ]]; then
    rm -f /etc/nut/{nut.conf,ups.conf,upsd.conf,upsd.users,upsmon.conf,upssched.conf}
    rmdir /etc/nut
  fi
}
check_install(){
  local path
  platform
  if [[ -f $state/installing || -f $state/owned ]]; then
    resume_check
  else
    if conflict; then fail 'NUT, service or port conflict. No migration or overwrite.'; fi
    for path in "$units/$network" "$units/$driver" "$base" "$state" /var/lib/pnc-sessions /etc/pnc "$rule" "$units"/pnc-{web,guard,recover,repair,link,tls}.service "$units/pnc-tls.timer"; do
      [[ ! -e $path && ! -L $path ]] || fail "Conflict: $path"
    done
    if getent passwd pnc >/dev/null || getent group pnc >/dev/null; then fail 'Account conflict'; fi
  fi
}
case ${1:-} in
 check|install)
  check_install
  if [[ $1 == check ]]; then echo 'No conflict detected'; exit 0; fi
  [[ ${2:-} == --clean-host ]] || fail 'Confirm with --clean-host'
  [[ $# -ge 5 ]] || fail 'Usage: install --clean-host HOST_IP HTTPS_PORT ADMIN_CIDR'
  if [[ -f /etc/pnc/lan.env && -s $admin ]]; then
    /usr/bin/python3 -I lan.py resume "${@:3}"
  else
    /usr/bin/python3 -I lan.py check "${@:3}"
  fi
  track_nut=no
  apt-get update
  if [[ ! -d $state ]]; then
    staging=$(mktemp -d "$state.tmp.XXXXXX")
    touch "$staging/installing"
    mv -T "$staging" "$state"
    /usr/bin/python3 -I nut_cleanup.py before
    track_nut=yes
  else
    touch "$state/installing"
  fi
  install_packages nut-server nut-client python3-flask gunicorn sudo openssl
  install_snmp
  if [[ ${track_nut:-} == yes ]]; then /usr/bin/python3 -I nut_cleanup.py after; fi
  command -v upsdrvsvcctl >/dev/null || fail 'NUT 2.8 required'
  systemctl mask --now nut-monitor.service
  systemctl enable nut.target nut-driver.target nut-driver-enumerator.service nut-server.service
  if ! getent passwd pnc >/dev/null; then
    touch "$state/creating-user"
    useradd --system --user-group --no-create-home --shell /usr/sbin/nologin pnc
  fi
  install -d -m750 -g pnc /etc/pnc
  deploy
  touch "$state/owned"
  echo 'nut-server nut-client' > "$state/managed-nut"
  if [[ ! -s $admin ]]; then
    /usr/bin/python3 -I "$base/lan.py" configure "${@:3}"
    password
  else
    [[ -s /etc/pnc/lan.env ]] || fail "Incomplete HTTPS configuration"
    chown root:pnc "$admin"
    chmod 640 "$admin"
  fi
  systemctl enable --now pnc-guard pnc-web
  ready
  systemctl enable --now pnc-tls.timer
  /usr/bin/python3 -I "$base/lan.py" fingerprint
  rm -f "$state/installing" "$state/creating-user"
  ;;
 update|password|uninstall|lan|fingerprint|restore-tls|renew-tls)
  [[ -f $state/owned && ! -L $base && -d $base ]] || fail 'Installation not owned by PNC'
  if [[ -f /etc/pnc/tls.pending ]]; then
    /usr/bin/python3 -I "$base/lan.py" recover
    systemctl restart pnc-web
  fi
  case $1 in
    restore-tls|renew-tls)
      [[ $# == 1 ]] || fail 'Unexpected TLS arguments'
      /usr/bin/python3 -I "$base/lan.py" "$1"
      systemctl enable --now pnc-tls.timer
      /usr/bin/python3 -I "$base/lan.py" fingerprint ;;
    fingerprint) /usr/bin/python3 -I "$base/lan.py" fingerprint ;;
    lan)
      [[ $# -ge 4 ]] || fail 'Usage: lan HOST_IP HTTPS_PORT ADMIN_CIDR'
      snapshot=$(mktemp -d "$state/lan.XXXXXX")
      cp -a /etc/pnc/. "$snapshot/"
      systemctl stop pnc-web
      if /usr/bin/python3 -I "$base/lan.py" configure "${@:2}" && systemctl start pnc-web && ready; then
        rm -rf "$snapshot"
        /usr/bin/python3 -I "$base/lan.py" fingerprint
      else
        cp -a "$snapshot/." /etc/pnc/
        rm -rf "$snapshot"
        systemctl restart pnc-web
        fail 'HTTPS change failed. Previous identity restored.'
      fi ;;
    password) password; systemctl enable --now pnc-guard pnc-web; systemctl restart pnc-web; ready; systemctl enable --now pnc-tls.timer; rm -f "$state/installing" "$state/creating-user" ;;
    update)
      platform
      if [[ ! -e /etc/pnc/lan.env ]]; then
        [[ $# == 4 ]] || fail 'First HTTPS upgrade requires update HOST_IP HTTPS_PORT ADMIN_CIDR'
        /usr/bin/python3 -I lan.py configure "$2" "$3" "$4"
      fi
      /usr/bin/python3 -I control.py preflight
      install_snmp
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
      if [[ -f $state/routes ]]; then systemctl restart pnc-link; fi
      systemctl restart pnc-guard pnc-web
      ready
      systemctl enable --now pnc-tls.timer
      trap - ERR
      rm -rf "$snapshot"
      /usr/bin/python3 -I "$base/lan.py" fingerprint
      ;;
    uninstall)
      [[ ${2:-} == --disable-protection ]] || fail 'Confirm with --disable-protection'
      [[ ! -e $state/pending.json ]] || fail 'Recover configuration first'
      [[ $# == 2 || ( $# == 3 && $3 == --purge-nut ) ]] || fail 'Unknown uninstall option'
      if [[ ${3:-} == --purge-nut ]]; then purge_check; fi
      systemctl stop pnc-web
      /usr/bin/python3 -I control.py preflight || { systemctl start pnc-web; fail 'Confirm mains power and UPS connectivity before uninstall'; }
      if [[ -f $units/pnc-link.service ]]; then
        systemctl disable --now pnc-link
        if [[ -f $state/routes && ${3:-} != --purge-nut ]]; then
          /usr/bin/python3 -I control.py direct
          systemctl restart nut-server
        fi
      fi
      if [[ -f $units/pnc-tls.timer ]]; then
        systemctl disable --now pnc-tls.timer
        systemctl stop pnc-tls.service
        systemctl clean --what=state pnc-tls.timer
      fi
      systemctl disable --now pnc-web pnc-guard
      systemctl clean --what=state pnc-web
      systemctl stop pnc-repair.service pnc-recover.service
      if [[ ${3:-} == --purge-nut ]]; then purge_nut; fi
      if [[ -f $units/pnc-recover.service ]]; then systemctl disable pnc-recover; fi
      rm -f "$units/$network" "$units/$driver" "$rule" "$units"/pnc-{web,guard,recover,repair,link,tls}.service "$units/pnc-tls.timer" "$admin" "$state/owned"
      rmdir "$units/nut-driver@.service.d" "$units/nut-server.service.d" 2>/dev/null || true
      rm -f /etc/pnc/{server.crt,server.key,lan.env,ca.crt,tls.pending,tls.backup,tls.error}
      rm -f "$rule.tmp" /etc/pnc/.tls-????????
      for path in /etc/pnc/.pnc-stage-????????; do
        [[ -d $path && ! -L $path ]] || continue
        rm -f "$path"/{server.crt,server.key,lan.env}
        rmdir "$path"
      done
      rmdir /etc/pnc
      rm -rf "$base"
      userdel pnc
      systemctl daemon-reload
      if [[ ${3:-} == --purge-nut ]]; then
        cleanup_status=0
        /usr/bin/python3 -I nut_cleanup.py purge || cleanup_status=$?
        rm -rf "$state"
        systemctl reset-failed nut-server.service nut-monitor.service nut-driver-enumerator.service 2>/dev/null || true
        check_install
        rm -f /run/pnc-manage.lock
        if (( cleanup_status != 0 )); then
          echo 'PNC removed. NUT resource check requires review.' >&2
          exit "$cleanup_status"
        fi
        echo 'No conflict detected'
      else
        echo 'Protection removed. NUT, its monitor mask and private configuration backups retained.'
      fi
      ;;
  esac ;;
 *) fail 'Usage: manage.sh check|install --clean-host IP PORT ADMIN_CIDR [--tls CERT KEY]|update|lan IP PORT ADMIN_CIDR [--tls CERT KEY|--renew]|fingerprint|renew-tls|restore-tls|password|uninstall --disable-protection [--purge-nut]' ;;
esac
