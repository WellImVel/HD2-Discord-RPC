"""Закрытие и выход, значок в трее, главный цикл."""
from .uicommon import *  # noqa: F401,F403


class LifecycleMixin:
    """Подмешивается в App (gui.py)."""

    def on_close(self) -> None:
        if self.tray is not None:
            self.root.withdraw()
        else:
            self.quit()

    def show(self) -> None:
        # Windows показывает окно раньше, чем Tk его нарисует: до отрисовки держим его прозрачным
        veil = sys.platform == "win32" and self.root.state() == "withdrawn"
        if veil:
            self.root.attributes("-alpha", 0.0)
        try:
            self.root.deiconify()
            if veil:
                self.root.update()
        finally:
            if veil:
                self.root.attributes("-alpha", 1.0)
        self.root.lift()
        self.root.focus_force()

    def quit(self) -> None:
        self.worker.stop_event.set()
        try:
            self.hotkey.stop()
        except Exception:
            pass
        try:
            self.worker.stats.flush()
        except Exception:
            pass
        try:
            self.worker.detector.close()
        except Exception:
            pass
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.root.destroy()

    # ----- трей -----
    def _start_tray(self) -> None:
        try:
            def on_ui(fn, *args):
                return lambda *_: self.root.after(0, lambda: fn(*args))

            def profile_items():
                for name in list(self.cfg.get("profiles", {})):
                    yield pystray.MenuItem(
                        name, on_ui(self.switch_profile, name), radio=True,
                        checked=lambda item, n=name: self.cfg.get("active_profile") == n)

            def toggle(label, key):
                return pystray.MenuItem(label, on_ui(self.toggle_setting, key),
                                        checked=lambda item, k=key: bool(self.cfg.get(k)))

            menu = pystray.Menu(
                pystray.MenuItem(T("Открыть"), on_ui(self.show), default=True),
                pystray.MenuItem(T("Профиль"), pystray.Menu(profile_items)),
                toggle(T("Показывать время"), "show_timer"),
                toggle(T("Показывать кнопки"), "show_buttons"),
                toggle(T("Показывать группу"), "party_enabled"),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(T("Скрыть статус"), on_ui(self.toggle_hidden),
                                 checked=lambda item: bool(self.cfg.get("status_hidden") or self.cfg.get("auto_hide"))),
                pystray.MenuItem(T("Мини-режим"), on_ui(self.toggle_mini),
                                 checked=lambda item: bool(self.cfg.get("mini_mode"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(T("Выход"), on_ui(self.quit)),
            )
            self.tray = pystray.Icon(APP_NAME, tray_image(), self.window_title(), menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None

    def run(self) -> None:
        self.root.mainloop()
