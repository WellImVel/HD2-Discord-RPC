import unittest
from datetime import datetime

import _path  # noqa: F401
from hd2rpc import autoswitch as a
from hd2rpc import config
from hd2rpc.presence import game_texts, presence_args


class RangeTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(a.parse_range("22:00-06:30"), (1320, 390))
        self.assertEqual(a.parse_range(" 9:05 – 18:00 "), (545, 1080))
        for bad in ("", "25:00-06:00", "10:61-11:00", "abc", "10:00", None):
            self.assertIsNone(a.parse_range(bad))

    def test_in_range(self):
        night = a.parse_range("22:00-06:00")
        self.assertTrue(a.in_range(23 * 60, night))
        self.assertTrue(a.in_range(2 * 60, night))
        self.assertFalse(a.in_range(12 * 60, night))
        self.assertFalse(a.in_range(6 * 60, night))          # конец не входит
        self.assertTrue(a.in_range(22 * 60, night))          # начало входит
        day = a.parse_range("09:00-18:00")
        self.assertTrue(a.in_range(10 * 60, day))
        self.assertFalse(a.in_range(18 * 60, day))
        self.assertFalse(a.in_range(5, a.parse_range("10:00-10:00")))   # пустой промежуток


class MatchTests(unittest.TestCase):
    profiles = {"Основной": {}, "Тихий": {}, "Ночь": {}}

    def rules(self):
        return [{"kind": "exe", "value": "Game", "profile": "Тихий"},
                {"kind": "time", "value": "22:00-06:00", "profile": "Ночь"},
                {"kind": "time", "value": "bad", "profile": "Ночь"},
                {"kind": "time", "value": "10:00-11:00", "profile": "Нет такого"},
                "мусор"]

    def test_clean(self):
        cleaned = a.clean_rules(self.rules())
        self.assertEqual([r["kind"] for r in cleaned], ["exe", "time", "time"])
        self.assertEqual(cleaned[0]["value"], "game.exe")           # .exe дописывается, регистр убирается
        self.assertEqual(a.clean_rules("не список"), [])

    def test_first_rule_wins(self):
        night = datetime(2026, 12, 20, 23, 30)
        self.assertEqual(a.match_rule(self.rules(), night, {"game.exe"}, self.profiles), "Тихий")
        self.assertEqual(a.match_rule(self.rules(), night, set(), self.profiles), "Ночь")
        self.assertIsNone(a.match_rule(self.rules(), datetime(2026, 12, 20, 12, 0), set(), self.profiles))

    def test_missing_profile_is_skipped(self):
        r = [{"kind": "time", "value": "10:00-11:00", "profile": "Нет такого"}]
        self.assertIsNone(a.match_rule(r, datetime(2026, 1, 1, 10, 30), set(), self.profiles))

    def test_needs_processes(self):
        self.assertTrue(a.needs_processes(self.rules()))
        self.assertFalse(a.needs_processes([{"kind": "time", "value": "10:00-11:00", "profile": "x"}]))

    def test_exe_path_is_reduced_to_name(self):
        self.assertEqual(a.normalize_exe(r"C:\Games\Elden Ring\eldenring.exe"), "eldenring.exe")

    def test_running_names_runs(self):
        self.assertIsInstance(a.running_names(), set)


class GameTextTests(unittest.TestCase):
    def cfg(self):
        c = dict(config.DEFAULTS)
        c["other_details"], c["other_state"] = "Играет: {game}", "Где-то"
        c["other_game_texts"] = {"elden ring": {"name": "Elden Ring", "details": "Бьёт Малению",
                                                "state": "", "large_image": "er", "large_text": "ER"}}
        return c

    def test_own_texts_win_and_empty_fall_back(self):
        args = presence_args(self.cfg(), "other_", 1, {"game": "ELDEN RING", "cover": "https://x/c.jpg"})
        self.assertEqual(args["details"], "Бьёт Малению")
        self.assertEqual(args["state"], "Где-то")                  # пустое поле берётся из общих настроек
        self.assertEqual(args["large_image"], "er")                # своя картинка главнее обложки
        self.assertEqual(args["name"], "ELDEN RING")

    def test_other_game_untouched(self):
        args = presence_args(self.cfg(), "other_", 1, {"game": "Hades", "cover": "https://x/h.jpg"})
        self.assertEqual(args["details"], "Играет: Hades")
        self.assertEqual(args["large_image"], "https://x/h.jpg")

    def test_game_texts_robust(self):
        self.assertEqual(game_texts({"other_game_texts": "x"}, "a"), {})
        self.assertEqual(game_texts({"other_game_texts": {"a": 5}}, "a"), {})
        self.assertEqual(game_texts({}, ""), {})

    def test_placeholder_in_own_text(self):
        c = self.cfg()
        c["other_game_texts"]["hades"] = {"details": "Бежит из {game}"}
        self.assertEqual(presence_args(c, "other_", 1, {"game": "Hades"})["details"], "Бежит из Hades")


if __name__ == "__main__":
    unittest.main()
