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
            if command[0] == "systemctl":
                return subprocess.CompletedProcess(command, 0)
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

    def files(self):
        return [(self.root / name).read_bytes() for name in lan.FILES]

    def set_group(self):
        import os
        from types import SimpleNamespace

        self.enterContext(
            patch("lan.grp.getgrnam", return_value=SimpleNamespace(gr_gid=os.getgid()))
        )

    def test_calendar_decade(self):
        import datetime as dt

        start = subprocess.check_output(
            ["openssl", "x509", "-in", self.cert, "-noout", "-startdate"], text=True
        )
        start = dt.datetime.fromtimestamp(
            ssl.cert_time_to_seconds(start.split("=")[1].strip()), dt.timezone.utc
        )
        end = dt.datetime.fromtimestamp(lan.expiry(), dt.timezone.utc)
        self.assertEqual(
            end, start + dt.timedelta(days=lan.ten_year_days(start.date()))
        )
        self.assertEqual(end.year, start.year + 10)
        leap = dt.date(2024, 2, 29)
        self.assertEqual(
            leap + dt.timedelta(days=lan.ten_year_days(leap)), dt.date(2034, 2, 28)
        )
        self.assertIn(
            b"CA:FALSE",
            subprocess.check_output(
                ["openssl", "x509", "-in", self.cert, "-text", "-noout"]
            ),
        )

    def test_legacy_boundary_and_idempotence(self):
        self.set_group()
        env = self.root / "lan.env"
        env.write_text(env.read_text().split("PNC_CERT_SHA256")[0])
        before = self.files()
        end = lan.expiry()
        with patch("lan.restart_web") as restart, patch("lan.wait_web") as probe:
            with patch("lan.time.time", return_value=end - lan.WINDOW - 1):
                lan.rotate()
            self.assertEqual(before, self.files())
            restart.assert_not_called()
            with patch("lan.time.time", return_value=end - lan.WINDOW):
                lan.rotate()
            self.assertNotEqual(before[1], self.key.read_bytes())
            lan.rotate()
            restart.assert_called_once_with()
            probe.assert_called_once_with()
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o640)
        self.assertFalse((self.root / "tls.pending").exists())

    def test_expired_only_restarts_web(self):
        self.set_group()
        before = self.files()
        with patch("lan.expiry", return_value=0), patch("lan.wait_web"), patch(
            "lan.subprocess.run", wraps=lan.subprocess.run
        ) as calls:
            lan.rotate()
        self.assertEqual(
            [c.args[0] for c in calls.call_args_list if c.args[0][0] == "systemctl"],
            [["systemctl", "restart", "pnc-web.service"]],
        )
        self.assertNotEqual(before[0], self.cert.read_bytes())
        self.assertGreater(lan.expiry(), lan.time.time() + lan.WINDOW)

    def test_unmanaged_never_rotates(self):
        lan.identity(self.root, self.config[0])
        with patch("lan.expiry", return_value=0), patch("lan.restart_web") as restart:
            self.assertEqual(lan.diagnostics()["renewal"], "manual")
            before = self.files()
            lan.rotate()
            self.assertEqual(before, self.files())
            lan.configure(*self.config, "--tls", str(self.cert), str(self.key))
            before = self.files()
            lan.rotate()
            self.assertEqual(before, self.files())
            restart.assert_not_called()

    def test_invalid_candidate_never_installed(self):
        before = self.files()
        generate = lan.identity

        def wrong(d, address):
            generate(d, address)
            (d / "server.key").write_bytes(before[1])

        with patch("lan.identity", side_effect=wrong), patch(
            "lan.restart_web"
        ) as restart:
            with self.assertRaises(ssl.SSLError):
                lan.rotate(force=True)
            restart.assert_not_called()
        self.assertEqual(self.files(), before)

    def test_restart_and_probe_rollback(self):
        self.set_group()
        before = self.files()
        for boot, probe in (([OSError(), None], None), ([None, None], ssl.SSLError())):
            with patch("lan.restart_web", side_effect=boot) as restart, patch(
                "lan.wait_web", side_effect=probe
            ):
                with self.assertRaises(OSError):
                    lan.rotate(force=True)
                self.assertEqual(restart.call_count, 2)
            self.assertEqual(self.files(), before)
            self.assertFalse((self.root / "tls.pending").exists())

    def test_interrupted_replacement(self):
        self.set_group()
        before = self.files()
        replace = lan.replace_file

        def interrupt(path, *args):
            if path == self.key:
                raise KeyboardInterrupt()
            replace(path, *args)

        with patch("lan.replace_file", side_effect=interrupt), self.assertRaises(
            KeyboardInterrupt
        ):
            lan.rotate(force=True)
        self.assertNotEqual(self.files(), before)
        self.assertEqual((self.root / "tls.pending").stat().st_mode & 0o777, 0o600)
        self.assertTrue(lan.recover())
        self.assertFalse(lan.recover())
        self.assertEqual(self.files(), before)

    def test_restore_identity_only(self):
        self.set_group()
        lan.configure(*self.config, "--tls", str(self.cert), str(self.key))
        before = self.files()
        lan.backup()
        self.assertEqual((self.root / "tls.backup").stat().st_mode & 0o777, 0o600)
        lan.configure("10.0.0.1", "9443", "10.0.0.3/32", "--renew")
        self.key.unlink()
        with patch("lan.restart_web"), patch("lan.wait_web"):
            lan.rotate(restore=True)
        self.assertEqual(self.files()[:2], before[:2])
        self.assertEqual(lan.settings()["PNC_TLS"], "custom")
        self.assertEqual(lan.settings()["PNC_PORT"], "9443")
        self.assertEqual(lan.settings()["PNC_CLIENTS"], "10.0.0.3/32")

    def test_renewal_history(self):
        self.set_group()
        with patch("lan.restart_web"), patch("lan.wait_web"):
            lan.rotate(force=True)
            renewed = int(lan.settings()["PNC_RENEWED"])
            lan.backup()
            lan.configure("10.0.0.1", "9443", "10.0.0.3/32")
            self.assertEqual(int(lan.settings()["PNC_RENEWED"]), renewed)
            with patch("lan.wait_web", side_effect=OSError("secret")), self.assertRaises(OSError):
                lan.rotate(force=True)
            with patch("lan.expiry", return_value=0), patch(
                "lan.subprocess.check_output", side_effect=["active", "success"]
            ):
                info = lan.diagnostics()
                self.assertEqual(info["renewed"], renewed)
                self.assertGreater(info["failed_at"], 0)
                self.assertNotIn("secret", str(info))
            lan.rotate(restore=True)
            self.assertEqual(int(lan.settings()["PNC_RENEWED"]), renewed)
            self.assertFalse((self.root / "tls.error").exists())

    def test_diagnostics(self):
        for remaining, active, last, expected in [
            (31, "active", "success", "active"),
            (30, "active", "success", "due"),
            (-1, "active", "exit-code", "failed"),
            (2, "inactive", "success", "inactive"),
        ]:
            with patch("lan.expiry", return_value=remaining * 86400), patch(
                "lan.time.time", return_value=0
            ), patch("lan.subprocess.check_output", side_effect=[active, last]):
                self.assertEqual(
                    lan.diagnostics(), dict(expires=remaining * 86400, renewal=expected)
                )

    def test_expired_to_live_https(self):
        self.set_group()
        ip = "127.0.0.1"
        lan.identity(self.root, ip)
        expired = subprocess.check_output(
            ["openssl", "x509", "-in", self.cert, "-signkey", self.key, "-days", "0"]
        )
        self.cert.write_bytes(expired)
        self.assertLess(lan.expiry(), lan.time.time())
        with http.server.HTTPServer((ip, 0), Handler) as srv:
            (self.root / "lan.env").write_text(
                lan.environment(
                    ip, str(srv.server_port), ip + "/32", "generated", self.root
                )
            )

            def start():
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.load_cert_chain(self.cert, self.key)
                srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
                threading.Thread(target=srv.serve_forever, daemon=True).start()

            with patch("lan.validate", side_effect=lambda *args: args), patch(
                "lan.restart_web", side_effect=start
            ):
                try:
                    lan.rotate()
                    lan.probe()
                    self.assertNotEqual(expired, self.cert.read_bytes())
                finally:
                    if isinstance(srv.socket, ssl.SSLSocket):
                        srv.shutdown()

    def test_write_error_restores_pair(self):
        self.set_group()
        before = self.files()
        replace = lan.replace_file

        def fail(path, data, *args):
            if path == self.key and data != before[1]:
                raise OSError("simulated write error")
            replace(path, data, *args)

        with patch("lan.replace_file", side_effect=fail), patch(
            "lan.restart_web"
        ), self.assertRaises(OSError):
            lan.rotate(force=True)
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / "tls.pending").exists())
