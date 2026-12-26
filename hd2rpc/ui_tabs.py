"""Сборка окна: поля, вкладки «Helldivers 2», «Экран», «Программа», размещение окна."""
from .uicommon import *  # noqa: F401,F403


class TabsMixin:
    """Подмешивается в App (gui.py)."""

    # ----- интерфейс -----
    def _entry(self, parent, key, label, row, width=46):
        pad = {"padx": 6, "pady": 2}
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", **pad)
        var = tk.StringVar(value=str(self.cfg.get(key, "")))
        ttk.Entry(parent, textvariable=var, width=width).grid(row=row, column=1, sticky="ew", **pad)
        self.vars[key] = var

    def _entry_at(self, parent, key, row, col, colspan=1, width=20):
        var = tk.StringVar(value=str(self.cfg.get(key, "")))
        ttk.Entry(parent, textvariable=var, width=width).grid(
            row=row, column=col, columnspan=colspan, sticky="ew", padx=6, pady=2)
        self.vars[key] = var

    def _check(self, parent, key, text, row, span=2):
        self._check_at(parent, key, text, row, 0, span)

    def _check_at(self, parent, key, text, row, col, span=1):
        var = tk.BooleanVar(value=bool(self.cfg.get(key, False)))
        ttk.Checkbutton(parent, text=text, variable=var).grid(
            row=row, column=col, columnspan=span, sticky="w", padx=6, pady=2)
        self.bools[key] = var

    def apply_hd2_tabs(self) -> None:
        """Вкладки «Helldivers 2» и «Экран» можно скрыть вместе с режимом игры."""
        on = self.bools["hd2_enabled"].get()
        for w in (self.tab_hd2, self.tab_screen):
            try:
                self.nb.tab(w, state="normal" if on else "hidden")
            except tk.TclError:
                pass
        if not on:
            try:
                if self.nb.select() in (str(self.tab_hd2), str(self.tab_screen)):
                    self.nb.select(self.tab_idle)
            except tk.TclError:
                pass
        self.refresh_preview()

    def _profile_tab(self, parent, prefix):
        """Вкладка профиля: prefix "" - в игре, "idle_" - без игры."""
        pad = {"padx": 6, "pady": 2}
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        f.columnconfigure(2, weight=1)
        r = 0
        if prefix == "idle_":
            self._check(f, "idle_enabled", T("Показывать этот профиль, когда игра не запущена"), r, span=3)
            r += 1
        for key, label in (("name", T("Название («Играет в …»)")), ("details", T("Первая строка")),
                           ("state", T("Вторая строка"))):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", **pad)
            self._entry_at(f, prefix + key, r, 1, colspan=2, width=40)
            r += 1
        # парные поля в одной строке
        for label, k1, k2 in ((T("Большая картинка: ключ | подсказка"), "large_image", "large_text"),
                              (T("Малая картинка: ключ | подсказка"), "small_image", "small_text"),
                              (T("Кнопка 1: текст | ссылка"), "b1_label", "b1_url"),
                              (T("Кнопка 2: текст | ссылка"), "b2_label", "b2_url")):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", **pad)
            self._entry_at(f, prefix + k1, r, 1, width=18)
            self._entry_at(f, prefix + k2, r, 2, width=24)
            r += 1
        self._check_at(f, prefix + "show_buttons", T("Показывать кнопки"), r, 0)
        self._check_at(f, prefix + "show_timer",
                       T("Показывать время в игре") if prefix == "" else T("Показывать таймер"), r, 1, 2)
        r += 1
        if prefix == "":
            self._check_at(f, "party_enabled", T("Показывать группу"), r, 0)
            self._check_at(f, "party_auto", T("Определять по экрану (экспериментально)"), r, 1, 2)
            r += 1
            row = ttk.Frame(f)
            row.grid(row=r, column=0, columnspan=3, sticky="w", padx=6, pady=2)
            ttk.Label(row, text=T("Сейчас в отряде")).pack(side="left")
            self.vars["party_current"] = tk.StringVar(value=str(self.cfg.get("party_current", 1)))
            ttk.Spinbox(row, from_=1, to=99, width=4, textvariable=self.vars["party_current"]).pack(
                side="left", padx=6)
            ttk.Label(row, text=T("из")).pack(side="left")
            self.vars["party_max"] = tk.StringVar(value=str(self.cfg.get("party_max", 4)))
            ttk.Spinbox(row, from_=1, to=99, width=4, textvariable=self.vars["party_max"]).pack(
                side="left", padx=6)
            ttk.Button(row, text=T("Проверить распознавание"), command=self.check_party).pack(
                side="left", padx=(14, 0))
        return f

    def _build_ui(self) -> None:
        pad = {"padx": 4, "pady": 2}
        root = self.root

        # шапка
        self.header = ttk.Frame(root, padding=(10, 4))
        self.header.grid(row=0, column=0, columnspan=3, sticky="ew")
        if self.app48 is not None:
            self.header_icon = tk.Label(self.header, image=self.app32, bd=0)
            self.header_icon.grid(row=0, column=0, rowspan=2, padx=(0, 8))
        else:
            self.header_icon = None
        self.header_title = ttk.Label(self.header, text=DEFAULT_HEADER[0], style="Title.TLabel")
        self.header_title.grid(row=0, column=1, sticky="w")
        self.header_sub = ttk.Label(self.header, text=DEFAULT_HEADER[1], style="Sub.TLabel")
        self.header_sub.grid(row=1, column=1, sticky="w")
        self.apply_titles()

        # цветная полоса под шапкой
        self.stripe = tk.Frame(root, height=4, bd=0)
        self.stripe.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.stripe_a = tk.Frame(self.stripe, height=4, bd=0)
        self.stripe_b = tk.Frame(self.stripe, height=4, bd=0)
        self.stripe_a.place(relx=0, rely=0, relwidth=0.5, relheight=1)
        self.stripe_b.place(relx=0.5, rely=0, relwidth=0.5, relheight=1)

        # слева картинка персонажа (необязательная), в середине настройки, справа предпросмотр
        self.left = ttk.Frame(root)
        self.left.grid(row=2, column=0, sticky="n")
        self.char_lbl = tk.Label(self.left, bd=0)
        main = self.main = ttk.Frame(root, padding=(8, 4))
        main.grid(row=2, column=1, sticky="nsew")
        self.side = ttk.Frame(root, padding=(0, 6, 10, 6))
        self.side.grid(row=2, column=2, sticky="n")
        self._build_preview(self.side)

        # состояние одной строкой
        self.header.columnconfigure(2, weight=1)
        top = ttk.Frame(self.header)                 # состояние справа в шапке, чтобы не занимать строку окна
        top.grid(row=0, column=2, rowspan=2, sticky="e")
        self.game_lbl = tk.Label(top, text=T("● Игра не запущена"), anchor="w")
        self.game_lbl.grid(row=0, column=0, sticky="w")
        self.discord_lbl = tk.Label(top, text=T("● Discord не подключён"), anchor="w")
        self.discord_lbl.grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.party_lbl = tk.Label(top, text="", anchor="w")
        self.party_lbl.grid(row=1, column=0, columnspan=2, sticky="e")

        idrow = ttk.Frame(main)
        idrow.grid(row=1, column=0, sticky="ew")
        idrow.columnconfigure(1, weight=1)
        self._entry(idrow, "client_id", "Application ID", 0, width=22)
        prow = ttk.Frame(idrow)
        prow.grid(row=0, column=2, sticky="e", padx=(8, 0))
        ttk.Label(prow, text=T("Профиль")).pack(side="left", padx=(0, 6))
        self.profile_box = ttk.Combobox(prow, state="readonly", width=14)
        self.profile_box.pack(side="left")
        self.profile_box.bind("<<ComboboxSelected>>", lambda _e: self.switch_profile(self.profile_box.get()))
        ttk.Button(prow, text="+", style="Mini.TButton", command=self.profile_save_as).pack(side="left", padx=(6, 0))
        ttk.Button(prow, text="\u00d7", style="Mini.TButton", command=self.profile_delete).pack(side="left", padx=(4, 0))
        self.refresh_profiles()

        nb = self.nb = ttk.Notebook(main)
        nb.grid(row=2, column=0, sticky="ew", **pad)
        self.tab_hd2 = self._profile_tab(nb, "")
        self.tab_idle = self._profile_tab(nb, "idle_")
        self.tab_vrc = self._vrchat_tab(nb)
        self.tab_other = self._other_tab(nb)
        self.tab_screen = self._screen_tab(nb)
        nb.add(self.tab_hd2, text=T("Helldivers 2"))
        nb.add(self.tab_idle, text=T("Без игры"))
        nb.add(self.tab_vrc, text=T("VRChat"))
        nb.add(self.tab_other, text=T("Другие игры"))
        nb.add(self.tab_screen, text=T("Экран"))
        nb.add(self._program_tab(nb), text=T("Программа"))
        self.tab_prefix = {str(self.tab_hd2): "", str(self.tab_idle): "idle_",
                           str(self.tab_vrc): "vrc_", str(self.tab_other): "other_"}
        self.bools["hd2_enabled"].trace_add("write", lambda *_: self.apply_hd2_tabs())
        self.apply_hd2_tabs()

        btns = ttk.Frame(main)
        btns.grid(row=3, column=0, sticky="ew", **pad)
        ttk.Button(btns, text=T("Сохранить"), command=self.save, style="Accent.TButton").pack(side="left")
        ttk.Button(btns, text=T("Свернуть") if HAVE_TRAY else T("Выход"),
                   command=self.on_close).pack(side="left", padx=6)
        if HAVE_TRAY:
            ttk.Button(btns, text=T("Выход"), command=self.quit).pack(side="left")
        self.hide_btn = ttk.Button(btns, command=self.toggle_hidden)
        self.hide_btn.pack(side="right")
        ttk.Button(btns, text=T("Мини-режим"), command=self.toggle_mini).pack(side="right", padx=6)
        self._refresh_hide_btn()

        self.log_frame = ttk.LabelFrame(main, text=T("Журнал"))
        self.log_frame.grid(row=4, column=0, sticky="ew", **pad)
        self.log_box = tk.Text(self.log_frame, height=3, width=64, state="disabled", wrap="word",
                               relief="flat", bd=0, font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True, padx=3, pady=3)

        # предпросмотр обновляется при любой правке полей и смене вкладки
        for var in list(self.vars.values()) + list(self.bools.values()):
            var.trace_add("write", lambda *_: self.refresh_preview())
        nb.bind("<<NotebookTabChanged>>", lambda _e: self.refresh_preview())

    def _place_window(self) -> None:
        """Ставит окно по центру экрана; если оно выше экрана, прячет журнал."""
        self.root.update_idletasks()
        sh = self.root.winfo_screenheight()
        if self.root.winfo_reqheight() > sh - 90:
            self.log_frame.grid_remove()
            self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        x = max((self.root.winfo_screenwidth() - w) // 2, 0)
        y = max((sh - h) // 2 - 20, 0)
        self.root.geometry("+%d+%d" % (x, y))

    def _style_text(self, box) -> None:
        """Многострочное поле в цвет темы (как обычные поля ввода)."""
        t = self.t
        box.configure(bg=t["entry"], fg=t["fg"], insertbackground=t["fg"], selectbackground=t["accent"],
                      selectforeground=t["accent_fg"], relief="flat", bd=0, padx=6, pady=4,
                      highlightthickness=1, highlightbackground=t["border"], highlightcolor=t["accent"],
                      font=("Segoe UI", 9))

    def _screen_tab(self, parent):
        """Всё, что программа узнаёт с экрана игры: корабль или миссия, размер отряда."""
        pad = {"padx": 6, "pady": 2}
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        f.columnconfigure(2, weight=1)
        self._check(f, "place_auto", T("Определять «на корабле» или «в миссии»"), 0, span=3)
        ttk.Label(f, text=T("На корабле (2-я строка)")).grid(row=1, column=0, sticky="w", **pad)
        self._entry_at(f, "state_ship", 1, 1, colspan=2, width=36)
        ttk.Label(f, text=T("В миссии (2-я строка)")).grid(row=2, column=0, sticky="w", **pad)
        self._entry_at(f, "state_mission", 2, 1, colspan=2, width=36)
        ttk.Label(f, text=T("Малая иконка: корабль | миссия")).grid(row=3, column=0, sticky="w", **pad)
        self._entry_at(f, "small_image_ship", 3, 1, width=16)
        self._entry_at(f, "small_image_mission", 3, 2, width=16)
        for i in (1, 2):
            ttk.Label(f, text=T("Кнопка %d показывать") % i).grid(row=3 + i, column=0, sticky="w", **pad)
            self._check_at(f, "b%d_on_ship" % i, T("на корабле"), 3 + i, 1)
            self._check_at(f, "b%d_on_mission" % i, T("в миссии"), 3 + i, 2)
        self._check(f, "timer_per_place", T("Таймер идёт заново при смене «корабль / миссия»"), 6, span=3)
        crow = ttk.Frame(f)
        crow.grid(row=7, column=0, columnspan=3, sticky="w", **pad)
        self._check(crow, "mission_counter", T("Счётчик миссий:"), 0, span=1)
        self.vars["mission_counter_text"] = tk.StringVar(value=self.cfg.get("mission_counter_text", ""))
        ttk.Entry(crow, textvariable=self.vars["mission_counter_text"], width=22).grid(
            row=0, column=1, padx=6)
        row2 = ttk.Frame(f)
        row2.grid(row=8, column=0, columnspan=3, sticky="w", **pad)
        ttk.Label(row2, text=T("Проверять экран раз в (сек)")).pack(side="left")
        self.vars["party_interval"] = tk.StringVar(value=str(self.cfg.get("party_interval", 8)))
        ttk.Spinbox(row2, from_=5, to=120, width=5, textvariable=self.vars["party_interval"]).pack(
            side="left", padx=6)
        ttk.Button(row2, text=T("Проверить распознавание"), command=self.check_party).pack(
            side="left", padx=(14, 0))
        ttk.Label(f, justify="left", style="Hint.TLabel",
                  text=T("Пустая иконка = общая из вкладки «В игре». {n} в счётчике = число миссий.\n"
                       "Программа смотрит на экран игры, даже если окно закрыто другими.\n"
                       "Нужен режим «Без рамки» или «Оконный».")).grid(
            row=9, column=0, columnspan=3, sticky="w", padx=6, pady=(4, 0))
        return f

    def _program_tab(self, parent):
        pad = {"padx": 6, "pady": 2}
        of = ttk.Frame(parent, padding=(6, 4))
        of.columnconfigure(0, weight=1, uniform="prog")
        of.columnconfigure(1, weight=1, uniform="prog")
        self._check_at(of, "autostart", T("Запускать вместе с Windows"), 0, 0)
        self._check_at(of, "start_minimized", T("Запускаться свёрнутой в трей"), 0, 1)
        self._check_at(of, "exit_with_game", T("Закрываться вместе с игрой"), 1, 0)
        lrow = ttk.Frame(of)
        lrow.grid(row=1, column=1, sticky="w", **pad)
        ttk.Label(lrow, text="Язык / Language").pack(side="left")
        self.vars["ui_lang"] = tk.StringVar(value=self.cfg.get("ui_lang", "auto"))
        ttk.Combobox(lrow, state="readonly", width=6, values=("auto", "ru", "en", "uk"),
                     textvariable=self.vars["ui_lang"]).pack(side="left", padx=(8, 0))

        def button(row, col, text, command, **grid):
            b = ttk.Button(of, text=text, command=command)
            b.grid(row=row, column=col, sticky="ew", **dict(pad, **grid))
            return b

        ttk.Separator(of).grid(row=2, column=0, columnspan=2, sticky="ew", padx=6, pady=4)
        button(3, 0, T("Запускаться вместе с игрой (Steam)…"), self.show_steam_dialog)
        button(3, 1, T("Автопереключение профилей…"), self.show_rules_dialog)
        button(4, 0, T("Кастомизация…"), self.show_custom_dialog)
        button(4, 1, T("Мастер настройки…"), self.show_wizard)
        button(5, 0, T("Экспорт профиля…"), self.export_profile_file)
        button(5, 1, T("Импорт профиля…"), self.import_profile_file)
        button(6, 0, T("Сохранить журнал…"), self.save_log_file)
        button(7, 0, T("Статистика…"), self.show_stats_dialog)
        button(7, 1, T("Версии программы…"), self.show_versions_dialog)
        self.assoc_btn = button(8, 0, "", self.toggle_association, columnspan=2)
        self._refresh_assoc_btn()
        button(6, 1, T("Проверить обновления") + " (v%s)" % APP_VERSION, lambda: self.check_updates(True))
        hrow = ttk.Frame(of)
        hrow.grid(row=9, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(hrow, text=T("Клавиша «Скрыть статус»")).pack(side="left")
        from .hotkey import CHOICES
        self.hotkey_box = ttk.Combobox(hrow, width=14, values=(T("Выкл"),) + CHOICES)
        self.hotkey_box.set(self.cfg.get("hotkey") or T("Выкл"))
        self.hotkey_box.pack(side="left", padx=(8, 0))
        for event in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            self.hotkey_box.bind(event, lambda _e: self.on_hotkey_chosen())
        ttk.Separator(of).grid(row=10, column=0, columnspan=2, sticky="ew", padx=6, pady=4)
        self._check_at(of, "update_check", T("Проверять при запуске"), 11, 0)
        self._check_at(of, "update_auto", T("Ставить сами (exe)"), 11, 1)
        if not HAVE_TRAY:
            ttk.Label(of, text=T("(нет pystray/pillow: значка в трее не будет, "
                               "закрытие окна выключит программу)"),
                      style="Warn.TLabel").grid(row=12, column=0, columnspan=2, sticky="w", **pad)
        return of
