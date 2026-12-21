"""Workstation side. Only fixed installer code goes into the SSH exec request."""
import base64
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import shlex
import socket

import paramiko

HERE = Path(__file__).resolve().parent
NAME = 'ProxmoxNUTControl 1.0.5'


class Problem(Exception):
    pass


def bundle():
    file = HERE/(NAME+'.tar.gz')
    blob = file.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    if file.with_name(file.name+'.sha256').read_bytes() != f'{digest}  {file.name}\n'.encode():
        raise Problem('digest')
    return dict(sha=digest, archive=base64.b64encode(blob).decode())


def validate(action, fields):
    host = fields['host'].strip()
    if not re.fullmatch(r'[\w.-]{1,253}', host, re.ASCII) or not re.fullmatch(
            r'[a-zA-Z_][a-zA-Z0-9_.-]{0,63}', fields['user']):
        raise Problem('host')
    if not re.fullmatch('[0-9]{1,5}', fields['ssh']) or not 1 <= int(fields['ssh']) <= 65535:
        raise Problem('host')
    if not fields['secret'] and not fields['key']:
        raise Problem('login')
    if action == 'install':
        if fields['admin'] != fields['repeat'] or not 1 <= len(fields['admin']) <= 256 or any(
                c in fields['admin'] for c in '\r\n\0'):
            raise Problem('password')
        if not re.fullmatch('[1-9][0-9]{3,4}', fields['port']) or not (
                1024 <= int(fields['port']) <= 65535) or fields['port'] in ('3493','8006'):
            raise Problem('port')
        try:
            net = ipaddress.IPv4Network(fields['cidr'])
            if not any(net.subnet_of(ipaddress.IPv4Network(x)) for x in (
                    '10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
                raise ValueError
        except ValueError:
            raise Problem('cidr') from None
    return host


class Reconnect(Exception):
    """The first, unauthenticated connection was used only to read the host key."""


class Trust(paramiko.MissingHostKeyPolicy):
    def __init__(self, confirm, pins):
        self.confirm, self.pins = confirm, pins
        self.approved = None

    def missing_host_key(self, client, hostname, key):
        fingerprint = 'SHA256:'+base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
        self.pins.mkdir(mode=0o700, exist_ok=True)
        pin = self.pins/hashlib.sha256(hostname.encode()).hexdigest()
        if self.approved is not None and self.approved != fingerprint:
            raise Problem('changed')
        if not pin.exists():
            # No SSH authentication timer is running during the human comparison.
            client.get_transport().close()
            if not self.confirm(hostname+' • '+key.get_name()+'\n'+fingerprint):
                raise Problem('cancel')
            with pin.open('x') as out:
                out.write(fingerprint)
            self.approved = fingerprint
            raise Reconnect
        if pin.read_text() != fingerprint:
            raise Problem('changed')


def run(action, fields, confirm, progress):
    host = validate(action, fields)
    req = dict(action=action)
    if action != 'connect':
        req.update(bundle())
    trust = Trust(confirm, Path.home()/'.pnc-hosts')
    secret = fields.pop('secret')
    key = None
    if fields['key']:
        try:
            key = paramiko.PKey.from_path(fields['key'], passphrase=secret.encode() if secret else None)
        except Exception:
            raise Problem('key') from None
    progress('ssh')
    endpoint = (socket.gethostbyname(host), int(fields['ssh']))
    for attempt in range(2):
        with paramiko.SSHClient() as client, socket.create_connection(endpoint, timeout=12) as sock:
            client.set_missing_host_key_policy(trust)
            try:
                client.connect(host.lower(), port=endpoint[1], username=fields['user'], sock=sock,
                               password=None if key else secret, pkey=key, look_for_keys=False,
                               allow_agent=False, banner_timeout=15, auth_timeout=25, timeout=15)
            except Reconnect:
                if attempt:
                    raise Problem('changed') from None
                progress('reconnect')
                continue
            client.get_transport().set_keepalive(15)
            ip = sock.getpeername()[0]
            if action in ('install','check'):
                req.update(ip=ip, source=sock.getsockname()[0])
            if action == 'install':
                if not any(ipaddress.IPv4Address(ip) in ipaddress.IPv4Network(n) for n in
                           ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
                    raise Problem('address')
                req.update(cidr=fields['cidr'], port=fields['port'], admin=fields.pop('admin'))
            code = (HERE/'remote.py').read_text(encoding='utf8')
            prefix = '' if fields['user'] == 'root' else 'sudo -n -- '
            progress('upload')
            stdin, stdout, stderr = client.exec_command(
                prefix+'/usr/bin/python3 -I -B -c '+shlex.quote(code), timeout=1800)
            stdin.write(json.dumps(req).encode())
            stdin.channel.shutdown_write()
            req.clear()
            while True:
                output = stdout.readline(4096)
                if not output:
                    if b'sudo' in stderr.read(4096):
                        raise Problem('root')
                    raise Problem('lost')
                result = json.loads(output)
                if 'stage' not in result:
                    break
                progress(result['stage'])
            if 'error' in result:
                raise Problem(result['error'])
            if 'url' in result and not re.fullmatch(r'https://[0-9.]+:[0-9]+/',result['url']):
                raise Problem('tls')
            return result
