import hashlib
import http.server
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import lan


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ProxmoxNUTControl")

    def log_message(self, *args):
        pass


class HTTPSIdentity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cert = self.root / "server.crt"
        self.key = self.root / "server.key"
        self.enterContext(patch.object(lan, "ROOT", self.root))
        self.enterContext(patch.object(lan, "check", side_effect=lan.validate))
        # Keep the real OpenSSL and install commands, omit only the system group.
        run = subprocess.run

        def local(command, **kw):
            if command[0] == "install":
                command = command[:1] + command[3:]
            return run(command, **kw)

        self.enterContext(patch.object(lan.subprocess, "run", side_effect=local))
        self.config = ("10.0.0.1", "8443", "10.0.0.2/32")
        lan.configure(*self.config)

    def test_preserve_and_renew(self):
        first = self.cert.read_bytes()
        lan.configure("10.0.0.1", "9443", "10.0.0.3/32")
        self.assertEqual(first, self.cert.read_bytes())
        self.assertFalse((self.root / "ca.crt").exists())
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o640)
        lan.configure(*self.config, "--renew")
        self.assertNotEqual(first, self.cert.read_bytes())

    def test_leaf_fingerprint(self):
        der = ssl.PEM_cert_to_DER_cert(self.cert.read_text())
        fingerprint = hashlib.sha256(der).digest().hex(":").upper()
        result = subprocess.check_output(
            [
                sys.executable,
                "-c",
                f"import lan; lan.ROOT=lan.Path({str(self.root)!r}); lan.fingerprint()",
            ],
            text=True,
        )
        self.assertIn(fingerprint, result)

    def test_custom_and_mismatch(self):
        folder = self.root / "external"
        folder.mkdir()
        lan.identity(folder, "10.0.0.1")
        cert, key = folder / "server.crt", folder / "server.key"
        old = self.cert.read_bytes()
        with self.assertRaises(ssl.SSLError):
            lan.configure(*self.config, "--tls", str(cert), str(self.key))
        self.assertEqual(old, self.cert.read_bytes())
        lan.configure(*self.config, "--tls", str(cert), str(key))
        lan.configure(*self.config)
        self.assertEqual(self.cert.read_bytes(), cert.read_bytes())
        with self.assertRaises(subprocess.CalledProcessError):
            lan.configure("10.0.0.9", *self.config[1:])
        self.assertEqual(self.cert.read_bytes(), cert.read_bytes())
        self.assertEqual(lan.settings()["PNC_IP"], "10.0.0.1")

    def test_probe(self):
        lan.identity(self.root, "127.0.0.1")
        with http.server.HTTPServer(("127.0.0.1", 0), Handler) as srv:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(self.cert, self.key)
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
            (self.root / "lan.env").write_text(
                f"PNC_IP=127.0.0.1\nPNC_PORT={srv.server_port}\n"
            )
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                lan.probe()
                lan.identity(self.root, "127.0.0.1")
                with self.assertRaises(ssl.SSLError):
                    lan.probe()
            finally:
                srv.shutdown()
                thread.join()
