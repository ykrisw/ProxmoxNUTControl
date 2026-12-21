"""Runs with isolated system Python on the verified SSH peer. No external modules."""
import base64
import fcntl
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile

NAME = 'ProxmoxNUTControl 1.0.5'
PREVIOUS_PACKAGE = 'f52f0b9d6204de54a27052f47692c5c907dae198bb673e30705a2cee914723ba'
PREVIOUS_TEMPLATE = '06bfa95db06881b3391caf648d066f108ea4e5cc0eb7e0745d792312df1e10d5'
WIZARD_PACKAGE = 'f17948e7fdc1450ca3e2025801205ae4867b152aa74dd18ac2e340348353d47e'
WIZARD_TEMPLATE = '90dc550b9d19942927c70721edd0ec4a62dd1d50b046caaa329fc0418534c5c9'
ROOT = Path('/root')
STATE = Path('/var/lib/pnc')
APP = Path('/opt/pnc')


class Failure(Exception):
    pass


def require(condition, key):
    if not condition:
        raise Failure(key)


def command(*args, error='system', data=None, cwd=None):
    result = subprocess.run(args, input=data or b'', stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, cwd=cwd)
    if result.returncode:
        for phrase, code in [(b'port in use', 'port'), (b'needs read/write', 'usb'),
                             (b'conflict', 'conflict'), (b'Restoring previous', 'rollback'),
                             (b'Another management', 'busy'), (b'cleanup requires review', 'retained'),
                             (b'Partial APT', 'apt'), (b'Failed to fetch', 'apt'),
                             (b'not assigned', 'address'), (b'Existing NUT', 'conflict')]:
            if phrase in result.stdout:
                raise Failure(code)
        raise Failure(error)
    return result.stdout.decode(errors='replace').strip()


def inventory():
    if (STATE/'purging').exists():
        return 'purging'
    if (STATE/'installing').exists():
        return 'partial'
    if (STATE/'owned').is_file():
        title = (APP/'templates/index.html').read_text()
        match = re.search(r'<title>ProxmoxNUTControl (\d+\.\d+\.\d+)</title>', title)
        if not match:
            match = re.search(r"\{% set version = '(\d+\.\d+\.\d+)' %\}", title)
        return match[1] if match else 'unknown'
    return 'empty'


def upgrade_available(version):
    if version == '1.0.4':
        return True
    page = APP/'templates/index.html'
    return (version == '1.0.5' and page.is_file() and not page.is_symlink()
            and files(page).hex() in (PREVIOUS_TEMPLATE, WIZARD_TEMPLATE))


def progress(stage):
    if __name__ == '__main__':
        try:
            print(json.dumps(dict(stage=stage)), flush=True)
        except BrokenPipeError:
            pass  # A disconnected client must not interrupt manage.sh.


def suggest(address, source):
    """Match the actual PVE interface, not a guessed prefix or a default route."""
    try:
        peer = ipaddress.IPv4Address(source)
        conn = os.environ.get('SSH_CONNECTION', '').split()
        if conn and (len(conn) != 4 or conn[0] != source or conn[2] != address):
            return ''
        interfaces = json.loads(command('ip','-j','-4','address','show','up'))
        networks = {ipaddress.IPv4Network((address, addr['prefixlen']),strict=False)
                    for interface in interfaces for addr in interface['addr_info']
                    if addr.get('local') == address and addr.get('family') == 'inet'}
        if len(networks) == 1:
            net = networks.pop()
            if peer in net and any(net.subnet_of(ipaddress.IPv4Network(private)) for private in
                                   ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
                return str(net)
    except (KeyError, TypeError, ValueError, Failure, OSError):
        pass
    return ''


def panel():
    cfg = dict(x.split('=', 1) for x in Path('/etc/pnc/lan.env').read_text().splitlines() if '=' in x)
    ip = ipaddress.IPv4Address(cfg['PNC_IP'])
    port = int(cfg['PNC_PORT'])
    fp = command('openssl', 'x509', '-in', '/etc/pnc/server.crt', '-noout', '-sha256', '-fingerprint')
    fingerprint = fp.split('=', 1)[1]
    require(re.fullmatch(r'(?:[A-Fa-f0-9]{2}:){31}[A-Fa-f0-9]{2}', fingerprint), 'tls')
    return dict(url=f'https://{ip}:{port}/', fingerprint=fingerprint)


def unpack(folder, blob, digest):
    require(hashlib.sha256(blob).hexdigest() == digest, 'digest')
    with tarfile.open(fileobj=io.BytesIO(blob), mode='r:gz') as archive:
        for member in archive:
            parts = Path(member.name).parts
            require(parts and parts[0] == NAME and '..' not in parts and
                    (member.isfile() or member.isdir()), 'digest')
            archive.extract(member, folder, filter='data')
    tree = folder/NAME
    require((tree/'manage.sh').is_file(), 'digest')
    package = folder/(NAME+'.tar.gz')
    package.write_bytes(blob)
    (folder/(package.name+'.sha256')).write_text(f'{digest}  {package.name}\n')
    return tree


def files(path):
    require(not path.is_symlink(), 'reserved')
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).digest()
    require(path.is_dir(), 'reserved')
    return {x.name: files(x) for x in path.iterdir()}


def reserve(folder):
    # Never overwrite unrelated recovery material. Publish by rename on the same FS.
    for src in folder.iterdir():
        dst = ROOT/src.name
        if os.path.lexists(dst):
            require(files(src) == files(dst), 'reserved')


def keep(folder):
    reserve(folder)
    for src in list(folder.iterdir()):
        dst = ROOT/src.name
        if not os.path.lexists(dst):
            src.rename(dst)


def identity(path):
    st = path.lstat()
    return [st.st_dev, st.st_ino, st.st_uid, st.st_gid, st.st_mtime_ns]


def cleanup_recovery(folder, evidence):
    retained = []
    for src in folder.iterdir():
        dst = ROOT/src.name
        if not os.path.lexists(dst):
            continue
        try:
            if evidence.get(src.name) != identity(dst) or files(dst) != files(src):
                retained.append(src.name)
            elif src.is_dir():
                shutil.rmtree(dst)
            else:
                dst.unlink()
        except (OSError, Failure):
            retained.append(src.name)
    return retained


def backup():
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        out = Path(tmp)/'before-1.0.5.tar.gz'
        with tarfile.open(out, 'w:gz') as archive:
            for path in [Path('/etc/nut'), Path('/etc/pnc'), APP, STATE]:
                archive.add(path, filter=lambda m: None if m.name in (
                    tmp.lstrip('/'), str(STATE/out.name).lstrip('/')) else m)
        out.chmod(0o600)
        with tarfile.open(out) as archive:
            require('etc/pnc/admin' in archive.getnames(), 'backup')
        out.replace(STATE/out.name)


def previous_files(folder, ledger):
    # Only replace the original three unmodified recovery paths from the test GUI.
    names = [p.name for p in folder.iterdir() if os.path.lexists(ROOT/p.name)]
    if not names:
        return {}
    require(ledger.is_file() and not ledger.is_symlink(), 'reserved')
    evidence = json.loads(ledger.read_bytes())
    package = ROOT/(NAME+'.tar.gz')
    require(package.name in names and not package.is_symlink() and package.is_file(), 'reserved')
    blob = package.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    require(digest in (PREVIOUS_PACKAGE, WIZARD_PACKAGE), 'reserved')
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        unpack(Path(tmp), blob, digest)
        for name in names:
            require(evidence.get(name) == identity(ROOT/name)
                    and files(ROOT/name) == files(Path(tmp)/name), 'reserved')
    return {name:evidence[name] for name in names}


def deploy(folder, tree, args, data, action, old, ledger):
    # Keep the old package available for rollback until manage.sh succeeds.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='.pnc-rollback-') as tmp:
        command('./manage.sh', *args, cwd=tree, data=data, error=action)
        saved = Path(tmp)
        missing = []
        try:
            for name, expected in old.items():
                require(identity(ROOT/name) == expected, 'reserved')
                (ROOT/name).rename(saved/name)
            reserve(folder)
            missing = [p.name for p in folder.iterdir() if not os.path.lexists(ROOT/p.name)]
            progress('recovery')
            keep(folder)
            if missing:
                with tempfile.TemporaryDirectory(dir=ledger.parent) as staging:
                    record = Path(staging)/'record'
                    record.write_text(json.dumps({n:identity(ROOT/n) for n in missing}))
                    record.chmod(0o600)
                    record.replace(ledger)
        except BaseException:
            for name in missing:
                if not (folder/name).exists() and (ROOT/name).exists():
                    (ROOT/name).rename(folder/name)
            for src in saved.iterdir():
                src.rename(ROOT/src.name)
            raise


def safe():
    command('/usr/bin/python3', '-I', APP/'control.py', 'preflight', error='power')


def execute(req):
    action = req['action']
    ledger = STATE/'desktop-recovery.json'
    require(os.geteuid() == 0, 'root')
    progress('inventory')
    current = inventory()
    if action == 'connect':
        return dict(version=current, **(panel() if current in ('1.0.4', '1.0.5') else {}))
    progress('platform')
    require(shutil.which('pveversion') and Path('/etc/pve').is_dir() and
            not Path('/etc/pve/corosync.conf').exists() and not Path('/etc/killpower').exists()
            and command('pveversion').startswith('pve-manager/9.'), 'system')
    command('systemctl', 'is-active', '--quiet', 'pve-guests')
    require(all(shutil.which(x) for x in ('apt-get','dpkg','udevadm','openssl','ss','ip','flock')), 'system')
    require(shutil.disk_usage(ROOT).free > 32*1024**2, 'space')
    if action in ('install', 'update', 'check'):
        require(shutil.disk_usage('/var').free > 512*1024**2, 'space')
    require(action in ('install','update','remove','check'), 'system')
    if action == 'install':
        require(current in ('empty','partial'), 'exists')
    if action == 'update':
        require(upgrade_available(current), 'upgrade')
    if action == 'remove':
        require(current in ('partial','purging','1.0.4','1.0.5'), 'missing')
    if current in ('1.0.4', '1.0.5') and action in ('update','remove'):
        progress('power')
        safe()
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='.pnc-') as tmp:
        folder = Path(tmp)
        progress('digest')
        tree = unpack(folder, base64.b64decode(req['archive'], validate=True), req['sha'])
        if current in ('empty','partial') and action != 'remove':
            progress('conflicts')
            command('./manage.sh', 'check', cwd=tree, error='conflict')
        if action == 'check':
            result = dict(version=current, upgrade=upgrade_available(current))
            if current in ('empty','partial'):
                progress('network')
                result.update(cidr=suggest(req['ip'],req['source']), source=req['source'])
            elif current not in ('unknown','purging'):
                result.update(panel())
            return result
        if action == 'remove':
            evidence = json.loads(ledger.read_bytes()) if ledger.is_file() else {}
            # Compare recovery files against the exact installed build on direct removal.
            package = ROOT/(NAME+'.tar.gz')
            if package.is_file() and not package.is_symlink() and evidence.get(package.name) == identity(package):
                digest = files(package).hex()
                if digest in (PREVIOUS_PACKAGE, WIZARD_PACKAGE):
                    folder = Path(tmp)/'reference'
                    folder.mkdir()
                    unpack(folder, package.read_bytes(), digest)
            progress('remove')
            command('./manage.sh','uninstall','--disable-protection','--purge-nut',
                    cwd=tree, error='remove')
            progress('cleanup')
            # finish_purge already ran check_install final under the management lock.
            require(not any(os.path.lexists(p) for p in
                            (STATE, APP, Path('/run/pnc-manage.lock'), Path('/run/pnc-usb'))), 'retained')
            return dict(version='removed', retained=cleanup_recovery(folder, evidence))
        old = previous_files(folder, ledger) if action == 'update' and current == '1.0.5' else {}
        if not old:
            reserve(folder)
        if action == 'install':
            ip = str(ipaddress.IPv4Address(req['ip']))
            port = str(int(req['port']))
            net = ipaddress.IPv4Network(req['cidr'])
            require(ipaddress.IPv4Address(req['source']) in net, 'cidr')
            password = req.pop('admin')
            require(1 <= len(password) <= 256 and not any(x in password for x in '\r\n\0'), 'password')
            args = ['install','--clean-host',ip,port,str(net)]
            data = ((password+'\n')*2).encode()
            os.environ['PNC_DESKTOP'] = '1'
        else:
            args, data = ['update'], None
            progress('backup')
            backup()
        progress(action)
        if current == '1.0.5' and action == 'update':
            expected = files(tree/'templates/index.html')
        deploy(folder, tree, args, data, action, old, ledger)
        if current == '1.0.5' and action == 'update':
            require(files(APP/'templates/index.html') == expected, 'verify')
        progress('verify')
        require(inventory() == '1.0.5', 'verify')
        command('systemctl','is-active','--quiet','pnc-web',error='verify')
        command('systemctl','is-active','--quiet','pnc-guard',error='verify')
        progress('tls')
        command('/usr/bin/python3','-I',APP/'lan.py','probe',error='tls')
        return dict(version='1.0.5', **panel())


if __name__ == '__main__':
    os.umask(0o022)
    os.environ['PATH'] = '/usr/sbin:/usr/bin:/sbin:/bin'
    os.environ['DEBIAN_FRONTEND'] = 'noninteractive'
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        request = json.load(sys.stdin.buffer)
        lock = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = execute(request)
    except Failure as exc:
        result = dict(error=str(exc))
    except BlockingIOError:
        result = dict(error='busy')
    except Exception:
        result = dict(error='system')
    print(json.dumps(result))
