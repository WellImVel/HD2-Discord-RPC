"""Вкладка VRChat: вход в аккаунт, папка логов, состояние."""
from .uicommon import *  # noqa: F401,F403


class VRChatTabMixin:
    """Подмешивается в App (hd2rpc/gui.py)."""

    def _vrchat_tab(self, parent):
        """VRChat: мир, тип инстанса и игроки в Discord (по логу игры)."""
        pad = {"padx": 6, "pady": 2}
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        rows = (("vrc_enabled", T("Включить")), ("vrc_name_status", T("Мир в «Играет в…»")),
                ("vrc_instance", T("Тип инстанса и игроки")), ("vrc_platform", T("Платформа (VR / Desktop)")),
                ("vrc_private_details", T("Мир в приватных инстансах")),
                ("vrc_join_button", T("Кнопка «Присоединиться»")),
                ("vrc_timer", T("Время в этом мире")), ("vrc_cover", T("Обложка VRChat из Steam")))
        for i, (key, text) in enumerate(rows):
            self._check_at(f, key, text, i // 2, i % 2)
        self._check_at(f, "vrc_media", T("Видео и музыка из плеера мира"), 4, 0)
        self._check_at(f, "vrc_media_progress", T("Полоса прогресса ролика"), 4, 1)
        self._check_at(f, "vrc_world_image", T("Картинка мира (нужен вход)"), 5, 0)
        lrow = ttk.Frame(f)
        lrow.grid(row=5, column=1, sticky="w", **pad)
        self.vrc_login_lbl = ttk.Label(lrow, text="", style="Sub.TLabel")
        self.vrc_login_lbl.pack(side="left", padx=(0, 8))
        self.vrc_login_btn = ttk.Button(lrow, text=T("Войти…"), command=self.vrc_login_dialog)
        self.vrc_login_btn.pack(side="left")
        self._entry(f, "vrc_large_image", T("Своя картинка: ключ или ссылка"), 6, width=30)
        row = ttk.Frame(f)
        row.grid(row=7, column=0, columnspan=2, sticky="ew", **pad)
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text=T("Папка логов VRChat")).grid(row=0, column=0, sticky="w")
        self.vars["vrc_log_dir"] = tk.StringVar(value=str(self.cfg.get("vrc_log_dir", "")))
        ttk.Entry(row, textvariable=self.vars["vrc_log_dir"]).grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Button(row, text=T("Выбрать…"), command=self.choose_vrc_dir).grid(row=0, column=2)
        self.vrc_status = ttk.Label(f, text="", style="Sub.TLabel", wraplength=560, justify="left")
        self.vrc_status.grid(row=8, column=0, columnspan=2, sticky="w", **pad)
        self._refresh_vrc_status()
        self._refresh_vrc_login()
        return f

    def _refresh_vrc_login(self) -> None:
        api = vrcapi.client()
        if api.logged_in:
            self.vrc_login_lbl.configure(text=T("Вход выполнен: %s") % api.user)
            self.vrc_login_btn.configure(text=T("Выйти"), command=self.vrc_logout)
        else:
            self.vrc_login_lbl.configure(text=T("Вход в VRChat не выполнен"))
            self.vrc_login_btn.configure(text=T("Войти…"), command=self.vrc_login_dialog)

    def vrc_login_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title(T("Вход в VRChat"))
        win.configure(bg=self.t["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        f = ttk.Frame(win, padding=14)
        f.grid()
        ttk.Label(f, justify="left", wraplength=380, style="Hint.TLabel", text=T(
            "Нужно только ради картинки мира и максимума игроков. Используется неофициальный API VRChat: "
            "VRChat его не поддерживает, так что на свой риск. Пароль не сохраняется. Остаётся только ключ сессии "
            "в %APPDATA%\\hd2_rpc\\vrc_session.json (никому его не отправляйте).")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        ttk.Label(f, text=T("Логин или e-mail")).grid(row=1, column=0, sticky="w", pady=3)
        user = tk.StringVar()
        ttk.Entry(f, textvariable=user, width=30).grid(row=1, column=1, pady=3, padx=(10, 0))
        ttk.Label(f, text=T("Пароль")).grid(row=2, column=0, sticky="w", pady=3)
        pw = tk.StringVar()
        ttk.Entry(f, textvariable=pw, width=30, show="\u2022").grid(row=2, column=1, pady=3, padx=(10, 0))
        btn = ttk.Button(f, text=T("Войти"), style="Accent.TButton")
        btn.grid(row=3, column=1, sticky="e", pady=(10, 0))

        def go() -> None:
            u, p = user.get().strip(), pw.get()
            if not u or not p:
                return
            pw.set("")
            btn.configure(state="disabled")
            self.vrc_win = win
            threading.Thread(target=lambda: self.events.put(("vrcauth", vrcapi.client().login(u, p))),
                             daemon=True).start()
        btn.configure(command=go)
        win.bind("<Return>", lambda _e: go())
        win.bind("<Destroy>", lambda e: setattr(self, "vrc_win", None) if e.widget is win else None)
        win.geometry("+%d+%d" % (self.root.winfo_rootx() + 120, self.root.winfo_rooty() + 120))

    def _on_vrc_auth(self, res: dict) -> None:
        win = getattr(self, "vrc_win", None)
        status = res.get("status")
        if status == "2fa":
            code = simpledialog.askstring(APP_TITLE, T("Код двухфакторной защиты VRChat (из приложения-аутентификатора, "
                                                       "из письма или резервный):"), parent=win or self.root)
            if code:
                threading.Thread(target=lambda: self.events.put(("vrcauth", vrcapi.client().verify(code))),
                                 daemon=True).start()
                return
            status = "error"
            res = {"status": "error", "message": "cancel"}
        if status == "ok":
            if win is not None:
                try:
                    win.destroy()
                except tk.TclError:
                    pass
            self.log(T("Вход в VRChat выполнен: %s") % res.get("name", ""))
        elif status == "error":
            msg = res.get("message", "")
            if win is not None:
                try:
                    for w in win.winfo_children()[0].winfo_children():
                        if w.winfo_class() == "TButton":
                            w.configure(state="normal")
                except tk.TclError:
                    pass
            if msg != "cancel":
                messagebox.showerror(APP_TITLE, {"bad_credentials": T("Неверный логин или пароль."),
                                                 "bad_code": T("Неверный код.")}.get(
                    msg, T("Не удалось войти: %s") % msg), parent=win or self.root)
        self._refresh_vrc_login()
        self.refresh_preview()

    def vrc_logout(self) -> None:
        threading.Thread(target=lambda: (vrcapi.client().logout(), self.events.put(("vrcauth", {"status": "out"}))),
                         daemon=True).start()
        self.log(T("Вы вышли из VRChat"))

    def choose_vrc_dir(self) -> None:
        path = filedialog.askdirectory(title=T("Папка логов VRChat"), initialdir=default_log_dir())
        if path:
            self.vars["vrc_log_dir"].set(path)

    def _refresh_vrc_status(self) -> None:
        if not hasattr(self, "vrc_status"):
            return
        if self.detected_other != "VRChat":
            text = T("Сейчас: VRChat не запущена")
        elif self.detected_vrc is None and getattr(self, "vrc_log_state", "") == "none":
            text = T("Сейчас: VRChat запущена, но файлы логов (output_log_*.txt) не найдены. Очистите поле «Папка логов VRChat».")
        elif self.detected_vrc is None:
            text = T("Сейчас: VRChat запущена, мир не определён (меню или загрузка)")
        else:
            v = self.detected_vrc
            text = T("Сейчас: %s · %s #%s · игроков: %d") % (v["world_name"] or "?", v["type"], v["number"], v["players"])
        if self.detected_other == "VRChat" and getattr(self, "vrc_log_state", "") == "other":
            text += "\n" + T("В выбранной папке свежих логов нет, читаю стандартную. Поле «Папка логов VRChat» можно очистить.")
        self.vrc_status.configure(text=text)
