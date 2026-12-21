"""Скрыть статус, экспорт и импорт профиля, сохранение журнала."""
from .uicommon import *  # noqa: F401,F403


class FilesMixin:
    """Подмешивается в App (hd2rpc/gui.py)."""

    # ----- скрыть статус, профили в файл, журнал -----
    def _refresh_hide_btn(self) -> None:
        self.hide_btn.configure(text=T("Показать статус") if self.cfg.get("status_hidden") else T("Скрыть статус"))

    def toggle_hidden(self) -> None:
        """Временно убирает статус из Discord (и возвращает). Хранится в настройках: после перезапуска остаётся скрытым."""
        cfg = dict(self.cfg)
        cfg["status_hidden"] = not cfg.get("status_hidden")
        try:
            save_config(cfg)
        except OSError:
            return
        self.cfg = cfg
        self._refresh_hide_btn()
        self.refresh_status()
        self._update_tray_menu()
        self.log(T("Статус скрыт") if cfg["status_hidden"] else T("Статус снова виден"))

    def export_profile_file(self) -> None:
        if not self.save():
            return
        name = self.cfg.get("active_profile") or DEFAULT_PROFILE
        path = filedialog.asksaveasfilename(
            title=T("Экспорт профиля"), defaultextension=".json", initialfile="%s.hd2profile.json" % name,
            filetypes=[(T("Профиль HD2 Rich Presence"), "*.json"), (T("Все файлы"), "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(export_profile(self.cfg, name), f, ensure_ascii=False, indent=2)
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить файл:\n%s") % e)
            return
        self.log(T("Профиль «%s» сохранён в файл") % name)

    def import_profile_file(self) -> None:
        path = filedialog.askopenfilename(
            title=T("Импорт профиля"), filetypes=[(T("Профиль HD2 Rich Presence"), "*.json"), (T("Все файлы"), "*.*")])
        if not path:
            return
        try:
            prof = load_profile_file(path)
        except (OSError, ValueError) as e:
            messagebox.showerror(APP_TITLE, T("Не удалось прочитать профиль:\n%s") % e)
            return
        default = prof["name"] or os.path.basename(path).split(".")[0]
        name = simpledialog.askstring(APP_TITLE, T("Название профиля:"), initialvalue=default, parent=self.root)
        name = (name or "").strip()[:30]
        if not name:
            return
        if name in self.cfg.get("profiles", {}) and not messagebox.askyesno(
                APP_TITLE, T("Профиль «%s» уже есть. Перезаписать?") % name):
            return
        cfg = dict(self.cfg)
        cfg["profiles"] = dict(cfg.get("profiles", {}))
        cfg["profiles"][name] = dict(profile_snapshot(cfg), **prof["settings"])
        if prof["client_id"] and prof["client_id"] != str(cfg.get("client_id", "")) and messagebox.askyesno(
                APP_TITLE, T("В файле другой Application ID (%s). Использовать его?") % prof["client_id"]):
            cfg["client_id"] = prof["client_id"]
            if "client_id" in self.vars:
                self.vars["client_id"].set(prof["client_id"])
        try:
            save_config(cfg)
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить настройки:\n%s") % e)
            return
        self.cfg = cfg
        self.switch_profile(name)
        self.log(T("Профиль «%s» загружен из файла") % name)

    def save_log_file(self) -> None:
        path = filedialog.asksaveasfilename(
            title=T("Сохранить журнал"), defaultextension=".txt",
            initialfile=time.strftime("hd2_rpc_log_%Y-%m-%d_%H-%M.txt"),
            filetypes=[(T("Текст"), "*.txt"), (T("Все файлы"), "*.*")])
        if not path:
            return
        text = read_log_file() or self.log_box.get("1.0", "end")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(log_report(self.cfg, text))
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить файл:\n%s") % e)
            return
        self.log(T("Журнал сохранён: %s") % path)
