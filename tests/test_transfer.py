import json
import os
import tempfile
import unittest

import _path  # noqa: F401
from hd2rpc import config
from hd2rpc.transfer import export_profile, load_profile_file, log_report, parse_profile


class TransferTests(unittest.TestCase):
    def cfg(self):
        c = dict(config.DEFAULTS)
        c["client_id"] = "1581822258211594332"
        c["active_profile"] = "Основной"
        c["details"] = "Привет"
        c["profiles"] = {"Основной": {}}
        return c

    def test_roundtrip(self):
        data = export_profile(self.cfg())
        self.assertEqual(data["format"], "hd2rpc-profile")
        self.assertNotIn("profiles", data["settings"])
        self.assertNotIn("client_id", data["settings"])
        self.assertEqual(data["client_id"], "1581822258211594332")
        p = parse_profile(json.loads(json.dumps(data)))
        self.assertEqual(p["settings"]["details"], "Привет")
        self.assertEqual(p["name"], "Основной")

    def test_only_known_keys_with_right_types(self):
        data = {"format": "hd2rpc-profile", "name": "x\x00y", "client_id": "abc",
                "settings": {"details": 5, "show_timer": "yes", "party_interval": True, "evil": 1,
                             "state": "ok", "profiles": {"a": 1}, "update_url": "http://x", "theme": "gold"}}
        p = parse_profile(data)
        self.assertEqual(p["settings"], {"state": "ok"})                   # неверные типы и чужие ключи отброшены
        self.assertEqual(p["name"], "xy")
        self.assertEqual(p["client_id"], "")

    def test_not_a_profile(self):
        for bad in ({}, [], "x", {"format": "other", "settings": {}}, {"format": "hd2rpc-profile"}):
            with self.assertRaises(ValueError):
                parse_profile(bad)

    def test_file_errors(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "a.json")
        open(path, "w").write("not json")
        with self.assertRaises(ValueError):
            load_profile_file(path)
        json.dump(export_profile(self.cfg()), open(path, "w", encoding="utf-8"), ensure_ascii=False)
        self.assertEqual(load_profile_file(path)["settings"]["details"], "Привет")

    def test_log_report_hides_profiles_and_secrets(self):
        c = self.cfg()
        c["vrc_token"] = "SECRET"
        text = log_report(c, "12:00 line\n")
        self.assertIn("12:00 line", text)
        self.assertIn("1581822258211594332", text)
        self.assertNotIn("SECRET", text)
        self.assertNotIn('"profiles"', text)


if __name__ == "__main__":
    unittest.main()
