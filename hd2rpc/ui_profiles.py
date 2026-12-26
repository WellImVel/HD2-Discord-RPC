"""Сохранение настроек и профили (переключение, сохранение как, удаление)."""
from .uicommon import *  # noqa: F401,F403


class ProfilesMixin:
    """Подмешивается в App (gui.py)."""

    # ----- действия -----
    def save(self) -> bool:
        self.on_hotkey_chosen()             # комбинацию могли вписать и не нажать Enter
        cfg = dict(self.cfg)
        for key, var in self.vars.items():
            if key not in ("party_current", "party_max", "party_interval"):
                cfg[key] = var.get().strip()
        for key, var in self.bools.items():
            cfg[key] = var.get()
        cfg["other_games"] = self.other_text.get("1.0", "end").strip()
        cfg["other_ignore"] = self.ignore_text.get("1.0", "end").strip()
        cfg["theme"] = self.theme_key

        if cfg["client_id"] and not cfg["client_id"].isdigit():
            messagebox.showerror(APP_TITLE, T("Application ID должен состоять только из цифр."))
            return False
        try:
            cur = int(self.vars["party_current"].get())
            mx = int(self.vars["party_max"].get())
        except ValueError:
            messagebox.showerror(APP_TITLE, T("Размер группы должен быть числом."))
            return False
        if not (1 <= cur <= mx <= 99):
            messagebox.showerror(APP_TITLE, T("Размер группы: от 1 до 99, и «сейчас» не больше «из»."))
            return False
        cfg["party_current"], cfg["party_max"] = cur, mx
        try:
            cfg["party_interval"] = int(self.vars["party_interval"].get())
            if not 5 <= cfg["party_interval"] <= 120:
                raise ValueError
        except ValueError:
            messagebox.showerror(APP_TITLE, T("Проверка отряда: число секунд от 5 до 120."))
            return False
        for prefix, where in (("", T("в игре")), ("idle_", T("без игры"))):
            for i in (1, 2):
                label = cfg["%sb%d_label" % (prefix, i)]
                url = cfg["%sb%d_url" % (prefix, i)]
                if url and not url.startswith(("http://", "https://")):
                    messagebox.showerror(APP_TITLE, T("Профиль «%s», кнопка %d: ссылка должна "
                                         "начинаться с http:// или https://") % (where, i))
                    return False
                if bool(label) != bool(url):
                    self.log(T("Профиль «%s», кнопка %d: нужны и текст, и ссылка, иначе кнопка не покажется")
                             % (where, i))
        cfg["profiles"] = dict(self.cfg.get("profiles", {}))        # правки попадают в активный профиль
        cfg["profiles"][cfg.get("active_profile") or DEFAULT_PROFILE] = profile_snapshot(cfg)
        ensure_profiles(cfg)
        try:
            save_config(cfg)
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить настройки:\n%s") % e)
            return False
        try:
            set_autostart(cfg["autostart"])
        except OSError as e:
            messagebox.showwarning(APP_TITLE, T("Настройки сохранены, но автозапуск изменить не удалось:\n%s") % e)
        lang_changed = cfg.get("ui_lang") != self.cfg.get("ui_lang")
        self.cfg = cfg                     # поток увидит новые значения сразу
        self.log(T("Настройки сохранены"))
        if lang_changed:
            messagebox.showinfo(APP_TITLE, "Перезапустите программу, чтобы сменить язык.\n"
                                           "Перезапустіть програму, щоб змінити мову.\n"
                                           "Restart the program to change the language.")
        return True

    # ----- профили -----
    def refresh_profiles(self) -> None:
        names = list(self.cfg.get("profiles", {}))
        for box in (self.profile_box, getattr(self, "mini_profile", None)):
            if box is not None:
                box.configure(values=names)
                box.set(self.cfg.get("active_profile") or (names[0] if names else ""))

    def _update_tray_menu(self) -> None:
        if self.tray is not None:
            try:
                self.tray.update_menu()
            except Exception:
                pass

    def _apply_cfg_to_fields(self, cfg: dict, keys) -> None:
        for k in keys:
            if k in self.vars and k in cfg:
                self.vars[k].set(str(cfg[k]))
            elif k in self.bools and k in cfg:
                self.bools[k].set(bool(cfg[k]))

    def switch_profile(self, name: str, auto: bool = False) -> None:
        if name not in self.cfg.get("profiles", {}):
            return
        if not auto:
            self.cfg["auto_base"] = ""          # ручной выбор: автопереключение возвращать уже нечего
        cfg = apply_profile(self.cfg, name)
        self._apply_cfg_to_fields(cfg, PROFILE_KEYS)
        try:
            save_config(cfg)
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить настройки:\n%s") % e)
            return
        self.cfg = cfg
        self.refresh_profiles()
        self.refresh_preview()
        self._update_tray_menu()
        self.log(T("Профиль: %s") % name)

    def profile_save_as(self) -> None:
        name = simpledialog.askstring(APP_TITLE, T("Название нового профиля\n(в него сохранятся текущие настройки):"),
                                      parent=self.root)
        name = (name or "").strip()[:30]
        if not name:
            return
        if name in self.cfg.get("profiles", {}) and not messagebox.askyesno(
                APP_TITLE, T("Профиль «%s» уже есть. Перезаписать?") % name):
            return
        if not self.save():
            return
        cfg = dict(self.cfg)
        cfg["profiles"] = dict(cfg["profiles"])
        cfg["profiles"][name] = profile_snapshot(cfg)
        cfg["active_profile"] = name
        save_config(cfg)
        self.cfg = cfg
        self.refresh_profiles()
        self._update_tray_menu()
        self.log(T("Профиль «%s» сохранён") % name)

    def profile_delete(self) -> None:
        name = self.profile_box.get()
        profiles = dict(self.cfg.get("profiles", {}))
        if name not in profiles:
            return
        if len(profiles) <= 1:
            messagebox.showinfo(APP_TITLE, T("Последний профиль удалить нельзя."))
            return
        if not messagebox.askyesno(APP_TITLE, T("Удалить профиль «%s»?") % name):
            return
        del profiles[name]
        cfg = dict(self.cfg, profiles=profiles)
        cfg["active_profile"] = next(iter(profiles))
        self.cfg = cfg
        self.switch_profile(cfg["active_profile"])
        self.log(T("Профиль «%s» удалён") % name)

    def toggle_setting(self, key: str) -> None:
        """Быстрый переключатель из трея: сохраняется сразу, в том числе в активный профиль."""
        cfg = dict(self.cfg)
        cfg[key] = not cfg.get(key)
        cfg["profiles"] = dict(cfg.get("profiles", {}))
        active = cfg.get("active_profile") or DEFAULT_PROFILE
        cfg["profiles"][active] = profile_snapshot(cfg)
        try:
            save_config(cfg)
        except OSError:
            return
        self.cfg = cfg
        self._apply_cfg_to_fields(cfg, [key])
        self._update_tray_menu()
        self.refresh_preview()
