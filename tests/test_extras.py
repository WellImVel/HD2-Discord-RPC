"""Статистика, история миров, горячая клавиша, мини-режим и размер персонажа."""
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

from hd2rpc import hotkey, stats
from hd2rpc.config import PROFILE_KEYS, load_config, save_config


class TempData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"APPDATA": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


WORLD = {"world_id": "wrld_1", "world_name": "The Black Cat"}
NOON = 1_800_000_000.0


class StatsTest(TempData):
    def test_time_is_counted_between_two_samples_of_same_activity(self):
        s = stats.Stats()
        for t in (0, 3, 6):
            s.tick("Elden Ring", None, NOON + t)
        s.tick("VRChat", WORLD, NOON + 9)          # смена: переход никому не засчитывается
        s.tick("VRChat", WORLD, NOON + 12)
        totals = {r[0]: r[1:] for r in s.totals(NOON + 12)}
        self.assertEqual(totals["Elden Ring"], (6, 6, 6))
        self.assertEqual(totals["VRChat"], (3, 3, 3))
        self.assertEqual((s.worlds()[0]["seconds"], s.worlds()[0]["visits"]), (3, 1))

    def test_sleep_gap_is_ignored_and_data_survives_restart(self):
        s = stats.Stats()
        s.tick("Game", None, NOON)
        s.tick("Game", None, NOON + 3600)
        s.tick("Game", None, NOON + 3603)
        s.flush(NOON + 3603)
        self.assertEqual(stats.Stats().totals(NOON + 3603)[0][1], 3)

    def test_worlds_newest_first_and_revisit_counted(self):
        s = stats.Stats()
        other = {"world_id": "wrld_2", "world_name": ""}
        for i, w in enumerate((WORLD, other, WORLD)):
            s.tick("VRChat", w, NOON + i * 3)
        self.assertEqual([(w["id"], w["visits"]) for w in s.worlds()], [("wrld_1", 2), ("wrld_2", 1)])

    def test_week_and_old_days(self):
        s = stats.Stats()
        s.data = {"days": {stats.day_key(NOON - 10 * 86400): {"A": 100.0}, stats.day_key(NOON): {"A": 5.0}},
                  "worlds": []}
        self.assertEqual(s.totals(NOON)[0], ("A", 5.0, 5.0, 105.0))

    def test_broken_file_is_set_aside_and_bad_values_dropped(self):
        with open(stats.stats_path(), "w", encoding="utf-8") as f:
            f.write("{oops")
        self.assertEqual(stats.Stats().totals(), [])
        self.assertTrue(os.path.exists(stats.stats_path() + ".bad"))
        with open(stats.stats_path(), "w", encoding="utf-8") as f:
            json.dump({"days": {"2026-01-01": {"A": "x", "B": -5}}, "worlds": [1, {"id": "evil/../x"}]}, f)
        s = stats.Stats()
        self.assertEqual((s.totals(), s.worlds()), ([], []))

    def test_clear(self):
        s = stats.Stats()
        s.tick("A", None, NOON)
        s.tick("A", None, NOON + 3)
        s.clear()
        self.assertEqual(stats.Stats().totals(), [])


class FakeUser32:
    def __init__(self, ok=True):
        self.ok, self.registered, self.quit = ok, [], threading.Event()
        self.pressed = False

    def PeekMessageW(self, *a):
        return 0

    def RegisterHotKey(self, _wnd, _id, mods, vk):
        self.registered.append((mods, vk))
        return self.ok

    def GetMessageW(self, msg, *a):
        if not self.pressed:
            self.pressed = True
            msg._obj.message = hotkey.WM_HOTKEY
            return 1
        self.quit.wait(5)
        return 0

    def PostThreadMessageW(self, *a):
        self.quit.set()

    def UnregisterHotKey(self, *a):
        pass


class FakeKernel32:
    def GetCurrentThreadId(self):
        return 1


class HotKeyTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(hotkey.parse("Ctrl+Alt+H"), (3, ord("H")))
        self.assertEqual(hotkey.parse("F8"), (0, 0x77))
        for bad in ("", "H", "Shift+H", "Ctrl+", "Ctrl+Й", "Ctrl+F13", "Hyper+H"):
            self.assertIsNone(hotkey.parse(bad), bad)
        for choice in hotkey.CHOICES:
            self.assertIsNotNone(hotkey.parse(choice))

    def test_register_press_and_stop(self):
        pressed, api = threading.Event(), FakeUser32()
        key = hotkey.HotKey(pressed.set, api, FakeKernel32())
        self.assertTrue(key.set("Ctrl+Alt+H"))
        self.assertTrue(pressed.wait(2))
        self.assertEqual(api.registered, [(3 | hotkey.MOD_NOREPEAT, ord("H"))])
        key.stop()
        self.assertTrue(api.quit.is_set())

    def test_busy_combination(self):
        key = hotkey.HotKey(lambda: None, FakeUser32(ok=False), FakeKernel32())
        self.assertFalse(key.set("Ctrl+Alt+H"))


class ProgramSettingsTest(TempData):
    def test_new_settings_are_not_part_of_profiles(self):
        for k in ("char_size", "mini_mode", "hotkey", "stats_enabled"):
            self.assertNotIn(k, PROFILE_KEYS)


class WindowTest(TempData):
    def setUp(self):
        super().setUp()
        import tkinter as tk
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("нет экрана")
        from hd2rpc import gui
        cfg = load_config()
        cfg.update(wizard_done=True, install_choice="portable", update_check=False)
        save_config(cfg)
        self.patches = [mock.patch.object(gui, "HAVE_TRAY", False), mock.patch.object(gui.Worker, "start")]
        for p in self.patches:
            p.start()
        self.app = gui.App(True)

    def tearDown(self):
        self.app.root.destroy()
        for p in self.patches:
            p.stop()
        super().tearDown()

    def test_mini_mode_and_back(self):
        app = self.app
        app.root.deiconify()
        app.root.update()
        full = app.root.winfo_reqheight()
        app.toggle_mini()
        app.root.update()
        self.assertTrue(load_config()["mini_mode"])
        self.assertFalse(app.main.winfo_ismapped())
        self.assertTrue(app.mini.winfo_ismapped())
        self.assertLess(app.root.winfo_reqheight(), full / 3)
        self.assertEqual(app.mini_profile.get(), app.profile_box.get())
        app.toggle_hidden()
        self.assertEqual(app.mini_hide_btn.cget("text"), app.hide_btn.cget("text"))
        app.toggle_mini()
        app.root.update()
        self.assertTrue(app.main.winfo_ismapped())

    def test_stats_window_and_hotkey_event(self):
        app = self.app
        app.worker.stats.tick("A", WORLD)
        app.show_stats_dialog()
        app.root.update()
        self.assertEqual(app.stats_worlds.get_children(), ("wrld_1",))
        app.stats_win.destroy()
        app._handle_event(("hotkey",))
        self.assertTrue(app.cfg["status_hidden"])

    def test_typed_hotkey_is_saved(self):
        from hd2rpc import ui_profiles
        patcher = mock.patch.object(ui_profiles, "set_autostart")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app.hotkey_box.set("Ctrl+Alt+J")
        self.assertTrue(self.app.save())
        self.assertEqual(load_config()["hotkey"], "Ctrl+Alt+J")


if __name__ == "__main__":
    unittest.main()
