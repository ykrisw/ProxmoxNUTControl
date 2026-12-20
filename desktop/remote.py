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
        return match[1] if match else 'unknown'
    return 'empty'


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


def safe():
    command('/usr/bin/python3', '-I', APP/'control.py', 'preflight', error='power')


def execute(req):
    action = req['action']
    ledger = STATE/'desktop-recovery.json'
    require(os.geteuid() == 0, 'root')
    current = inventory()
    if action == 'connect':
        return dict(version=current, **(panel() if current in ('1.0.4', '1.0.5') else {}))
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
        require(current == '1.0.4', 'upgrade')
    if action == 'remove':
        require(current in ('partial','purging','1.0.4','1.0.5'), 'missing')
    if current in ('1.0.4', '1.0.5') and action in ('update','remove','check'):
        safe()
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='.pnc-') as tmp:
        folder = Path(tmp)
        tree = unpack(folder, base64.b64decode(req['archive'], validate=True), req['sha'])
        if current in ('empty','partial') and action != 'remove':
            command('./manage.sh', 'check', cwd=tree, error='conflict')
        if action == 'check':
            require(current not in ('unknown','purging'), 'exists')
            return dict(version=current, **(panel() if current.startswith('1.') else {}))
        if action == 'remove':
            evidence = json.loads(ledger.read_bytes()) if ledger.is_file() else {}
            command('./manage.sh','uninstall','--disable-protection','--purge-nut',
                    cwd=tree, error='remove')
            command('./manage.sh','check',cwd=tree,error='retained')
            return dict(version='removed', retained=cleanup_recovery(folder, evidence))
        reserve(folder)
        missing = [src.name for src in folder.iterdir() if not os.path.lexists(ROOT/src.name)]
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
            backup()
        command('./manage.sh', *args, cwd=tree, data=data, error=action)
        keep(folder)
        if missing:
            ledger.write_text(json.dumps({n:identity(ROOT/n) for n in missing}))
            ledger.chmod(0o600)
        require(inventory() == '1.0.5', 'verify')
        command('systemctl','is-active','--quiet','pnc-web',error='verify')
        command('systemctl','is-active','--quiet','pnc-guard',error='verify')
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
