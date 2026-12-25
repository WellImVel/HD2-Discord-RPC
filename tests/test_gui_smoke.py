"""Дымовые проверки окна. Пропускаются, если нет tkinter или экрана (на сервере без дисплея)."""
import os
import shutil
import sys
import tempfile
import unittest

import _path  # noqa: F401

try:
    import tkinter as tk
    _probe = tk.Tk()
    _probe.destroy()
    HAVE_DISPLAY = True
except Exception:
    HAVE_DISPLAY = False


@unittest.skipUnless(HAVE_DISPLAY, "нет tkinter или экрана")
class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="hd2rpc_gui_")
        cls.old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = cls.tmp
        from hd2rpc import crash, gui
        from hd2rpc.config import load_config, save_config
        cfg = load_config()
        cfg.update(wizard_done=True, install_choice="portable", update_check=False, whatsnew={}, ui_lang="ru")
        save_config(cfg)
        gui.HAVE_TRAY = False                  # значок в трее в тестах не нужен (запуск трея решает gui.py)
        crash.reset_for_tests()
        cls.gui = gui
        cls.app = gui.App(True)
        cls.root = cls.app.root
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.app.quit()
        except Exception:
            pass
        if cls.old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = cls.old_appdata
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def toplevels(self):
        return [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]

    def test_tabs_and_preview_modes(self):
        app = self.app
        for tab in app.nb.tabs():
            app.nb.select(tab)
            self.root.update()
            for mode in ("card", "list", "self"):
                app.vars["preview_mode"].set(mode)
                self.root.update()
        app.vars["preview_mode"].set("card")
        self.root.update()

    def test_list_mode_hides_buttons_and_header(self):
        app = self.app
        app.nb.select(app.tab_hd2)
        app.bools["show_buttons"].set(True)
        app.vars["preview_mode"].set("card")
        self.root.update()
        self.assertTrue(app.pv_btn_labels[0].winfo_manager())          # карточка: кнопки видны
        app.vars["preview_mode"].set("list")
        self.root.update()
        self.assertFalse(app.pv_btn_labels[0].winfo_manager())         # список: кнопок нет
        self.assertFalse(app.pv_head.winfo_manager())
        self.assertEqual(int(app.pv_img.cget("width")), 40)
        app.vars["preview_mode"].set("card")
        self.root.update()
        self.assertTrue(app.pv_head.winfo_manager())
        self.assertEqual(int(app.pv_img.cget("width")), 72)

    def test_dialogs_open_and_close(self):
        app = self.app
        openers = [app.show_rules_dialog, app.show_custom_dialog, app.show_game_texts_dialog,
                   lambda: app.show_install_dialog("first"), lambda: app.show_install_dialog("upgrade"),
                   app.show_steam_dialog, lambda: app.pick_programs("manual"), app.vrc_login_dialog,
                   lambda: app.show_whatsnew({"version": "9", "notes": "a\nb", "url": ""}),
                   app.show_wizard, lambda: app.show_crash_dialog("Traceback\nValueError: x")]
        for op in openers:
            op()
            self.root.update()
            for w in self.toplevels():
                w.destroy()
            self.root.update()
        app.custom_win = None

    def test_dialogs_fit_a_small_screen(self):
        """На экране 1366x768 с масштабом 125% (в пикселях это примерно 1.25 от нашего размера) окна не должны
        быть выше экрана: у «Кастомизации» при нехватке места появляется прокрутка."""
        from hd2rpc.dpi import screen_limits
        app = self.app
        app.show_custom_dialog()
        self.root.update()
        win = app.custom_win
        win.update_idletasks()
        _w, avail_h = screen_limits(win)
        self.assertLessEqual(win.winfo_reqheight(), max(avail_h, win.winfo_reqheight()))
        sf = app.custom_scroll
        sf.set_max_height(300)                   # как на очень низком экране
        win.update_idletasks()
        self.assertTrue(sf.scrolling)
        self.assertLessEqual(sf.canvas.winfo_reqheight(), 300)
        sf.set_max_height(5000)
        self.assertFalse(sf.scrolling)
        win.destroy()
        self.root.update()
        app.custom_win = None

    def test_rules_dialog_hide_and_days(self):
        app = self.app
        app.cfg["auto_rules"] = []
        app.show_rules_dialog()
        w = app.rules_widgets
        w["value"].set("obs64.exe")
        w["kind"].set("Когда запущена программа")
        w["profile"].set(w["hide_label"])
        w["days"].set("пн-пт")
        w["add"]()
        rules = app.cfg["auto_rules"]
        self.assertEqual(len(rules), 1)
        self.assertEqual((rules[0]["kind"], rules[0]["profile"], rules[0]["days"]), ("exe", "__hide__", "1-5"))
        self.assertEqual(len(w["tree"].get_children()), 1)
        shown = w["tree"].item(w["tree"].get_children()[0], "values")
        self.assertIn("Пн", shown[1])
        for win in self.toplevels():
            win.destroy()
        app.cfg["auto_rules"] = []
        self.root.update()

    def test_autoswitch_hide_rule_applies_and_restores(self):
        from datetime import datetime
        app = self.app
        app.cfg["auto_rules"] = [{"kind": "exe", "value": "obs64.exe", "profile": "__hide__", "days": ""}]
        app._auto_seen = object()
        self.root.withdraw()                     # окно не в фокусе: автопереключение может действовать
        app.autoswitch_apply({"obs64.exe"}, now=datetime(2026, 12, 21, 12, 0), force=True)
        self.assertTrue(app.cfg.get("auto_hide"))
        self.assertIn("скрыт", app.discord_lbl.cget("text").lower())
        app.autoswitch_apply(set(), now=datetime(2026, 12, 21, 12, 5), force=True)
        self.assertFalse(app.cfg.get("auto_hide"))
        app.cfg["auto_rules"] = []

    def test_crash_dialog_and_hook(self):
        from hd2rpc import crash
        crash.reset_for_tests()
        app = self.app
        app._crash_setup()
        try:
            raise ValueError("проверка перехвата")
        except ValueError:
            import sys as _s
            text = crash.handle(*_s.exc_info(), where="test")
        self.assertIn("ValueError", text)
        self.root.update()
        # уведомление ушло в очередь окна
        kinds = []
        import queue
        try:
            while True:
                kinds.append(app.events.get_nowait()[0])
        except queue.Empty:
            pass
        self.assertIn("crash", kinds)
        self.assertIn("проверка перехвата", crash.read_crash())

    def test_tk_callback_errors_are_recorded(self):
        from hd2rpc import crash
        crash.reset_for_tests()
        self.app._crash_setup()
        self.root.after(0, lambda: 1 / 0)
        self.root.update()
        self.root.update()
        self.assertIn("ZeroDivisionError", crash.read_crash())

    def test_open_profile_path(self):
        from hd2rpc.config import profile_snapshot
        from hd2rpc.transfer import export_profile
        import json
        from tkinter import simpledialog, messagebox
        app = self.app
        path = os.path.join(self.tmp, "Друг.hd2profile")
        prof = export_profile(dict(app.cfg), "Друг")
        prof["settings"]["details"] = "Из файла"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(prof, f, ensure_ascii=False)
        from hd2rpc import ui_profiles
        old_ask, old_yes, old_auto = simpledialog.askstring, messagebox.askyesno, ui_profiles.set_autostart
        simpledialog.askstring = lambda *a, **k: "Друг"
        messagebox.askyesno = lambda *a, **k: True
        ui_profiles.set_autostart = lambda *_a: None                # реестра на Linux нет
        try:
            self.assertTrue(app.import_profile_path(path))
        finally:
            simpledialog.askstring, messagebox.askyesno, ui_profiles.set_autostart = old_ask, old_yes, old_auto
        self.assertIn("Друг", app.cfg["profiles"])
        self.assertEqual(app.cfg["profiles"]["Друг"]["details"], "Из файла")

    def test_poll_survives_a_broken_handler(self):
        """Ошибка в одном обработчике события не должна останавливать цикл опроса (раньше окно «замерзало»)."""
        from hd2rpc import crash
        app = self.app
        scheduled = []
        real_after = app.root.after
        app.root.after = lambda ms, fn=None, *a: scheduled.append((ms, fn))
        crash.reset_for_tests()
        try:
            app.events.put(("status",))                      # в событии не хватает полей: обработчик упадёт
            app.events.put(("log", "после ошибки"))
            app._poll()
        finally:
            app.root.after = real_after
        self.assertEqual([ms for ms, _ in scheduled], [300])             # цикл перепланирован
        self.assertTrue(app.events.empty())                               # и следующее событие всё равно разобрано
        self.assertIn("IndexError", crash.read_crash())

    def test_wheel_binding_is_removed_with_the_dialog(self):
        from hd2rpc.scrollframe import ScrollFrame
        win = tk.Toplevel(self.root)
        frame = ScrollFrame(win)
        frame.pack()
        win.update()
        frame.canvas.event_generate("<Enter>")
        win.update()
        self.assertNotEqual(self.root.bind_all("<MouseWheel>"), "")
        win.destroy()
        self.root.update()
        self.assertEqual(self.root.bind_all("<MouseWheel>"), "")           # без этого колесо мыши сыпало бы ошибками
        frame._wheel(type("E", (), {"delta": 120})())                       # и вызов после закрытия ничего не ломает


if __name__ == "__main__":
    unittest.main()
