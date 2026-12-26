"""Скрыть статус, экспорт и импорт профиля, сохранение журнала."""
from .uicommon import *  # noqa: F401,F403
from . import openfile
from .openfile import PROFILE_EXT


class FilesMixin:
    """Подмешивается в App (hd2rpc/gui.py)."""

    # ----- скрыть статус, профили в файл, журнал -----
    def _refresh_hide_btn(self) -> None:
        text = T("Показать статус") if self.cfg.get("status_hidden") or self.cfg.get("auto_hide") else T("Скрыть статус")
        for button in (self.hide_btn, getattr(self, "mini_hide_btn", None)):
            if button is not None:
                button.configure(text=text)

    def toggle_hidden(self) -> None:
        """Временно убирает статус из Discord (и возвращает). Хранится в настройках: после перезапуска остаётся скрытым."""
        cfg = dict(self.cfg)
        hidden_now = bool(cfg.get("status_hidden") or cfg.get("auto_hide"))
        cfg["status_hidden"] = not hidden_now
        cfg["auto_hide"] = False                # ручное решение главнее правила; правило заново сработает, когда изменится его условие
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
            title=T("Экспорт профиля"), defaultextension=PROFILE_EXT, initialfile="%s%s" % (name, PROFILE_EXT),
            filetypes=[(T("Профиль HD2 Rich Presence"), ("*" + PROFILE_EXT, "*.json")), (T("Все файлы"), "*.*")])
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
            title=T("Импорт профиля"),
            filetypes=[(T("Профиль HD2 Rich Presence"), ("*" + PROFILE_EXT, "*.json")), (T("Все файлы"), "*.*")])
        if path:
            self.import_profile_path(path)

    def import_profile_path(self, path: str) -> bool:
        """Загружает профиль из файла (из диалога, перетаскиванием или двойным щелчком)."""
        if not self.save():                             # несохранённые правки в полях не должны пропасть при переключении
            return False
        try:
            prof = load_profile_file(path)
        except (OSError, ValueError) as e:
            messagebox.showerror(APP_TITLE, T("Не удалось прочитать профиль:\n%s") % e)
            return False
        default = prof["name"] or os.path.basename(path).split(".")[0]
        name = simpledialog.askstring(APP_TITLE, T("Название профиля:"), initialvalue=default, parent=self.root)
        name = (name or "").strip()[:30]
        if not name:
            return False
        if name in self.cfg.get("profiles", {}) and not messagebox.askyesno(
                APP_TITLE, T("Профиль «%s» уже есть. Перезаписать?") % name):
            return False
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
            return False
        self.cfg = cfg
        self.switch_profile(name)
        self.log(T("Профиль «%s» загружен из файла") % name)
        return True

    # ----- открытие профиля из проводника: двойной щелчок, перетаскивание на значок или в окно -----
    def _openfile_setup(self, open_file: str = "") -> None:
        self._open_busy = False
        if open_file:
            self.root.after(1800, lambda: self._open_profile_request(open_file))
        self.root.after(2000, self._open_inbox_tick)
        try:
            import windnd           # перетаскивание файлов в окно (только Windows, необязательная зависимость)
            def dropped(files):
                self.root.after(50, lambda: self._on_drop(files))
            try:
                windnd.hook_dropfiles(self.root, func=dropped, force_unicode=True)   # иначе кириллица в путях превращается в «?»
            except TypeError:                                                      # очень старая windnd без этого параметра
                windnd.hook_dropfiles(self.root, func=dropped)
            self.drop_enabled = True
        except Exception:
            self.drop_enabled = False

    def _on_drop(self, files) -> None:
        path = openfile.dropped_path(files)
        if path:
            self._open_profile_request(path)
        else:
            self.log(T("Перетащенный файл не похож на профиль (.hd2profile)"))

    def _open_inbox_tick(self) -> None:
        try:
            if openfile.take_show_request():            # второй запуск без файла: показать окно
                self.show()
            if not self._open_busy:                     # пока открыт диалог импорта, новые запросы ждут в ящике
                path = openfile.take_request()
                if path:
                    self._open_profile_request(path)
        finally:
            self.root.after(2000, self._open_inbox_tick)

    def _open_profile_request(self, path: str) -> None:
        if self._open_busy:
            return
        self._open_busy = True
        try:
            self.show()
            self.import_profile_path(path)
        finally:
            self._open_busy = False

    def toggle_association(self) -> None:
        try:
            if openfile.is_associated():
                openfile.unregister_association()
                self.log(T("Файлы .hd2profile больше не открываются этой программой"))
            else:
                openfile.register_association()
                self.log(T("Файлы .hd2profile теперь открываются этой программой (двойной щелчок)"))
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось изменить связь с файлами:\n%s") % e)
        self._refresh_assoc_btn()

    def _refresh_assoc_btn(self) -> None:
        btn = getattr(self, "assoc_btn", None)
        if btn is not None:
            btn.configure(text=T("Не открывать .hd2profile этой программой") if openfile.is_associated()
                          else T("Открывать файлы .hd2profile двойным щелчком"))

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
                f.write(log_report(self.cfg, text, read_crash()))
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось сохранить файл:\n%s") % e)
            return
        self.log(T("Журнал сохранён: %s") % path)
