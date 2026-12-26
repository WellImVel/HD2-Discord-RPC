"""Установка программы, обновления и запуск вместе с игрой (Steam)."""
from .uicommon import *  # noqa: F401,F403
from .updates import parse_version
from .versions import ROLLBACK_SINCE


class InstallMixin:
    """Подмешивается в App (hd2rpc/gui.py)."""

    # ----- установка -----
    def _maybe_install_prompt(self) -> None:
        mode = prompt_mode(self.cfg, getattr(sys, "frozen", False) or bool(os.environ.get("HD2_RPC_FORCE_INSTALL")),
                           self.config_existed)
        if mode:
            self.show_install_dialog(mode)

    def show_install_dialog(self, mode: str) -> None:
        win = self.install_win = tk.Toplevel(self.root)
        win.title(T("Установка"))
        win.configure(bg=self.t["bg"])
        win.transient(self.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        path_var = tk.StringVar(value=default_install_dir())
        menu_var = tk.BooleanVar(value=True)
        if mode == "first":
            ttk.Label(body, text=T("Куда поставить программу?"), style="Title.TLabel").pack(anchor="w")
            ttk.Label(body, style="Sub.TLabel", wraplength=420, justify="left",
                      text=T("Настройки хранятся отдельно и не потеряются. Программу можно запускать и без установки.")
                      ).pack(anchor="w", pady=(2, 8))
            row = ttk.Frame(body)
            row.pack(fill="x")
            ttk.Entry(row, textvariable=path_var, width=48).pack(side="left", fill="x", expand=True)

            def browse() -> None:
                d = filedialog.askdirectory(parent=win, initialdir=path_var.get() if os.path.isdir(path_var.get())
                                            else os.path.expanduser("~"))
                if d:
                    path_var.set(os.path.join(d.replace("/", os.sep), APP_FOLDER)
                                 if os.path.basename(d).lower() != APP_FOLDER.lower() else d.replace("/", os.sep))

            ttk.Button(row, text=T("Обзор…"), command=browse).pack(side="left", padx=(8, 0))
        else:
            ttk.Label(body, text=T("Программа обновлена"), style="Title.TLabel").pack(anchor="w")
            ttk.Label(body, style="Sub.TLabel", wraplength=420, justify="left",
                      text=T("Она останется там, где лежит сейчас. Добавить её в меню Пуск?")).pack(anchor="w", pady=(2, 8))
        ttk.Checkbutton(body, text=T("Добавить в меню Пуск"), variable=menu_var).pack(anchor="w", pady=(10, 0))
        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(14, 0))

        def go(install: bool) -> None:
            win.destroy()
            if install:
                self.do_install(mode, path_var.get() if mode == "first" else "", menu_var.get())
            else:
                self.cfg["install_choice"] = "portable"
                self.cfg["start_menu"] = False
                save_config(self.cfg)

        ttk.Button(bar, text=T("Установить") if mode == "first" else T("Готово"), style="Accent.TButton",
                   command=lambda: go(True)).pack(side="left")
        ttk.Button(bar, text=T("Не устанавливать") if mode == "first" else T("Не нужно"),
                   command=lambda: go(False)).pack(side="left", padx=8)
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.root.winfo_rootx() + 60, self.root.winfo_rooty() + 80))
        win.grab_set()

    def do_install(self, mode: str, dest_dir: str, start_menu: bool, cur: str = "") -> bool:
        """Копирует exe в выбранную папку (первый запуск), делает ярлык; если переехали, запускает копию."""
        cur = cur or sys.executable
        target, moved = cur, False
        try:
            if mode == "first" and dest_dir.strip():
                target = copy_program(cur, dest_dir)
                moved = not same_path(target, cur)
        except OSError as e:
            messagebox.showerror(APP_TITLE, T("Не удалось скопировать программу: %s") % e)
            return False
        menu_ok = create_shortcut(target, icon=appicon.ico_path() if appicon.has_custom() else "") if start_menu else False
        if start_menu and not menu_ok:
            messagebox.showwarning(APP_TITLE, T("Не удалось создать ярлык в меню Пуск."))
        self.cfg["install_choice"] = "installed" if mode == "first" else "portable"
        self.cfg["start_menu"] = bool(menu_ok)
        save_config(self.cfg)
        if moved:
            launch_after_exit(target)
            messagebox.showinfo(APP_TITLE, T("Программа установлена: %s\nСейчас она запустится из новой папки. "
                                           "Скачанный файл можно удалить.") % target)
            self.quit()
        else:
            self.log(T("Установка: ярлык в меню Пуск создан") if menu_ok else T("Установка: готово"))
        return True

    # ----- обновления -----
    def check_updates(self, manual: bool = False) -> None:
        url = (self.cfg.get("update_url") or "").strip() or UPDATE_SOURCE
        if not url:
            if manual:
                self.log(T("Проверка обновлений: ссылка не задана (вкладка «Программа»)"))
            return

        def work() -> None:
            try:
                self.events.put(("update", manual, fetch_update_info(url), None))
            except Exception as e:
                self.events.put(("update", manual, None, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _on_update_result(self, manual, info, err) -> None:
        if err:
            if manual:
                self.log(T("Проверка обновлений: ошибка: %s") % err)
            return
        if is_newer(info["version"]):
            note = (" " + info["notes"]) if info["notes"] else ""
            text = T("Доступна новая версия %s (у вас %s).%s") % (info["version"], APP_VERSION, note)
            self.log(text + ((" " + info["url"]) if info["url"] else ""))
            if self.tray is not None:
                try:
                    self.tray.notify(text, T("Новая версия"))
                except Exception:
                    pass
            if info.get("download") and can_self_update():
                if self.cfg.get("update_auto") or (
                        manual and messagebox.askyesno(APP_TITLE, text + "\n\n" + T(
                            "Скачать и установить сейчас? Программа перезапустится."))):
                    self.install_update(info)
            elif manual and info["url"] and messagebox.askyesno(
                    APP_TITLE, text + "\n\n" + T("Открыть страницу загрузки?")):
                import webbrowser
                webbrowser.open(info["url"])
        elif manual:
            self.log(T("У вас последняя версия (%s)") % APP_VERSION)

    def install_update(self, info: dict) -> None:
        """Качает новый exe рядом с текущим; когда готово, программа закроется и bat-файл подменит exe."""
        cur = sys.executable
        new = os.path.join(os.path.dirname(cur), "hd2_rpc.update.exe")
        self.pending_update = info
        self.log(T("Скачиваю обновление..."))

        def work() -> None:
            try:
                want = expected_sha256(info)
                if not want:
                    raise ValueError(T("у релиза нет контрольной суммы (файл hd2_rpc.exe.sha256), обновление отменено"))
                download_exe(info["download"], new, sha256=want)
                self.events.put(("update_ready", new, cur, None))
            except Exception as e:
                self.events.put(("update_ready", new, cur, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _on_update_ready(self, new, cur, err) -> None:
        if err:
            self.log(T("Не удалось скачать обновление: %s") % err)
            return
        info = getattr(self, "pending_update", None) or {}
        try:
            backup_config()                         # копия настроек на случай, если что-то пойдёт не так
        except OSError as e:
            self.log(T("Не удалось сделать копию настроек: %s") % e)
        rollback = True
        if info.get("switch"):                      # пользователь сам выбрал версию: не обновлять её тут же обратно
            self.set_program_option("update_auto", False)
            if "update_auto" in self.bools:
                self.bools["update_auto"].set(False)
            self.set_program_option("whatsnew", {})
            rollback = parse_version(info.get("version", "")) >= ROLLBACK_SINCE
        elif info.get("version"):
            self.cfg["whatsnew"] = {"version": info["version"], "notes": info.get("body") or info.get("notes") or "",
                                    "url": info.get("url") or ""}
            try:
                save_config(self.cfg)
            except OSError:
                pass
        try:
            schedule_replace(new, cur, info.get("version", ""), rollback=rollback)
        except OSError as e:
            self.log(T("Не удалось установить обновление: %s") % e)
            return
        self.log(T("Обновление скачано, перезапускаю программу"))
        self.quit()

    def show_steam_dialog(self) -> None:
        line = 'cmd /c start "" %s & %%command%%' % launch_command("--hidden")
        win = tk.Toplevel(self.root)
        win.title(T("Запуск вместе с игрой"))
        win.configure(bg=self.t["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        frame = ttk.Frame(win, padding=12)
        frame.grid()
        steps = (
            T("Windows не умеет сам запускать программу при старте игры, но это умеет Steam.\n"
            "1. Скопируйте строку ниже кнопкой «Скопировать».\n"
            "2. В Steam: Библиотека → Helldivers 2 → правый клик → Свойства →\n"
            "    Общие → Параметры запуска. Вставьте строку туда.\n"
            "3. Теперь при запуске игры из Steam программа стартует сама (свёрнутой в трей).\n\n"
            "Если вы переместите exe в другую папку, откройте это окно снова и вставьте\n"
            "новую строку. Если игра перестала запускаться, очистите поле параметров запуска.")
        )
        ttk.Label(frame, text=steps, justify="left").grid(row=0, column=0, sticky="w")
        var = tk.StringVar(value=line)
        ttk.Entry(frame, textvariable=var, width=80, state="readonly").grid(
            row=1, column=0, sticky="ew", pady=8)

        def copy() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(line)
            self.log(T("Параметр запуска скопирован в буфер обмена"))

        row = ttk.Frame(frame)
        row.grid(row=2, column=0, sticky="w")
        ttk.Button(row, text=T("Скопировать"), command=copy, style="Accent.TButton").pack(side="left")
        ttk.Button(row, text=T("Закрыть"), command=win.destroy).pack(side="left", padx=8)
