"""Run with PYTHONPATH=desktop. SSH is confined to loopback."""
import shutil
import base64
import hashlib
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

import paramiko

import client
import remote


def inputs(**change):
    return dict(dict(host='127.0.0.1',ssh='22',user='root',key='',secret='local-test',
                     port='8443',cidr='192.168.1.0/24',admin='a',repeat='a'), **change)


class Server(paramiko.ServerInterface):
    def __init__(self):
        self.exec = threading.Event()
        self.auth = False

    def get_allowed_auths(self, user):
        return 'password,publickey'

    def check_auth_password(self, user, password):
        self.auth = True
        return paramiko.AUTH_SUCCESSFUL if password == 'local-test' else paramiko.AUTH_FAILED

    def check_auth_publickey(self, user, key):
        self.auth = True
        return paramiko.AUTH_SUCCESSFUL if key == self.authorized else paramiko.AUTH_FAILED

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED

    def check_channel_exec_request(self, channel, command):
        self.command = command
        self.exec.set()
        return True


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = paramiko.RSAKey.generate(2048)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.enterContext(patch.object(Path, 'home', return_value=self.path))
        self.enterContext(patch.object(client, 'HERE', self.path))
        (self.path/'remote.py').write_bytes(Path(remote.__file__).read_bytes())
        for file in Path('dist').glob('*.tar.gz*'):
            (self.path/file.name).write_bytes(file.read_bytes())

    def talk(self, changed=False, confirm=True, drop=False, action='connect', rotate=False, **fields):
        srv = self.srv = Server()
        srv.authorized = self.key
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0))
            listener.listen()
            port = listener.getsockname()[1]
            def serve():
                with paramiko.Transport(listener.accept()[0]) as first:
                    first.add_server_key(self.key)
                    try:
                        first.start_server(server=srv)
                        first.accept(2)
                    except (EOFError,OSError,paramiko.SSHException):
                        pass
                if changed or not confirm:
                    return
                if rotate:
                    srv.authorized = paramiko.RSAKey.generate(2048)

                with paramiko.Transport(listener.accept()[0]) as t:
                    t.add_server_key(srv.authorized)
                    try:
                        t.start_server(server=srv)
                        ch = t.accept(3)
                        if not ch or not srv.exec.wait(2):
                            return
                        srv.req = json.load(ch.makefile('rb'))
                        if not drop:
                            ch.sendall(b'{"version":"empty"}')
                            ch.send_exit_status(0)
                            ch.shutdown_write()
                            ch.close()
                    except (EOFError,OSError,paramiko.SSHException):
                        pass
            worker = threading.Thread(target=serve, daemon=True)
            worker.start()
            if changed:
                pins = self.path/'.pnc-hosts'
                pins.mkdir()
                (pins/hashlib.sha256(f'[127.0.0.1]:{port}'.encode()).hexdigest()).write_text('other')
            try:
                self.progress = []
                return client.run(action,inputs(ssh=str(port),**fields),lambda k:confirm, self.progress.append)
            finally:
                worker.join(4)

    def test_password(self):
        self.assertEqual(self.talk()['version'],'empty')
        self.assertNotIn(b'local-test', self.srv.command)
        self.assertEqual(self.srv.req,dict(action='connect'))

    def test_private_key(self):
        key = self.path/'test-key'
        self.key.write_private_key_file(str(key),'passphrase')
        self.assertEqual(self.talk(key=str(key),secret='passphrase')['version'],'empty')

    def test_reconnect_after_expiry(self):
        self.assertEqual(self.talk()['version'],'empty')
        self.assertEqual(self.progress,['ssh','reconnect','upload'])

    def test_changed_on_fresh_connection(self):
        with self.assertRaisesRegex(client.Problem,'changed'):
            self.talk(rotate=True)
        self.assertFalse(self.srv.auth)

    def test_changed(self):
        with self.assertRaisesRegex(client.Problem,'changed'):
            self.talk(changed=True)
        self.assertFalse(self.srv.auth)

    def test_untrusted(self):
        with self.assertRaisesRegex(client.Problem,'cancel'):
            self.talk(confirm=False)
        self.assertFalse(self.srv.auth)

    def test_wrong(self):
        with self.assertRaises(paramiko.AuthenticationException):
            self.talk(secret='wrong')

    def test_transfer(self):
        pwd = "a'$(echo secret)"
        # Map only the loopback peer address for the LAN-only installation check.
        with patch.object(socket.socket,'getpeername',return_value=('192.168.1.1',22)):
            self.talk(action='install',admin=pwd,repeat=pwd)
        self.assertNotIn(pwd.encode(),self.srv.command)
        self.assertEqual(self.srv.req['admin'],pwd)
        self.assertNotIn('secret',self.srv.req)
        self.assertEqual(self.srv.req['sha'],client.bundle()['sha'])

    def test_dropped(self):
        with self.assertRaises((EOFError,OSError,client.Problem,paramiko.SSHException)):
            with patch.object(socket.socket,'getpeername',return_value=('192.168.1.1',22)):
                self.talk(action='install',drop=True)

    def test_unreachable(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            with self.assertRaises(OSError):
                client.run('connect',inputs(ssh=str(s.getsockname()[1])),None,lambda m:None)

    def test_fields(self):
        for key,val in [('user','a;exit'),('host','bad host'),('ssh','22;id'),('port','8006'),
                        ('cidr','0.0.0.0/0'),('port','443'),('admin',''),('repeat','b')]:
            with self.assertRaises(client.Problem):
                client.validate('install',inputs(**{key:val}))
        for pwd in ('x',' ', 'ą'*256):
            client.validate('install',inputs(admin=pwd,repeat=pwd))
        with self.assertRaises(client.Problem):
            client.validate('install',inputs(admin='a'*257,repeat='a'*257))

    def test_corruption(self):
        for ext in ('.tar.gz.sha256','.tar.gz'):
            f = self.path/(client.NAME+ext)
            original = f.read_bytes()
            f.write_bytes(original+b'!')
            with self.assertRaisesRegex(client.Problem,'digest'):
                client.bundle()
            f.write_bytes(original)

    def test_server_hash(self):
        with self.assertRaisesRegex(remote.Failure,'digest'):
            remote.unpack(self.path,b'bad',client.bundle()['sha'])

    def test_recovery(self):
        root = self.path/'root'
        root.mkdir()
        self.enterContext(patch.object(remote,'ROOT',root))
        for i in range(3):
            folder = self.path/str(i)
            folder.mkdir()
            data = client.bundle()
            tree = remote.unpack(folder,base64.b64decode(data['archive']),data['sha'])
            self.assertTrue((tree/'manage.sh').stat().st_mode & 0o100)
            if i == 2:
                (root/client.NAME/'manage.sh').write_text('foreign')
                with self.assertRaisesRegex(remote.Failure,'reserved'):
                    remote.keep(folder)
            else:
                remote.keep(folder)
                self.assertEqual(len(list(root.iterdir())),3)

    def test_cleanup_only_owned(self):
        root = self.path/'root'
        root.mkdir()
        self.enterContext(patch.object(remote,'ROOT',root))
        data = client.bundle()
        for name in ('first','second'):
            folder = self.path/name
            folder.mkdir()
            remote.unpack(folder,base64.b64decode(data['archive']),data['sha'])
            if name == 'first':
                remote.keep(folder)
                evidence = {p.name:remote.identity(p) for p in root.iterdir()}
        (root/client.NAME/'foreign').write_text('keep')
        evidence.pop(client.NAME+'.tar.gz')
        left = remote.cleanup_recovery(folder,evidence)
        self.assertCountEqual(left,[client.NAME,client.NAME+'.tar.gz'])
        self.assertEqual((root/client.NAME/'foreign').read_text(),'keep')
        self.assertFalse((root/(client.NAME+'.tar.gz.sha256')).exists())

    def simulate(self, current, action, failure=None):
        root = self.path/'root'
        state = self.path/'state'
        root.mkdir(exist_ok=True)
        state.mkdir(exist_ok=True)
        self.enterContext(patch.multiple(remote, STATE=state, ROOT=root))
        self.enterContext(patch('os.geteuid',return_value=0))
        self.enterContext(patch.object(remote,'inventory',side_effect=[current,'1.0.5']))
        self.enterContext(patch.object(remote,'panel',return_value={'fingerprint':'test'}))
        self.enterContext(patch('shutil.which',return_value='test'))
        self.enterContext(patch.dict('os.environ',{}))
        real = Path.is_dir
        self.enterContext(patch.object(Path,'is_dir',lambda p: str(p)=='/etc/pve' or real(p)))
        self.calls = []
        def fake(*cmd,**kw):
            self.calls.append(cmd)
            if failure and failure in cmd:
                raise remote.Failure(kw['error'])
            if 'uninstall' in cmd:
                shutil.rmtree(state)
            return 'pve-manager/9.3.1'
        self.enterContext(patch.object(remote,'command',side_effect=fake))
        self.bak = self.enterContext(patch.object(remote,'backup'))
        return remote.execute(dict(action=action,ip='192.168.1.1',source='192.168.1.2',
                                   **inputs(),**client.bundle()))

    def test_simulated_lifecycle(self):
        self.assertEqual(self.simulate('empty','install')['version'],'1.0.5')
        self.assertIn(('./manage.sh','install','--clean-host','192.168.1.1','8443','192.168.1.0/24'), self.calls)
        self.assertEqual(self.simulate('1.0.5','remove')['retained'],[])
        self.assertNotIn(('./manage.sh','check'),self.calls)
        self.assertEqual(list((self.path/'root').iterdir()),[])
        self.simulate('empty','install')

    def test_no_overwrite(self):
        with self.assertRaisesRegex(remote.Failure,'exists'):
            self.simulate('1.0.4','install')
        with self.assertRaisesRegex(remote.Failure,'upgrade'):
            self.simulate('1.0.5','update')

    def test_power(self):
        for op in ('remove','update'):
            with self.assertRaisesRegex(remote.Failure,'power'):
                self.simulate('1.0.4',op,'preflight')
            self.assertFalse(any(c[0]=='./manage.sh' for c in self.calls))

    def test_conflict(self):
        with self.assertRaisesRegex(remote.Failure,'conflict'):
            self.simulate('empty','install','check')
        self.assertFalse(list((self.path/'root').iterdir()))

    def test_failed_update(self):
        with self.assertRaisesRegex(remote.Failure,'update'):
            self.simulate('1.0.4','update','update')
        self.bak.assert_called_once()
        self.assertFalse(list((self.path/'root').iterdir()))

    def test_backup(self):
        import tarfile
        base = self.path/'server'
        base.mkdir()
        for name in ('etc/pnc','etc/nut','opt/pnc','var/lib/pnc'):
            folder = base/name
            folder.mkdir(parents=True)
            (folder/'sample').write_bytes(b'data')
        (base/'etc/pnc/admin').write_bytes(b'hash')
        code = Path(remote.__file__).read_text().replace("Path('/", "Path('"+str(base)+"/").replace(
            "'etc/pnc/admin' in",repr(str(base/'etc/pnc/admin').lstrip('/'))+' in')
        space = {'__name__':'isolated_test'}
        exec(compile(code,'remote.py','exec'),space)
        for _ in range(2):
            space['backup']()
            out = base/'var/lib/pnc/before-1.0.5.tar.gz'
            self.assertEqual(out.stat().st_mode & 0o777,0o600)
            with tarfile.open(out) as tar:
                self.assertEqual(sum(n.endswith('/sample') for n in tar.getnames()),4)
                self.assertFalse(any(n.endswith('.tar.gz') for n in tar.getnames()))
