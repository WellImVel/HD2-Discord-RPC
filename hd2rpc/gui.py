"""Главное окно программы: сборка вкладок, трей, сохранение настроек. Остальное лежит в ui_*.py."""
from .uicommon import *  # noqa: F401,F403
from .ui_autoswitch import AutoSwitchMixin
from .ui_gametexts import GameTextsMixin
from .ui_wizard import WizardMixin
from .ui_vrchat import VRChatTabMixin
from .ui_other import OtherTabMixin
from .ui_preview import PreviewMixin
from .ui_custom import CustomizeMixin
from .ui_install import InstallMixin
from .ui_files import FilesMixin


class App(AutoSwitchMixin, GameTextsMixin, WizardMixin, VRChatTabMixin, OtherTabMixin, PreviewMixin, CustomizeMixin, InstallMixin, FilesMixin):
    def __init__(self, start_hidden: bool, config_existed=None) -> None:
        if config_existed is None:
            config_existed = os.path.exists(config_path())
        self.config_existed = config_existed
        self.cfg = load_config()
        set_language(self.cfg.get("ui_lang", "auto"))
        self.events: "queue.Queue" = queue.Queue()
        self.tray = None
        self.status_state = (False, False)
        self.detected_other = None
        self.detected_cover = ""
        self.detected_party = None
        self.detected_ctx = None        # (место, планета, фракция) с экрана
        self.vars = {}      # строковые поля
        self.bools = {}     # галочки
        self.t = THEMES[self.cfg["theme"] if self.cfg["theme"] in THEMES else "gold"]
        self.theme_key = self.cfg["theme"] if self.cfg["theme"] in THEMES else "gold"

        self.root = tk.Tk()
        self.root.title(APP_TITLE)       # настоящее название ставит apply_titles()
        self.root.resizable(False, False)
        self.style = ttk.Style(self.root)
        try:
            self.icon48 = tk.PhotoImage(data=ICON_48_B64)
            self.icon128 = tk.PhotoImage(data=ICON_128_B64)
        except tk.TclError:
            self.icon48 = self.icon128 = None
        for key in ("app_title", "app_subtitle"):
            self.vars[key] = tk.StringVar(value=self.cfg.get(key, ""))
            self.vars[key].trace_add("write", lambda *_: self.apply_titles())
        self.bools["hd2_enabled"] = tk.BooleanVar(value=bool(self.cfg.get("hd2_enabled", True)))
        self.detected_vrc, self.detected_platform = None, ""
        self.vrc_win = None
        self.app48 = self.app128 = self.app64 = None      # значок программы (свой или стандартный)
        self.header_icon = self.icon_prev = self.theme_box = self.custom_win = None
        self._load_app_icons()
        if self.app128 is not None:
            try:
                self.root.iconphoto(True, self.app128)
            except tk.TclError:
                pass

        self._build_ui()
        self._bind_layout_keys()
        self.load_character()
        self.apply_theme(self.theme_key)
        self._place_window()

        if vrcapi.client().cookies.get("auth"):          # сохранённый ключ мог устареть: проверяем в фоне
            threading.Thread(target=lambda: (vrcapi.client().check(), self.events.put(("vrcauth", {"status": "checked"}))),
                             daemon=True).start()
        self.worker = Worker(lambda: self.cfg, self.events.put)
        self.worker.start()
        self._autoswitch_start()

        if HAVE_TRAY:
            self._start_tray()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        if start_hidden and self.tray is not None:
            self.root.withdraw()
        self.root.after(300, self._poll)
        if self.cfg.get("update_check"):
            self.root.after(4000, self.check_updates)
        if getattr(sys, "frozen", False) and self.cfg.get("autostart"):
            try:
                set_autostart(True)             # автозапуск должен вести на ту копию, что работает сейчас
            except OSError:
                pass
        if not start_hidden:
            self.root.after(700, self._maybe_install_prompt)
            self.root.after(1500, self._maybe_wizard)

    # ----- горячие клавиши на любой раскладке -----
    # Tk привязывает Ctrl+C/V/X/A к латинским буквам, поэтому на русской раскладке они не работают.
    # Смотрим на код клавиши (на Windows он не зависит от раскладки) и вызываем те же действия.
    LAYOUT_KEYS = {67: "<<Copy>>", 86: "<<Paste>>", 88: "<<Cut>>", 65: "<<SelectAll>>"}   # C V X A

    def _layout_key(self, event):
        action = self.LAYOUT_KEYS.get(event.keycode)
        if action is None or (event.keysym or "").lower() in ("c", "v", "x", "a"):
            return None                         # латиница: Tk справится сам
        widget = event.widget
        if not isinstance(widget, (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox, ttk.Spinbox)):
            return None
        widget.event_generate(action)
        return "break"

    def _bind_layout_keys(self) -> None:
        if sys.platform == "win32":
            self.root.bind_all("<Control-KeyPress>", self._layout_key, add="+")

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
        pad = {"padx": 6, "pady": 3}
        root = self.root

        # шапка
        self.header = ttk.Frame(root, padding=(14, 8))
        self.header.grid(row=0, column=0, columnspan=3, sticky="ew")
        if self.app48 is not None:
            self.header_icon = tk.Label(self.header, image=self.app48, bd=0)
            self.header_icon.grid(row=0, column=0, rowspan=2, padx=(0, 12))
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
        main = self.main = ttk.Frame(root, padding=(10, 6))
        main.grid(row=2, column=1, sticky="nsew")
        self.side = ttk.Frame(root, padding=(0, 10, 14, 10))
        self.side.grid(row=2, column=2, sticky="n")
        self._build_preview(self.side)

        # состояние одной строкой
        top = ttk.Frame(main)
        top.grid(row=0, column=0, sticky="ew", **pad)
        self.game_lbl = tk.Label(top, text=T("● Игра не запущена"), anchor="w")
        self.game_lbl.grid(row=0, column=0, sticky="w")
        self.discord_lbl = tk.Label(top, text=T("● Discord не подключён"), anchor="w")
        self.discord_lbl.grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.party_lbl = tk.Label(top, text="", anchor="w")
        self.party_lbl.grid(row=0, column=2, sticky="w", padx=(16, 0))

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
        ttk.Button(prow, text="+", width=3, command=self.profile_save_as).pack(side="left", padx=(6, 0))
        ttk.Button(prow, text="\u00d7", width=3, command=self.profile_delete).pack(side="left", padx=(4, 0))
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
                   command=self.on_close).pack(side="left", padx=8)
        if HAVE_TRAY:
            ttk.Button(btns, text=T("Выход"), command=self.quit).pack(side="left")
        self.hide_btn = ttk.Button(btns, command=self.toggle_hidden)
        self.hide_btn.pack(side="right")
        self._refresh_hide_btn()

        self.log_frame = ttk.LabelFrame(main, text=T("Журнал"))
        self.log_frame.grid(row=4, column=0, sticky="ew", **pad)
        self.log_box = tk.Text(self.log_frame, height=4, width=70, state="disabled", wrap="word",
                               relief="flat", bd=0, font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True, padx=6, pady=6)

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
        pad = {"padx": 8, "pady": 4}
        of = ttk.Frame(parent, padding=6)
        self._check(of, "autostart", T("Запускать вместе с Windows"), 0)
        self._check(of, "start_minimized", T("Запускаться свёрнутой в трей"), 1)
        self._check(of, "exit_with_game", T("Закрываться вместе с игрой"), 2)
        r3 = ttk.Frame(of)
        r3.grid(row=3, column=0, columnspan=2, sticky="w", **pad)
        ttk.Button(r3, text=T("Запускаться вместе с игрой (Steam)…"), command=self.show_steam_dialog).pack(side="left")
        ttk.Button(r3, text=T("Автопереключение профилей…"), command=self.show_rules_dialog).pack(side="left", padx=8)
        r4 = ttk.Frame(of)
        r4.grid(row=4, column=0, columnspan=2, sticky="w", **pad)
        ttk.Button(r4, text=T("Кастомизация…"), command=self.show_custom_dialog).pack(side="left")
        ttk.Button(r4, text=T("Мастер настройки…"), command=self.show_wizard).pack(side="left", padx=8)
        lrow = ttk.Frame(of)
        lrow.grid(row=5, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(lrow, text="Язык / Language").pack(side="left")
        self.vars["ui_lang"] = tk.StringVar(value=self.cfg.get("ui_lang", "auto"))
        ttk.Combobox(lrow, state="readonly", width=8, values=("auto", "ru", "en"),
                     textvariable=self.vars["ui_lang"]).pack(side="left", padx=(10, 0))
        trow = ttk.Frame(of)
        trow.grid(row=6, column=0, columnspan=2, sticky="w", **pad)
        ttk.Button(trow, text=T("Экспорт профиля…"), command=self.export_profile_file).pack(side="left")
        ttk.Button(trow, text=T("Импорт профиля…"), command=self.import_profile_file).pack(side="left", padx=8)
        ttk.Button(trow, text=T("Сохранить журнал…"), command=self.save_log_file).pack(side="left")
        urow = ttk.Frame(of)
        urow.grid(row=7, column=0, columnspan=2, sticky="w", **pad)
        self._check(urow, "update_check", T("Проверять при запуске"), 0, span=1)
        self._check_at(urow, "update_auto", T("Ставить сами (exe)"), 0, 1)
        ttk.Button(urow, text=T("Проверить обновления") + " (v%s)" % APP_VERSION,
                   command=lambda: self.check_updates(True)).grid(row=0, column=2, padx=8)
        if not HAVE_TRAY:
            ttk.Label(of, text=T("(нет pystray/pillow: значка в трее не будет, "
                               "закрытие окна выключит программу)"),
                      style="Warn.TLabel").grid(row=8, column=0, columnspan=2, sticky="w", **pad)
        return of

    # ----- тема -----
    def _on_theme_selected(self, _event=None) -> None:
        if self.theme_box is None:
            return
        key = {T(t["name"]): k for k, t in THEMES.items()}.get(self.theme_box.get())
        if key:
            self.apply_theme(key)

    def apply_theme(self, key: str) -> None:
        t = THEMES.get(key, THEMES["gold"])
        self.t, self.theme_key = t, key if key in THEMES else "gold"
        st = self.style
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        self.root.configure(bg=t["bg"])
        st.configure(".", background=t["bg"], foreground=t["fg"], fieldbackground=t["entry"],
                     bordercolor=t["border"], lightcolor=t["border"], darkcolor=t["border"],
                     troughcolor=t["entry"], focuscolor=t["accent"], insertcolor=t["fg"],
                     font=("Segoe UI", 10))
        st.configure("TFrame", background=t["bg"])
        st.configure("TLabel", background=t["bg"], foreground=t["fg"])
        st.configure("Title.TLabel", background=t["bg"], foreground=t["accent"],
                     font=("Segoe UI Semibold", 16))
        st.configure("Sub.TLabel", background=t["bg"], foreground=t["muted"])
        st.configure("Warn.TLabel", background=t["bg"], foreground=t["accent2"])
        st.configure("Hint.TLabel", background=t["bg"], foreground=t["muted"], font=("Segoe UI", 8))
        st.configure("TLabelframe", background=t["bg"], bordercolor=t["border"])
        st.configure("TLabelframe.Label", background=t["bg"], foreground=t["accent"],
                     font=("Segoe UI Semibold", 10))
        st.configure("TCheckbutton", background=t["bg"], foreground=t["fg"],
                     indicatorbackground=t["entry"], indicatorforeground=t["accent"])
        st.map("TCheckbutton", background=[("active", t["bg"])],
               foreground=[("active", t["accent"])],
               indicatorbackground=[("pressed", t["border"]), ("active", t["entry"])])
        st.configure("TButton", background=t["btn"], foreground=t["fg"], bordercolor=t["border"],
                     padding=(10, 4))
        st.map("TButton", background=[("pressed", t["accent2"]), ("active", t["accent"])],
               foreground=[("active", t["accent_fg"]), ("pressed", t["accent_fg"])])
        st.configure("Accent.TButton", background=t["accent"], foreground=t["accent_fg"],
                     font=("Segoe UI Semibold", 10))
        st.map("Accent.TButton", background=[("pressed", t["accent2"]), ("active", t["accent2"])],
               foreground=[("active", t["accent_fg"])])
        st.configure("TNotebook", background=t["bg"], bordercolor=t["border"], tabmargins=(2, 4, 2, 0))
        st.configure("TNotebook.Tab", background=t["btn"], foreground=t["muted"],
                     padding=(10, 5), bordercolor=t["border"])
        st.map("TNotebook.Tab", background=[("selected", t["bg"]), ("active", t["border"])],
               foreground=[("selected", t["accent"]), ("active", t["fg"])])
        st.configure("TSpinbox", fieldbackground=t["entry"], foreground=t["fg"],
                     background=t["btn"], arrowcolor=t["accent"], bordercolor=t["border"],
                     insertcolor=t["fg"])
        st.configure("TEntry", fieldbackground=t["entry"], foreground=t["fg"],
                     insertcolor=t["fg"], bordercolor=t["border"])
        st.map("TEntry", fieldbackground=[("readonly", t["entry"])],
               bordercolor=[("focus", t["accent"])])
        st.configure("TCombobox", fieldbackground=t["entry"], background=t["btn"],
                     foreground=t["fg"], arrowcolor=t["accent"], bordercolor=t["border"],
                     selectbackground=t["entry"], selectforeground=t["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", t["entry"])],
               foreground=[("readonly", t["fg"])], bordercolor=[("focus", t["accent"])])
        st.configure("Treeview", background=t["entry"], fieldbackground=t["entry"], foreground=t["fg"],
                     bordercolor=t["border"], lightcolor=t["border"], darkcolor=t["border"],
                     rowheight=24, borderwidth=1)
        st.map("Treeview", background=[("selected", t["accent"])], foreground=[("selected", t["accent_fg"])])
        st.configure("Treeview.Heading", background=t["btn"], foreground=t["accent"], relief="flat",
                     bordercolor=t["border"], padding=(6, 4), font=("Segoe UI Semibold", 9))
        st.map("Treeview.Heading", background=[("active", t["border"])])
        st.configure("Vertical.TScrollbar", background=t["btn"], troughcolor=t["bg"], bordercolor=t["border"],
                     arrowcolor=t["accent"], lightcolor=t["btn"], darkcolor=t["btn"])
        st.map("Vertical.TScrollbar", background=[("active", t["border"])])
        self.root.option_add("*TCombobox*Listbox.background", t["entry"])
        self.root.option_add("*TCombobox*Listbox.foreground", t["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", t["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", t["accent_fg"])

        self.stripe.configure(bg=t["bg"])
        self.stripe_a.configure(bg=t["accent"])
        self.stripe_b.configure(bg=t["accent2"])
        if self.header_icon is not None:
            self.header_icon.configure(bg=t["bg"])
        self.char_lbl.configure(bg=t["bg"])
        self.log_box.configure(bg=t["log_bg"], fg=t["fg"], insertbackground=t["fg"],
                               highlightthickness=1, highlightbackground=t["border"],
                               highlightcolor=t["border"])
        for box in (getattr(self, "other_text", None), getattr(self, "ignore_text", None)):
            if box is not None:
                self._style_text(box)
        self.game_lbl.configure(bg=t["bg"])
        self.discord_lbl.configure(bg=t["bg"])
        self.party_lbl.configure(bg=t["bg"], fg=t["muted"])
        self.refresh_status()
        self.refresh_preview()
        if self.theme_box is not None and self.theme_box.get() != T(t["name"]):
            self.theme_box.set(T(t["name"]))
        if self.custom_win is not None:
            self.custom_win.configure(bg=t["bg"])
            if self.icon_prev is not None:
                self.icon_prev.configure(bg=t["entry"])

    PLACE_NAMES = {"ship": "Корабль", "mission": "Миссия"}

    def refresh_status(self) -> None:
        game, discord = self.status_state
        t = self.t
        parts = []
        if game and self.bools.get("party_auto") is not None and self.bools["party_auto"].get():
            parts.append(T("отряд: %s") % (self.detected_party if self.detected_party else "?"))
        if game and self.detected_ctx:
            place, missions = self.detected_ctx
            if place:
                parts.append(T(self.PLACE_NAMES.get(place, place)))
            if missions:
                parts.append(T("миссий: %d") % missions)
        self.party_lbl.configure(text=("● " + " · ".join(parts)) if parts else "",
                                 fg=t["ok"] if parts else t["muted"])
        self.game_lbl.configure(text=T("● Игра запущена") if game else T("● Игра не запущена"),
                                fg=t["ok"] if game else t["muted"])
        if self.cfg.get("status_hidden"):
            self.discord_lbl.configure(text=T("● Статус скрыт"), fg=t["accent2"])
        else:
            self.discord_lbl.configure(text=T("● Discord подключён") if discord else T("● Discord не подключён"),
                                       fg=t["ok"] if discord else t["muted"])

    # ----- журнал и события -----
    def _log_to_file(self, line: str) -> None:
        """Дублирует журнал в файл (рядом с настройками), чтобы после вылета было что присылать."""
        try:
            path = os.path.join(os.path.dirname(config_path()), "log.txt")
            if os.path.exists(path) and os.path.getsize(path) > 300_000:
                os.replace(path, path + ".old")
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def log(self, text: str) -> None:
        self._log_to_file(time.strftime("%Y-%m-%d %H:%M:%S  ") + text)
        self.log_box.configure(state="normal")
        self.log_box.insert("end", time.strftime("%H:%M:%S  ") + text + "\n")
        lines = int(self.log_box.index("end-1c").split(".")[0])
        if lines > 200:
            self.log_box.delete("1.0", "%d.0" % (lines - 200))
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _poll(self) -> None:
        try:
            while True:
                ev = self.events.get_nowait()
                if ev[0] == "exit":
                    self.quit()
                    return
                if ev[0] == "log":
                    self.log(ev[1])
                elif ev[0] == "status":
                    self.status_state = (ev[1], ev[2])
                    self.refresh_status()
                elif ev[0] == "party":
                    self.detected_party = ev[1]
                    self.refresh_status()
                    self.refresh_preview()
                elif ev[0] == "other":
                    if ev[1] != self.detected_other:
                        self.detected_cover, self.cover_photo = "", None
                    self.detected_other = ev[1]
                    self.refresh_preview()
                elif ev[0] == "sent":
                    self.sent_start[{"game": "", "idle": "idle_", "other": "other_", "vrchat": "vrc_"}[ev[1]]] = ev[2]
                    self.refresh_preview()
                elif ev[0] == "autoscan":
                    self._auto_scanning = False
                    self.autoswitch_apply(ev[1])
                elif ev[0] == "vrcauth":
                    self._on_vrc_auth(ev[1])
                elif ev[0] == "vrchat":
                    self.detected_vrc, self.detected_platform = ev[1], ev[2]
                    self._refresh_vrc_status()
                    self.refresh_preview()
                elif ev[0] == "assetimg":
                    self.asset_pending.discard((ev[1], ev[2]))
                    self.asset_bytes[(ev[1], ev[2])] = ev[3] or b""
                    self.refresh_preview()
                elif ev[0] == "cover":
                    if ev[1] == self.detected_other:
                        self.detected_cover = ev[2]
                        self._load_cover(ev[2])
                elif ev[0] == "coverimg":
                    self._set_cover_image(ev[1])
                elif ev[0] == "games":
                    self._refresh_games_info()
                    self.log(T("Каталог игр: ошибка: %s") % ev[2] if ev[2]
                             else T("Каталог игр загружен: %d программ") % ev[1])
                elif ev[0] == "update_ready":
                    self._on_update_ready(*ev[1:])
                    return
                elif ev[0] == "update":
                    self._on_update_result(*ev[1:])
                elif ev[0] == "screen":
                    self.detected_ctx = ev[1]           # (место, миссий) или None
                    self.refresh_status()
                    self.refresh_preview()
        except queue.Empty:
            pass
        self.root.after(300, self._poll)

    # ----- действия -----
    def save(self) -> bool:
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
                                           "Restart the program to change the language.")
        return True

    # ----- профили -----
    def refresh_profiles(self) -> None:
        names = list(self.cfg.get("profiles", {}))
        self.profile_box.configure(values=names)
        self.profile_box.set(self.cfg.get("active_profile") or (names[0] if names else ""))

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

    # ----- проверка распознавания -----
    def _check_screen(self, game, only_window=False):
        """Один замер: отряд и место. Снимок для проверки лежит рядом с настройками (debug_squad.png).
        only_window: ничего не писать, если игру не удалось снять напрямую (дальше сработает запасной путь).
        Возвращает способ снимка или None."""
        folder = os.path.dirname(config_path())
        det = PartyDetector()
        n = det.read(game.pid, self.log if not only_window else (lambda _t: None),
                     debug_path=os.path.join(folder, "debug_squad.png"))
        method, place = det.method, det.place_raw
        det.close()
        if n is None or (only_window and method != "window"):
            return None
        self.log(T("Проверка (%s): отряд %d, место: %s. Снимок: %s") % (
            {"window": T("окно игры"), "screen": T("снимок экрана")}.get(method, "?"), n,
            {"ship": T("корабль"), "mission": T("миссия")}.get(place, T("не определено")), folder))
        return method

    def check_party(self) -> None:
        """Пробный замер для настройки. Если окно игры снимается напрямую, ничего прятать не нужно;
        иначе окно программы скрывается на пару секунд, а игра выходит вперёд."""
        game = find_game()
        if game is None:
            self.log(T("Проверка: игра не запущена"))
            return
        if HAVE_WGC and self._check_screen(game, only_window=True) == "window":
            return
        self.log(T("Проверка: окно программы скроется на пару секунд, игра выйдет вперёд"))
        self.root.update_idletasks()
        self.root.withdraw()
        if not bring_game_to_front(game.pid):
            self.root.deiconify()
            self.log(T("Проверка: окно игры не найдено"))
            return

        def finish() -> None:
            try:
                self._check_screen(game)
            finally:
                self.root.deiconify()

        self.root.after(2000, finish)

    def on_close(self) -> None:
        if self.tray is not None:
            self.root.withdraw()
        else:
            self.quit()

    def show(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def quit(self) -> None:
        self.worker.stop_event.set()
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
                                 checked=lambda item: bool(self.cfg.get("status_hidden"))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(T("Выход"), on_ui(self.quit)),
            )
            self.tray = pystray.Icon(APP_NAME, tray_image(), self.window_title(), menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None

    def run(self) -> None:
        self.root.mainloop()
