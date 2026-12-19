import json
import secrets
import tempfile
import unittest

from control import Control, DEFAULT, render, validate


class QnapCompatibility(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.control = Control(directory.name)
        self.password = secrets.token_hex(3)
        self.config = {
            **DEFAULT,
            "name": "qnapups",
            "qnap_compat": True,
            "users": {"admin": self.password},
        }

    def test_secondary_only(self):
        users = render(self.config)["upsd.users"]
        self.assertEqual(
            users.splitlines(),
            ["[admin]", f" password = {self.password}", " upsmon secondary"],
        )

    def test_narrow_exception(self):
        for changes in [
            {"name": "other"},
            {"qnap_compat": False},
            {"qnap_compat": 1},
            {"qnap_compat": "true"},
            {"users": {}},
            {"users": {"admin": self.password[:-1]}},
            {"users": {"admin": self.password + "\n actions = FSD"}},
            {"users": {"admin": self.password, "nas": self.password}},
            {"users": {"admin": self.password, "Admin": secrets.token_hex(8)}},
        ]:
            with self.assertRaises(ValueError):
                validate({**self.config, **changes})

    def test_legacy_configs(self):
        legacy = {
            **DEFAULT,
            "name": "qnapups",
            "users": {"admin": secrets.token_hex(6)},
        }
        self.control.request("save", legacy)
        self.assertEqual(self.control.read(), legacy)
        with self.assertRaises(ValueError):
            validate({**legacy, "users": {"admin": self.password}})
        with self.assertRaises(ValueError):
            self.control.request("save", {**self.config, "users": {"admin": ""}})

    def test_save_preserve_disable_restore(self):
        self.control.request("save", self.config)
        self.control.request("save", {**self.config, "users": {"admin": ""}})
        self.assertEqual(self.control.read(), self.config)
        self.assertNotIn(self.password, json.dumps(self.control.status()))
        self.control.request("backup", {})
        self.control.request("save", {**self.config, "qnap_compat": False, "users": {}})
        self.assertNotIn("[admin]", (self.control.root / "upsd.users").read_text())
        self.control.request("restore", {})
        self.assertEqual(self.control.read(), self.config)
