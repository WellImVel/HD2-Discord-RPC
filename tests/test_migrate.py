import json
import os
import tempfile
import unittest

import _path  # noqa: F401
from hd2rpc import config as C


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.tmp

    def write(self, data):
        with open(C.config_path(), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_legacy_keys_renamed_in_step_one(self):
        data = C.migrate({"button_label": "Сайт", "button_url": "https://x", "show_button": False})
        self.assertEqual((data["b1_label"], data["b1_url"], data["show_buttons"]), ("Сайт", "https://x", False))
        self.assertEqual(data["schema"], C.SCHEMA_VERSION)

    def test_new_key_not_overwritten_by_legacy(self):
        data = C.migrate({"button_label": "старое", "b1_label": "новое"})
        self.assertEqual(data["b1_label"], "новое")

    def test_rules_get_days(self):
        data = C.migrate({"schema": 1, "auto_rules": [{"kind": "exe", "value": "a.exe", "profile": "P"}, "мусор"]})
        self.assertEqual(data["auto_rules"], [{"kind": "exe", "value": "a.exe", "profile": "P", "days": ""}])

    def test_current_schema_untouched(self):
        rules = [{"kind": "time", "value": "10:00-11:00", "profile": "P", "days": "1-5"}]
        self.assertEqual(C.migrate({"schema": C.SCHEMA_VERSION, "auto_rules": rules})["auto_rules"], rules)

    def test_newer_file_keeps_its_schema_and_known_keys(self):
        data = C.migrate({"schema": 99, "details": "ok"})
        self.assertEqual(data["schema"], 99)
        self.assertEqual(data["details"], "ok")

    def test_garbage_schema(self):
        self.assertEqual(C.migrate({"schema": "abc"})["schema"], C.SCHEMA_VERSION)

    def test_migrate_does_not_mutate_input(self):
        src = {"button_label": "x"}
        C.migrate(src)
        self.assertNotIn("b1_label", src)

    def test_load_old_file_and_resave(self):
        self.write({"button_label": "Старая", "details": "d"})
        cfg = C.load_config()
        self.assertEqual(cfg["b1_label"], "Старая")
        self.assertEqual(cfg["schema"], C.SCHEMA_VERSION)
        C.save_config(cfg)
        with open(C.config_path(), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["schema"], C.SCHEMA_VERSION)

    def test_schema_not_part_of_profiles(self):
        self.assertNotIn("schema", C.PROFILE_KEYS)
        self.assertNotIn("auto_hide", C.PROFILE_KEYS)
        self.assertNotIn("preview_mode", C.PROFILE_KEYS)

    def test_save_is_atomic_no_tmp_left(self):
        C.save_config(C.load_config())
        self.assertFalse(os.path.exists(C.config_path() + ".tmp"))

    def test_interrupted_save_keeps_old_file(self):
        cfg = C.load_config()
        cfg["details"] = "первое"
        C.save_config(cfg)
        bad = dict(cfg, details=object())                   # json.dump упадёт посередине
        with self.assertRaises(TypeError):
            C.save_config(bad)
        self.assertEqual(C.load_config()["details"], "первое")


if __name__ == "__main__":
    unittest.main()
