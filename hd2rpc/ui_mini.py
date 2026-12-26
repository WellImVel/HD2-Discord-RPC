"""Мини-режим: от окна остаются шапка с состоянием, профиль и «Скрыть статус»."""
from .uicommon import *  # noqa: F401,F403
from .hotkey import HotKey


class MiniMixin:
    """Подмешивается в App (gui.py). Здесь же мелкие настройки программы, которые сохраняются сразу."""

    def set_program_option(self, key: str, value) -> None:
        cfg = dict(self.cfg)
        cfg[key] = value
        try:
            save_config(cfg)
        except OSError as e:
            self.log(T("Не удалось сохранить настройки: %s") % e)
        self.cfg = cfg

    # ----- мини-режим -----
    def _build_mini(self) -> None:
        self.mini = ttk.Frame(self.root, padding=(10, 6))
        self.mini.grid(row=3, column=0, columnspan=3, sticky="ew")
        ttk.Label(self.mini, text=T("Профиль")).pack(side="left", padx=(0, 6))
        self.mini_profile = ttk.Combobox(self.mini, state="readonly", width=14)
        self.mini_profile.pack(side="left")
        self.mini_profile.bind("<<ComboboxSelected>>", lambda _e: self.switch_profile(self.mini_profile.get()))
        ttk.Button(self.mini, text=T("Развернуть"), style="Accent.TButton",
                   command=self.toggle_mini).pack(side="right")
        self.mini_hide_btn = ttk.Button(self.mini, command=self.toggle_hidden)
        self.mini_hide_btn.pack(side="right", padx=6)
        self.mini.grid_remove()

    def apply_mini(self) -> None:
        """Показывает части окна по настройке mini_mode."""
        if self.cfg.get("mini_mode"):
            for part in (self.left, self.main, self.side):
                part.grid_remove()
            self.mini.grid()
        else:
            self.mini.grid_remove()
            self.main.grid()
            self.side.grid()
            if self.char_img is not None:
                self.left.grid()

    def toggle_mini(self) -> None:
        self.set_program_option("mini_mode", not self.cfg.get("mini_mode"))
        self.apply_mini()
        if not self.cfg.get("mini_mode"):
            self.load_character()           # в мини-режиме картинку не мерили
        self._refit_window()
        self._update_tray_menu()

    # ----- горячая клавиша -----
    def _setup_hotkey(self) -> None:
        self.hotkey = HotKey(lambda: self.events.put(("hotkey",)))
        self.apply_hotkey()

    def apply_hotkey(self) -> None:
        text = (self.cfg.get("hotkey") or "").strip()
        if sys.platform != "win32" or self.hotkey.set(text):
            if text and sys.platform == "win32":
                self.log(T("Горячая клавиша «Скрыть статус»: %s") % text)
        else:
            self.log(T("Горячая клавиша %s не включена: не распознана или занята другой программой") % text)

    def on_hotkey_chosen(self) -> None:
        text = self.hotkey_box.get().strip()
        if text == T("Выкл"):
            text = ""
        if text != (self.cfg.get("hotkey") or ""):
            self.set_program_option("hotkey", text)
            self.apply_hotkey()
