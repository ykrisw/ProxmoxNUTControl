"""Isolated tests. Set DISPLAY for the Tk page checks."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import io
import tarfile

import remote


class Wizard(unittest.TestCase):
    def test_cidr(self):
        def suggest(address='172.20.6.10', peer='172.20.7.34', lengths=(23,)):
            info=[dict(addr_info=[dict(family='inet',local=address,prefixlen=n) for n in lengths])]
            with patch.object(remote,'command',return_value=json.dumps(info)), patch.dict(
                    os.environ, SSH_CONNECTION=f'{peer} 1234 {address} 22'):
                return remote.suggest(address,peer)
        self.assertEqual(suggest(),'172.20.6.0/23')
        self.assertFalse(suggest(peer='172.20.8.10'))
        self.assertFalse(suggest(lengths=(20,23)))
        self.assertFalse(suggest(lengths=()))
        self.assertFalse(suggest('203.0.113.4','203.0.113.1',(24,)))
        self.assertEqual(suggest('10.50.1.5','10.50.1.6',(28,)),'10.50.1.0/28')

    def test_wrong_peer(self):
        with patch.dict(os.environ,SSH_CONNECTION='10.0.0.3 22 10.0.0.1 22'):
            self.assertFalse(remote.suggest('10.0.0.1','10.0.0.2'))

    def test_versions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(remote,APP=Path(tmp),STATE=Path(tmp)):
            (remote.STATE/'owned').touch()
            page=remote.APP/'templates/index.html'
            page.parent.mkdir()
            with tarfile.open(next(Path('dist').glob('*.tar.gz'))) as pack:
                page.write_bytes(pack.extractfile(remote.NAME+'/templates/index.html').read())
            self.assertEqual(remote.inventory(),'1.0.5')
            self.assertFalse(remote.upgrade_available(remote.inventory()))
            self.assertFalse(remote.upgrade_available('1.0.6'))
            self.assertTrue(remote.upgrade_available('1.0.4'))
            page.write_text('<title>ProxmoxNUTControl 1.0.5</title>')
            self.assertFalse(remote.upgrade_available(remote.inventory()))

    def test_previous_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            root=base/'root'
            new=base/'new'
            root.mkdir()
            new.mkdir()
            old=io.BytesIO()
            with tarfile.open(fileobj=old,mode='w:gz') as pack:
                info=tarfile.TarInfo(remote.NAME+'/manage.sh')
                info.size=3
                pack.addfile(info,io.BytesIO(b'old'))
            blob=old.getvalue()
            sha=hashlib.sha256(blob).hexdigest()
            remote.unpack(root,blob,sha)
            ledger=base/'ledger'
            ledger.write_text(json.dumps({p.name:remote.identity(p) for p in root.iterdir()}))
            f=next(Path('dist').glob('*.tar.gz')).read_bytes()
            tree=remote.unpack(new,f,hashlib.sha256(f).hexdigest())
            with patch.multiple(remote,ROOT=root,PREVIOUS_PACKAGE=sha):
                before=remote.files(root)
                previous=remote.previous_files(new,ledger)
                args=(new,tree,['update'],None,'update',previous,ledger)
                with patch.object(remote,'command',side_effect=remote.Failure('rollback')):
                    with self.assertRaises(remote.Failure):
                        remote.deploy(*args)
                self.assertEqual(before,remote.files(root))
                oldfile=root/remote.NAME/'manage.sh'
                oldfile.write_text('external')
                with self.assertRaisesRegex(remote.Failure,'reserved'):
                    remote.previous_files(new,ledger)
                oldfile.write_text('old')
                with patch.object(remote,'command'):
                    remote.deploy(*args)
                self.assertEqual((root/(remote.NAME+'.tar.gz')).read_bytes(),f)
                self.assertEqual(json.loads(ledger.read_text()),{p.name:remote.identity(p) for p in root.iterdir()})


@unittest.skipUnless(os.environ.get('DISPLAY'),'needs a display')
class Screens(unittest.TestCase):
    def setUp(self):
        import tkinter
        import gui
        self.root=tkinter.Tk()
        self.addCleanup(self.root.destroy)
        self.w=gui.Window(self.root)

    def widgets(self):
        def children(widget):
            for kid in widget.winfo_children():
                yield kid
                yield from children(kid)
        self.root.update_idletasks()
        return list(children(self.root))

    def labels(self):
        return {w.cget('text'):w for w in self.widgets() if w.winfo_class()=='Label'}

    def test_forms(self):
        w=self.w
        self.assertEqual(sum(i.winfo_class()=='Entry' for i in self.widgets()),3)
        self.assertNotIn('Port SSH',self.labels())
        w.toggle('advanced')
        self.assertIn('Port SSH',self.labels())
        self.assertNotIn('Wybierz plik klucza', self.labels())
        w.toggle('keymode')
        self.assertIn('Wybierz plik klucza',self.labels())
        w.action='check'
        w.complete(dict(version='empty',cidr='10.0.0.0/23'))
        self.assertFalse(w.advanced)
        self.assertIn('Hasło do panelu',self.labels())
        w.complete(dict(version='empty',cidr=''))
        self.assertTrue(w.advanced)
        self.assertIn('Port HTTPS',self.labels())

    def test_buttons(self):
        w=self.w
        w.action='check'
        for v,available in [('1.0.4',True),('1.0.5',True),('1.0.5',False),('1.0.6',False)]:
            w.complete(dict(version=v,upgrade=available,url='https://10.0.0.1:8443/'))
            labels=self.labels()
            buttons=[labels[k] for k in ['Aktualizuj','Odinstaluj','Otwórz panel','Zakończ']]
            self.assertLessEqual(max(b.winfo_width() for b in buttons)-min(b.winfo_width() for b in buttons),1)
            self.assertEqual(str(buttons[0]['state'])=='normal',available)
            self.assertNotIn('Hasło do panelu',labels)
        w.toggle('en')
        w.toggle('light')
        self.assertIn('Finish',self.labels())

    def test_session(self):
        w=self.w
        w.values['secret'].set('test')
        w.action='check'
        w.complete(dict(version='1.0.4',upgrade=True))
        self.assertEqual(w.values['secret'].get(),'test')
        w.busy=True
        w.start('update')
        self.assertEqual(w.action,'check')
        w.action='remove'
        w.complete(dict(version='removed',retained=['edited']))
        self.assertIn('/root/edited',self.labels())
        self.assertNotIn('Deinstalacja zakończona',self.labels())
        self.assertFalse(w.values['secret'].get())
