import os
import tempfile
import unittest

import _path  # noqa: F401
from hd2rpc import config as C


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.tmp

    def test_roundtrip_and_defaults(self):
        cfg = C.load_config()
        self.assertEqual(cfg["party_interval"], 8)
        cfg["details"] = "Hello"
        C.save_config(cfg)
        self.assertEqual(C.load_config()["details"], "Hello")

    def test_wrong_type_ignored(self):
        with open(C.config_path(), "w", encoding="utf-8") as f:
            f.write('{"party_interval": "abc", "details": "ok"}')
        cfg = C.load_config()
        self.assertEqual(cfg["party_interval"], 8)
        self.assertEqual(cfg["details"], "ok")

    def test_broken_file(self):
        with open(C.config_path(), "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(C.load_config()["party_interval"], 8)

    def test_autostart_points_to_entry_script(self):
        import sys
        old = sys.argv[0]
        sys.argv[0] = "hd2_rpc.py"
        try:
            self.assertIn("hd2_rpc.py", C.launch_command())
        finally:
            sys.argv[0] = old

    def test_profiles(self):
        cfg = C.load_config()
        C.ensure_profiles(cfg)
        self.assertEqual(len(cfg["profiles"]), 2)
        quiet = [n for n in cfg["profiles"] if n != cfg["active_profile"]][0]
        new = C.apply_profile(cfg, quiet)
        self.assertFalse(new["show_buttons"])
        self.assertEqual(new["active_profile"], quiet)
        self.assertEqual(new["client_id"], cfg["client_id"])     # общие настройки не меняются


if __name__ == "__main__":
    unittest.main()
