"""Окно настроек, трей, темы."""
import base64
import io
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from .deps import Image, ImageDraw, HAVE_PIL, HAVE_WGC, pystray, HAVE_TRAY
from .assets import ICON_128_B64, ICON_48_B64
from .games import download_known, load_known, parse_manual
from .library import exe_for, list_programs
from .appassets import asset_ids, fetch_asset
from . import appicon
from .covers import download_image
from .installer import APP_FOLDER, copy_program, create_shortcut, default_install_dir, launch_after_exit, prompt_mode, same_path
from .config import DEFAULT_HEADER, UPDATE_SOURCE, APP_NAME, APP_TITLE, APP_VERSION, DEFAULT_PROFILE, PROFILE_KEYS, apply_profile, config_path, ensure_profiles, launch_command, load_config, profile_snapshot, save_config, set_autostart
from .i18n import T, set_language
from .worker import Worker, find_game
from .presence import presence_args
from . import vrcapi
from .vrchat import default_log_dir, is_hidden, vrchat_args
from .detect import PartyDetector, bring_game_to_front
from .updates import can_self_update, download_exe, fetch_update_info, is_newer, schedule_replace

# ---------------- Окно ----------------

TEXT_FIELDS = [
    ("name", "Название («Играет в …»)"),
    ("details", "Первая строка"),
    ("state", "Вторая строка"),
    ("large_image", "Большая картинка (ключ)"),
    ("large_text", "Подсказка большой"),
    ("small_image", "Малая картинка (ключ)"),
    ("small_text", "Подсказка малой"),
]

# Палитры. Цвета взяты с референсов персонажа:
#   gold     - белый/чёрный/золотой с оранжевыми плавниками
#   graffiti - тёмно-синий с розовой и голубой краской, терракотовые крылья
#   crimson  - чёрно-малиновая, под иконку программы
THEMES = {
    "gold": {
        "name": "Белая с золотом",
        "bg": "#16161a", "panel": "#1f1f25", "fg": "#f4f1ea", "muted": "#8d8a83",
        "accent": "#f2b705", "accent2": "#e9701c", "accent_fg": "#16161a",
        "entry": "#2a2a32", "btn": "#2a2a32", "border": "#3a3a44",
        "ok": "#7bd88f", "log_bg": "#111114",
    },
    "graffiti": {
        "name": "Граффити",
        "bg": "#1c1d2e", "panel": "#25263a", "fg": "#efe9e4", "muted": "#8f8aa0",
        "accent": "#e0467c", "accent2": "#3e8fd0", "accent_fg": "#ffffff",
        "entry": "#2f3050", "btn": "#2f3050", "border": "#44466a",
        "ok": "#5fd3a0", "log_bg": "#15162a",
    },
    # красно-чёрная, под иконку: малиновый фон иконки, чёрный мех, красные глаза
    "crimson": {
        "name": "Малиновая ночь",
        "bg": "#16101a", "panel": "#201522", "fg": "#f3e7eb", "muted": "#9b8590",
        "accent": "#e2415f", "accent2": "#ff7a8c", "accent_fg": "#ffffff",
        "entry": "#2c1d2f", "btn": "#2c1d2f", "border": "#4d2c40",
        "ok": "#6fd6a0", "log_bg": "#100a13",
    },
}
THEME_BY_NAME = {t["name"]: key for key, t in THEMES.items()}



CHAR_STORE = (1400, 1400)   # во сколько пикселей храним выбранную картинку персонажа
CHAR_MAX_W = 520            # самая широкая картинка в окне (дальше окно слишком широкое)


def tray_image():
    custom = appicon.load_custom()
    if custom is not None:
        return custom
    return Image.open(io.BytesIO(base64.b64decode(ICON_128_B64))).convert("RGBA")


def character_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "character.png")


class App:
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

    def _vrchat_tab(self, parent):
        """VRChat: мир, тип инстанса и игроки в Discord (по логу игры, как в VRCX)."""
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
        self._check_at(f, "vrc_world_image", T("Картинка мира (нужен вход)"), 4, 0)
        lrow = ttk.Frame(f)
        lrow.grid(row=4, column=1, sticky="w", **pad)
        self.vrc_login_lbl = ttk.Label(lrow, text="", style="Sub.TLabel")
        self.vrc_login_lbl.pack(side="left", padx=(0, 8))
        self.vrc_login_btn = ttk.Button(lrow, text=T("Войти…"), command=self.vrc_login_dialog)
        self.vrc_login_btn.pack(side="left")
        self._entry(f, "vrc_large_image", T("Своя картинка: ключ или ссылка"), 5, width=30)
        row = ttk.Frame(f)
        row.grid(row=6, column=0, columnspan=2, sticky="ew", **pad)
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text=T("Папка логов VRChat")).grid(row=0, column=0, sticky="w")
        self.vars["vrc_log_dir"] = tk.StringVar(value=str(self.cfg.get("vrc_log_dir", "")))
        ttk.Entry(row, textvariable=self.vars["vrc_log_dir"]).grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Button(row, text=T("Выбрать…"), command=self.choose_vrc_dir).grid(row=0, column=2)
        self.vrc_status = ttk.Label(f, text="", style="Sub.TLabel", wraplength=560, justify="left")
        self.vrc_status.grid(row=7, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(f, style="Hint.TLabel", justify="left", wraplength=560, text=T(
            "Читается лог VRChat, память игры и аккаунт не нужны. Название мира в приватных инстансах "
            "(Invite, Invite+, Group) скрыто, пока не включено. Кнопка видна только публичным инстансам. "
            "Картинка мира и максимум игроков берутся из аккаунта VRChat, как в VRCX: это по желанию. "
            "Папка по умолчанию: ") + default_log_dir()).grid(row=8, column=0, columnspan=2, sticky="w", **pad)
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
            "Нужно только ради картинки мира и максимума игроков. Используется неофициальный API VRChat, как у VRCX: "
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
        elif self.detected_vrc is None:
            text = T("Сейчас: VRChat запущена, мир не определён (меню или загрузка)")
        else:
            v = self.detected_vrc
            text = T("Сейчас: %s · %s #%s · игроков: %d") % (v["world_name"] or "?", v["type"], v["number"], v["players"])
        self.vrc_status.configure(text=text)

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

    def _other_tab(self, parent):
        """Любая игра, кроме Helldivers 2: название берётся из процесса."""
        pad = {"padx": 6, "pady": 2}
        f = ttk.Frame(parent, padding=(6, 4))
        f.columnconfigure(1, weight=1)
        self._check(f, "other_enabled", T("Показывать другие игры (когда Helldivers 2 не запущена)"), 0)
        self._check(f, "other_known", T("Узнавать игры по каталогу Discord"), 1)
        row = ttk.Frame(f)
        row.grid(row=2, column=0, columnspan=2, sticky="w", **pad)
        ttk.Button(row, text=T("Скачать / обновить каталог"), command=self.download_games).pack(side="left")
        self.games_info = ttk.Label(row, text="", style="Sub.TLabel")
        self.games_info.pack(side="left", padx=8)
        lists = ttk.Frame(f)
        lists.grid(row=3, column=0, columnspan=2, sticky="ew", **pad)
        lists.columnconfigure(0, weight=1)
        lists.columnconfigure(1, weight=1)
        for col, (kind, label) in enumerate((("manual", T("Свой список")),
                                             ("ignore", T("Не считать играми")))):
            head = ttk.Frame(lists)
            head.grid(row=0, column=col, sticky="ew", padx=(8 if col else 0, 0))
            ttk.Label(head, text=label).pack(side="left")
            ttk.Button(head, text=T("Выбрать…"), command=lambda k=kind: self.pick_programs(k)).pack(
                side="right")
        self.other_text = tk.Text(lists, height=3, width=30, wrap="none", relief="flat", bd=0,
                                  font=("Consolas", 9))
        self.other_text.grid(row=1, column=0, sticky="ew")
        self.other_text.insert("1.0", self.cfg.get("other_games", ""))
        self.other_text.bind("<KeyRelease>", lambda _e: self.refresh_preview())
        self.ignore_text = tk.Text(lists, height=3, width=30, wrap="none", relief="flat", bd=0,
                                   font=("Consolas", 9))
        self.ignore_text.grid(row=1, column=1, sticky="ew", padx=(8, 0))
        self.ignore_text.insert("1.0", self.cfg.get("other_ignore", ""))
        self._entry(f, "other_details", T("Первая строка ({game} = игра)"), 5, width=36)
        self._entry(f, "other_state", T("Вторая строка"), 6, width=36)
        ttk.Label(f, text=T("Большая картинка: ключ | подсказка")).grid(row=7, column=0, sticky="w", **pad)
        imgrow = ttk.Frame(f)
        imgrow.grid(row=7, column=1, sticky="w")
        for col, key in enumerate(("other_large_image", "other_large_text")):
            self.vars[key] = tk.StringVar(value=str(self.cfg.get(key, "")))
            ttk.Entry(imgrow, textvariable=self.vars[key], width=17).grid(row=0, column=col, padx=6)
        self._check_at(f, "other_show_timer", T("Показывать время игры"), 8, 0)
        self._check_at(f, "other_cover", T("Брать обложку игры (Steam)"), 8, 1)
        self._check(f, "other_auto", T("Угадывать игры по папкам Steam / Epic / GOG, если их нет в каталоге"), 9)
        self._refresh_games_info()
        return f

    def pick_programs(self, kind: str) -> None:
        """Окно со списком программ из Steam / Epic / GOG и запущенных игр: отметить вместо ручного ввода."""
        items = list_programs()
        dlg = tk.Toplevel(self.root)
        dlg.title(T("Выбор программ"))
        dlg.configure(bg=self.t["bg"])
        dlg.transient(self.root)
        dlg.geometry("+%d+%d" % (self.root.winfo_rootx() + 40, self.root.winfo_rooty() + 40))
        top = ttk.Frame(dlg, padding=8)
        top.pack(fill="both", expand=True)
        ttk.Label(top, text=T("Выберите программы (Ctrl или Shift для нескольких):")).pack(anchor="w")
        flt = tk.StringVar()
        ttk.Entry(top, textvariable=flt).pack(fill="x", pady=4)
        tv = ttk.Treeview(top, columns=("src", "run"), selectmode="extended", height=12)
        tv.heading("#0", text=T("Название"))
        tv.heading("src", text=T("Сервис"))
        tv.heading("run", text=T("Сейчас"))
        tv.column("#0", width=300)
        tv.column("src", width=70, anchor="center")
        tv.column("run", width=80, anchor="center")
        sb = ttk.Scrollbar(top, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        shown = {}

        def fill(*_a) -> None:
            tv.delete(*tv.get_children())
            shown.clear()
            q = flt.get().strip().lower()
            for it in items:
                if q and q not in it["name"].lower():
                    continue
                iid = tv.insert("", "end", text=it["name"],
                                values=(it.get("source") or "", T("запущено") if it.get("running") else ""))
                shown[iid] = it

        def ok() -> None:
            chosen = [shown[i] for i in tv.selection() if i in shown]
            dlg.destroy()
            self._apply_picked(kind, chosen)

        flt.trace_add("write", fill)
        fill()
        bar = ttk.Frame(dlg, padding=(8, 0, 8, 8))
        bar.pack(fill="x")
        ttk.Button(bar, text=T("Добавить выбранные"), command=ok, style="Accent.TButton").pack(side="left")
        ttk.Button(bar, text=T("Отмена"), command=dlg.destroy).pack(side="left", padx=8)
        if not items:
            ttk.Label(bar, text=T("Ничего не найдено (Steam / Epic / GOG и запущенные игры)"),
                      style="Warn.TLabel").pack(side="left")
        dlg.grab_set()

    def _apply_picked(self, kind: str, chosen: list) -> None:
        box = self.ignore_text if kind == "ignore" else self.other_text
        have = {ln.strip().lower() for ln in box.get("1.0", "end").splitlines()}
        lines = []
        for it in chosen:
            if kind == "ignore":
                line = it["name"]
            else:
                exe = exe_for(it)
                if not exe:
                    self.log(T("Не нашёл exe для «%s», впишите вручную") % it["name"])
                    continue
                line = "%s = %s" % (exe, it["name"])
            if line.lower() not in have:
                lines.append(line)
                have.add(line.lower())
        if lines:
            text = box.get("1.0", "end").rstrip("\n")
            box.delete("1.0", "end")
            box.insert("1.0", (text + "\n" if text else "") + "\n".join(lines))
            self.refresh_preview()

    def _asset_photo(self, cid: str, key: str, size: int, circle: bool):
        """Картинка по ключу из приложения Discord для предпросмотра (грузится в фоне, пока None)."""
        if not cid.isdigit() or not HAVE_PIL:
            return None
        k = (cid, key)
        if k in self.asset_bytes:
            data = self.asset_bytes[k]
            if not data:
                return None
            pk = (cid, key, size, circle)
            if pk not in self.asset_photos:
                try:
                    im = Image.open(io.BytesIO(data)).convert("RGBA")
                    w, h = im.size
                    side = min(w, h)
                    im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
                    im = im.resize((size, size), Image.LANCZOS)
                    if circle:
                        mask = Image.new("L", (size * 4, size * 4), 0)
                        ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
                        im.putalpha(mask.resize((size, size), Image.LANCZOS))
                    buf = io.BytesIO()
                    im.save(buf, "PNG")
                    self.asset_photos[pk] = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
                except Exception:
                    self.asset_photos[pk] = None
            return self.asset_photos[pk]
        if k not in self.asset_pending:
            self.asset_pending.add(k)

            def work() -> None:
                data = None
                try:
                    ids = self.asset_ids_cache.get(cid)
                    if ids is None:
                        ids = self.asset_ids_cache[cid] = asset_ids(cid)
                    data = fetch_asset(cid, key, ids)
                except Exception:
                    data = None
                self.events.put(("assetimg", cid, key, data))

            threading.Thread(target=work, daemon=True).start()
        return None

    def _load_cover(self, url: str) -> None:
        """Качает обложку в фоне для предпросмотра."""
        self.cover_photo = None
        if not url or not HAVE_PIL:
            self.refresh_preview()
            return

        def work() -> None:
            try:
                self.events.put(("coverimg", download_image(url)))
            except Exception:
                self.events.put(("coverimg", b""))

        threading.Thread(target=work, daemon=True).start()

    def _set_cover_image(self, data: bytes) -> None:
        self.cover_photo = None
        if data and HAVE_PIL:
            try:
                im = Image.open(io.BytesIO(data)).convert("RGB")
                w, h = im.size
                side = min(w, h)                                    # по центру, как обрежет Discord
                im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
                im = im.resize((72, 72), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG")
                self.cover_photo = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
            except Exception:
                self.cover_photo = None
        self.refresh_preview()

    def _style_text(self, box) -> None:
        """Многострочное поле в цвет темы (как обычные поля ввода)."""
        t = self.t
        box.configure(bg=t["entry"], fg=t["fg"], insertbackground=t["fg"], selectbackground=t["accent"],
                      selectforeground=t["accent_fg"], relief="flat", bd=0, padx=6, pady=4,
                      highlightthickness=1, highlightbackground=t["border"], highlightcolor=t["accent"],
                      font=("Segoe UI", 9))

    def _refresh_games_info(self) -> None:
        n = len(load_known())
        self.games_info.configure(text=(T("В каталоге: %d программ") % n) if n else T("Каталог не скачан"))

    def download_games(self) -> None:
        self.games_info.configure(text=T("Скачиваю..."))

        def work() -> None:
            try:
                n = download_known()
                self.events.put(("games", n, None))
            except Exception as e:
                self.events.put(("games", 0, str(e)))

        threading.Thread(target=work, daemon=True).start()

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
        ttk.Button(of, text=T("Запускаться вместе с игрой (Steam)…"),
                   command=self.show_steam_dialog).grid(row=3, column=0, columnspan=2, sticky="w", **pad)

        ttk.Button(of, text=T("Кастомизация…"), command=self.show_custom_dialog).grid(
            row=4, column=0, columnspan=2, sticky="w", **pad)
        lrow = ttk.Frame(of)
        lrow.grid(row=5, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(lrow, text="Язык / Language").pack(side="left")
        self.vars["ui_lang"] = tk.StringVar(value=self.cfg.get("ui_lang", "auto"))
        ttk.Combobox(lrow, state="readonly", width=8, values=("auto", "ru", "en"),
                     textvariable=self.vars["ui_lang"]).pack(side="left", padx=(10, 0))
        urow = ttk.Frame(of)
        urow.grid(row=6, column=0, columnspan=2, sticky="w", **pad)
        self._check(urow, "update_check", T("Проверять при запуске"), 0, span=1)
        self._check_at(urow, "update_auto", T("Ставить сами (exe)"), 0, 1)
        ttk.Button(urow, text=T("Проверить обновления") + " (v%s)" % APP_VERSION,
                   command=lambda: self.check_updates(True)).grid(row=0, column=2, padx=8)
        if not HAVE_TRAY:
            ttk.Label(of, text=T("(нет pystray/pillow: значка в трее не будет, "
                               "закрытие окна выключит программу)"),
                      style="Warn.TLabel").grid(row=7, column=0, columnspan=2, sticky="w", **pad)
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

    # ----- предпросмотр -----
    def _build_preview(self, parent) -> None:
        self.pv_frame = ttk.LabelFrame(parent, text=T("Предпросмотр: так увидят другие"))
        self.pv_frame.pack(fill="x")
        card = self.pv_card = tk.Frame(self.pv_frame, bd=0, highlightthickness=1)
        card.pack(fill="x", padx=8, pady=8)
        self.pv_spacer = tk.Frame(card, width=340, height=1, bd=0)   # минимальная ширина карточки
        self.pv_spacer.pack()
        self.pv_head = tk.Label(card, text=T("Играет в"), anchor="w", font=("Segoe UI Semibold", 9))
        self.pv_head.pack(fill="x", padx=12, pady=(10, 8))
        self.pv_row = tk.Frame(card, bd=0)
        self.pv_row.pack(fill="x", padx=12)
        self.pv_img = tk.Canvas(self.pv_row, width=72, height=72, bd=0, highlightthickness=0)
        self.pv_img.pack(side="left", anchor="n")
        self.pv_col = tk.Frame(self.pv_row, bd=0)
        self.pv_col.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.pv_name = tk.Label(self.pv_col, anchor="w", justify="left", wraplength=214,
                                font=("Segoe UI Semibold", 11))
        self.pv_details = tk.Label(self.pv_col, anchor="w", justify="left", wraplength=214,
                                   font=("Segoe UI", 10))
        self.pv_state = tk.Label(self.pv_col, anchor="w", justify="left", wraplength=214,
                                 font=("Segoe UI", 10))
        self.pv_time = tk.Label(self.pv_col, anchor="w", font=("Segoe UI Semibold", 10))
        self.pv_btns = tk.Frame(card, bd=0)
        self.pv_btns.pack(fill="x", padx=12, pady=(10, 0))
        self.pv_btn_labels = [tk.Label(self.pv_btns, width=30, pady=6, bd=0, font=("Segoe UI Semibold", 10))
                              for _ in range(2)]
        self.pv_warn = tk.Label(card, anchor="w", justify="left", wraplength=310,
                                font=("Segoe UI", 8))
        self.pv_hint = tk.Label(card, anchor="w", justify="left", wraplength=310,
                                font=("Segoe UI", 8),
                                text=T("Кнопки видят только другие люди: в своём профиле вы их не увидите."))
        self.pv_hint.pack(fill="x", padx=12, pady=(10, 10))
        self.cover_photo = None         # настоящая обложка игры (если нашли)
        self.pv_t0 = time.time()
        self.pv_start = self.pv_t0      # с какого момента считать время в предпросмотре
        self.sent_start = {}            # prefix -> время старта, которое реально отправлено в Discord
        self.asset_bytes = {}           # (id приложения, ключ) -> PNG из Discord (None = нет такой картинки)
        self.asset_ids_cache = {}       # id приложения -> {ключ: id файла}
        self.asset_pending = set()
        self.asset_photos = {}
        self.pv_timer = False
        self.pv_prefix = ""
        self._tick_preview()

    def current_cfg(self) -> dict:
        """Настройки так, как они сейчас в полях окна (ещё не обязательно сохранённые)."""
        cfg = dict(self.cfg)
        for key, var in self.vars.items():
            cfg[key] = var.get().strip()
        for key, var in self.bools.items():
            cfg[key] = var.get()
        if hasattr(self, "other_text"):
            cfg["other_games"] = self.other_text.get("1.0", "end").strip()
            cfg["other_ignore"] = self.ignore_text.get("1.0", "end").strip()
        for key, default in (("party_current", 1), ("party_max", 4)):
            try:
                cfg[key] = int(self.vars[key].get())
            except (ValueError, KeyError):
                cfg[key] = default
        if cfg.get("party_auto") and self.detected_party:
            cfg["party_current"] = self.detected_party
            cfg["party_max"] = max(cfg["party_max"], self.detected_party)
        return cfg

    @staticmethod
    def _fmt_elapsed(sec: int) -> str:
        h, rem = divmod(max(sec, 0), 3600)
        m, s = divmod(rem, 60)
        return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)     # как в Discord

    def _tick_preview(self) -> None:
        if self.pv_timer:
            self.pv_time.configure(text="\U0001F3AE " + self._fmt_elapsed(int(time.time() - self.pv_start)))
        self.root.after(1000, self._tick_preview)

    def refresh_preview(self) -> None:
        if not hasattr(self, "pv_card"):
            return
        t = self.t
        nb = getattr(self, "nb", None)
        if nb is not None:
            try:                                # на остальных вкладках оставляем прошлый профиль
                self.pv_prefix = self.tab_prefix.get(nb.select(), self.pv_prefix)
            except tk.TclError:
                pass
        if self.pv_prefix == "" and not self.bools["hd2_enabled"].get():
            self.pv_prefix = "idle_"
        prefix = self.pv_prefix
        cfg = self.current_cfg()
        ctx = None
        sample = False
        if prefix == "":
            ctx = {"place": None, "missions": 0}
            if self.detected_ctx and self.status_state[0]:
                ctx["place"], ctx["missions"] = self.detected_ctx
            elif cfg.get("place_auto") or cfg.get("mission_counter"):
                ctx = {"place": "mission", "missions": 3}      # пример для показа
                sample = True
        if prefix == "other_":
            sample = False
            ctx = {"cover": self.detected_cover if self.detected_other else "",
                   "game": self.detected_other
                   or (parse_manual(cfg.get("other_games", "")) or {"": "Elden Ring"}).popitem()[1]}
        self.pv_start = self.sent_start.get(prefix) or self.pv_t0   # то же время, что ушло в Discord
        if prefix == "vrc_":
            running = self.detected_other == "VRChat"
            snap = self.detected_vrc if running else self.VRC_SAMPLE
            sample = not running
            if running and snap and cfg.get("vrc_world_image") and not is_hidden(cfg, snap):
                info = vrcapi.client().cached(snap["world_id"])        # максимум игроков из аккаунта VRChat
                if info:
                    snap = dict(snap, capacity=info["capacity"], world_name=snap["world_name"] or info["name"])
            args = vrchat_args(cfg, snap, int(self.pv_start), self.detected_cover if running else "",
                               self.detected_platform if running else "Desktop")
            if args.get("start") and snap is not None and snap.get("since"):
                self.pv_start = args["start"]
        else:
            args = presence_args(cfg, prefix, int(self.pv_start), ctx)  # ровно то, что уйдёт в Discord
        self.pv_head.configure(text=T("Играет в"))
        name_text = args.get("name") or T("(имя вашего приложения)")

        # цвета: карточка Discord всегда тёмная, независимо от темы программы
        dc = self.DISCORD
        for w in (self.pv_card, self.pv_spacer, self.pv_row, self.pv_col, self.pv_btns, self.pv_head,
                  self.pv_name, self.pv_details, self.pv_state, self.pv_time, self.pv_warn, self.pv_hint,
                  self.pv_img):
            w.configure(bg=dc["card"])
        self.pv_card.configure(highlightbackground=dc["line"], highlightcolor=dc["line"])
        self.pv_head.configure(fg=dc["text"])
        self.pv_name.configure(fg=dc["text"])
        self.pv_details.configure(fg=dc["sub"])
        self.pv_state.configure(fg=dc["sub"])
        self.pv_time.configure(fg=dc["green"])
        self.pv_warn.configure(fg=t["accent2"])
        self.pv_hint.configure(fg=dc["sub"])

        # картинки: настоящие из вашего приложения Discord (по ключу), у других игр ещё и обложка
        c = self.pv_img
        c.delete("all")
        c.create_rectangle(0, 0, 72, 72, fill=dc["art"], outline=dc["line"])
        cid = (cfg.get("client_id") or "").strip()
        large = args.get("large_image") or ""
        photo = None
        if large.startswith("http"):
            photo = self.cover_photo if prefix in ("other_", "vrc_") else None
        elif large:
            photo = self._asset_photo(cid, large, 72, False)
        if photo is not None:
            c.create_image(36, 36, image=photo)
        elif large and self.icon48 is not None and not large.startswith("http"):
            c.create_image(36, 36, image=self.icon48)      # пока картинка грузится или ключа нет в Discord
        else:
            c.create_text(36, 36, text=T("нет\nкартинки"), fill=dc["sub"], font=("Segoe UI", 8),
                          justify="center")
        small = args.get("small_image") or ""
        if small:
            c.create_oval(46, 46, 72, 72, fill=dc["card"], outline=dc["card"])
            sp = self._asset_photo(cid, small, 22, True) if not small.startswith("http") else None
            if sp is not None:
                c.create_image(59, 59, image=sp)
            else:
                c.create_oval(48, 48, 70, 70, fill=t["accent"], outline=dc["card"])

        # тексты
        state = args.get("state") or ""
        if args.get("party_size"):
            state = (state + " " if state else "") + T("(%d из %d)") % tuple(args["party_size"])
        self.pv_timer = "start" in args
        for lbl in (self.pv_name, self.pv_details, self.pv_state, self.pv_time):
            lbl.pack_forget()
        for lbl, text in ((self.pv_name, name_text), (self.pv_details, args.get("details") or ""),
                          (self.pv_state, state),
                          (self.pv_time, "\U0001F3AE " + self._fmt_elapsed(int(time.time() - self.pv_start))
                           if self.pv_timer else "")):
            if text:
                lbl.configure(text=text)
                lbl.pack(fill="x")

        # кнопки
        for lbl in self.pv_btn_labels:
            lbl.pack_forget()
        for lbl, b in zip(self.pv_btn_labels, args.get("buttons", [])):
            lbl.configure(text=b["label"], bg=dc["button"], fg=dc["text"])
            lbl.pack(fill="x", pady=2)

        # подсказки, почему что-то не покажется
        notes = []
        if prefix == "idle_" and not cfg.get("idle_enabled"):
            notes.append(T("Профиль выключен: без игры статуса не будет."))
        if sample and prefix == "vrc_":
            notes.append(T("Пример: когда запустите VRChat, здесь будет ваш настоящий мир."))
        elif sample:
            notes.append(T("Здесь показан пример «в миссии, 3 миссии»: в игре всё определится по экрану."))
        for i in (1, 2) if prefix != "vrc_" else ():
            label, url = cfg.get("%sb%d_label" % (prefix, i)), cfg.get("%sb%d_url" % (prefix, i))
            if bool(label) != bool(url):
                notes.append(T("Кнопка %d не покажется: нужны и текст, и ссылка.") % i)
            elif url and not url.startswith(("http://", "https://")):
                notes.append(T("Кнопка %d: ссылка должна начинаться с http:// или https://.") % i)
        if not cfg.get(prefix + "show_buttons") and any(
                cfg.get("%sb%d_label" % (prefix, i)) and cfg.get("%sb%d_url" % (prefix, i))
                for i in (1, 2)):
            notes.append(T("Кнопки выключены галочкой «Показывать кнопки»."))
        self.pv_warn.pack_forget()
        if notes:
            self.pv_warn.configure(text="\n".join(notes))
            self.pv_warn.pack(fill="x", padx=12, pady=(6, 0), before=self.pv_hint)

    VRC_SAMPLE = {"world_id": "wrld_sample", "instance_id": "12345~region(eu)", "world_name": "The Black Cat",
                  "type": "Public", "number": "12345", "region": "EU", "public": True, "players": 12,
                  "since": None}

    DISCORD = {"card": "#1e1f22", "line": "#2e2f34", "text": "#f2f3f5", "sub": "#b5bac1",
               "green": "#23a559", "button": "#4e5058", "art": "#2b2d31"}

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
        self.discord_lbl.configure(text=T("● Discord подключён") if discord else T("● Discord не подключён"),
                                   fg=t["ok"] if discord else t["muted"])

    # ----- иконка программы -----
    def show_custom_dialog(self) -> None:
        """Окно «Кастомизация»: тема, картинка персонажа, иконка программы."""
        if self.custom_win is not None:
            try:
                self.custom_win.lift()
                self.custom_win.focus_force()
                return
            except tk.TclError:
                self.custom_win = None
        win = tk.Toplevel(self.root)
        self.custom_win = win
        win.title(T("Кастомизация"))
        win.configure(bg=self.t["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        pad = {"padx": 8, "pady": 5}
        f = ttk.Frame(win, padding=14)
        f.grid()

        ttk.Label(f, text=T("Тема")).grid(row=0, column=0, sticky="w", **pad)
        self.theme_box = ttk.Combobox(f, state="readonly", width=24,
                                      values=[T(t["name"]) for t in THEMES.values()])
        self.theme_box.set(T(self.t["name"]))
        self.theme_box.grid(row=0, column=1, sticky="w", **pad)
        self.theme_box.bind("<<ComboboxSelected>>", self._on_theme_selected)

        nb = ttk.LabelFrame(f, text=T("Название"), padding=(10, 8))
        nb.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 4))
        ttk.Label(nb, text=T("Заголовок")).grid(row=0, column=0, sticky="w", padx=(0, 10), pady=3)
        ttk.Entry(nb, textvariable=self.vars["app_title"], width=30).grid(row=0, column=1, sticky="w")
        ttk.Label(nb, text=T("Подпись")).grid(row=1, column=0, sticky="w", padx=(0, 10), pady=3)
        ttk.Entry(nb, textvariable=self.vars["app_subtitle"], width=30).grid(row=1, column=1, sticky="w")
        ttk.Button(nb, text=T("Сбросить"), command=self.reset_titles).grid(row=0, column=2, rowspan=2, padx=(12, 0))
        ttk.Label(nb, style="Hint.TLabel", justify="left", wraplength=340,
                  text=T("Видно в шапке окна, в заголовке окна и в подсказке значка трея. "
                         "Пусто = стандартное. Не влияет на то, что видят в Discord.")).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        if HAVE_PIL:
            ttk.Label(f, text=T("Персонаж")).grid(row=2, column=0, sticky="w", **pad)
            cb = ttk.Frame(f)
            cb.grid(row=2, column=1, sticky="w", **pad)
            ttk.Button(cb, text=T("Выбрать картинку…"), command=self.choose_character).pack(side="left")
            ttk.Button(cb, text=T("Убрать"), command=self.remove_character).pack(side="left", padx=6)

            box = ttk.LabelFrame(f, text=T("Иконка программы"), padding=(10, 8))
            box.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=(10, 4))
            self.icon_prev = tk.Label(box, image=self.app64, bd=0, bg=self.t["entry"], width=76, height=76)
            self.icon_prev.grid(row=0, column=0, rowspan=2, padx=(0, 14))
            ttk.Button(box, text=T("Выбрать…"), command=self.choose_app_icon).grid(row=0, column=1, sticky="ew")
            ttk.Button(box, text=T("Сбросить"), command=self.reset_app_icon).grid(
                row=1, column=1, sticky="ew", pady=(6, 0))
            ttk.Label(box, justify="left", style="Hint.TLabel", wraplength=300,
                      text=T("Значок окна, трея и ярлыка в меню Пуск. "
                             "Файл hd2_rpc.exe в Проводнике свою иконку не меняет: она вшита при сборке.")).grid(
                row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        mb = ttk.LabelFrame(f, text=T("Режимы"), padding=(10, 8))
        mb.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 4))
        ttk.Checkbutton(mb, text=T("Вкладка и режим Helldivers 2"), variable=self.bools["hd2_enabled"]).grid(
            row=0, column=0, sticky="w")
        ttk.Label(mb, style="Hint.TLabel", justify="left", wraplength=340,
                  text=T("Выключено: вкладки «Helldivers 2» и «Экран» скрыты, игру программа не отслеживает. "
                         "Остальное (VRChat, другие игры, «Без игры») работает как раньше. "
                         "Не забудьте «Сохранить».")).grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Button(f, text=T("Закрыть"), command=win.destroy).grid(row=5, column=0, columnspan=2, sticky="e", **pad)

        def closed(event) -> None:
            if event.widget is win:
                self.custom_win = self.theme_box = self.icon_prev = None
        win.bind("<Destroy>", closed)
        win.update_idletasks()
        win.geometry("+%d+%d" % (self.root.winfo_rootx() + 80, self.root.winfo_rooty() + 90))

    def _load_app_icons(self) -> None:
        """Готовит значки окна: свой (если выбран) или стандартный."""
        custom = appicon.load_custom()
        try:
            if custom is not None:
                self.app48 = tk.PhotoImage(data=base64.b64encode(appicon.to_png_bytes(custom, 48)))
                self.app64 = tk.PhotoImage(data=base64.b64encode(appicon.to_png_bytes(custom, 64)))
                self.app128 = tk.PhotoImage(data=base64.b64encode(appicon.to_png_bytes(custom, 128)))
            else:
                self.app48, self.app128 = self.icon48, self.icon128
                self.app64 = self.icon48
        except (tk.TclError, OSError):
            self.app48, self.app128, self.app64 = self.icon48, self.icon128, self.icon48

    def window_title(self) -> str:
        title = self.vars["app_title"].get().strip() or DEFAULT_HEADER[0]
        sub = self.vars["app_subtitle"].get().strip() or DEFAULT_HEADER[1]
        return "%s - %s" % (title, sub)

    def apply_titles(self) -> None:
        """Название в шапке, в заголовке окна и в подсказке значка трея."""
        title = self.vars["app_title"].get().strip() or DEFAULT_HEADER[0]
        sub = self.vars["app_subtitle"].get().strip() or DEFAULT_HEADER[1]
        self.header_title.configure(text=title)
        self.header_sub.configure(text=sub)
        self.root.title(self.window_title())
        if self.tray is not None:
            try:
                self.tray.title = self.window_title()
            except Exception:
                pass

    def reset_titles(self) -> None:
        self.vars["app_title"].set("")
        self.vars["app_subtitle"].set("")

    def apply_app_icon(self) -> None:
        self._load_app_icons()
        if self.app128 is not None:
            try:
                self.root.iconphoto(True, self.app128)
            except tk.TclError:
                pass
        if self.header_icon is not None and self.app48 is not None:
            self.header_icon.configure(image=self.app48)
        if self.icon_prev is not None and self.app64 is not None:
            self.icon_prev.configure(image=self.app64)
        if self.tray is not None:
            try:
                self.tray.icon = tray_image()
            except Exception:
                pass

    def _refresh_shortcut(self) -> None:
        """Если ярлык в меню Пуск уже есть, пересоздаём его с новой иконкой (в фоне)."""
        if not (getattr(sys, "frozen", False) and self.cfg.get("start_menu")):
            return
        icon = appicon.ico_path() if appicon.has_custom() else ""
        threading.Thread(target=create_shortcut, args=(sys.executable,),
                         kwargs={"icon": icon}, daemon=True).start()

    def choose_app_icon(self) -> None:
        path = filedialog.askopenfilename(
            title=T("Иконка программы"),
            filetypes=[(T("Изображения"), "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.ico"), (T("Все файлы"), "*.*")])
        if not path:
            return
        try:
            appicon.set_custom(path)
        except Exception as e:
            messagebox.showerror(APP_TITLE, T("Не удалось открыть картинку:\n%s") % e)
            return
        self.apply_app_icon()
        self._refresh_shortcut()
        self.log(T("Иконка программы обновлена"))

    def reset_app_icon(self) -> None:
        appicon.clear_custom()
        self.apply_app_icon()
        self._refresh_shortcut()
        self.log(T("Иконка программы сброшена"))

    # ----- картинка персонажа -----
    def _char_limits(self):
        """Сколько места можно отдать картинке персонажа: окно растёт вместе с ней, но не выходит за экран."""
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        rest_w = self.main.winfo_reqwidth() + self.side.winfo_reqwidth() + 24     # окно без картинки + рамки
        max_w = max(min(CHAR_MAX_W, sw - rest_w - 40), 160)
        max_h = max(sh - 90 - self.header.winfo_reqheight() - 4 - 30, 200)
        return max_w, max_h

    def load_character(self) -> None:
        try:
            if HAVE_PIL:
                im = Image.open(character_path()).convert("RGBA")
                mw, mh = self._char_limits()
                k = min(mw / im.width, mh / im.height)       # вписываем по ширине и высоте (и растягиваем маленькую)
                im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG")
                self.char_img = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
            else:
                self.char_img = tk.PhotoImage(file=character_path())
            self.char_lbl.configure(image=self.char_img)
            self.char_lbl.pack(padx=(14, 0), pady=10)
            self.left.grid()
        except (tk.TclError, OSError):
            self.char_img = None
            self.char_lbl.pack_forget()
            self.left.grid_remove()        # пустая колонка не должна занимать место

    def _refit_window(self) -> None:
        """Окно подстраивается под размер картинки."""
        x, y = self.root.winfo_x(), self.root.winfo_y()
        self.log_frame.grid()
        self.root.geometry("")
        self._place_window()
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        x = min(max(x, 0), max(self.root.winfo_screenwidth() - w, 0))     # окно остаётся на месте, если помещается
        y = min(max(y, 0), max(self.root.winfo_screenheight() - h - 60, 0))
        self.root.geometry("+%d+%d" % (x, y))

    def choose_character(self) -> None:
        path = filedialog.askopenfilename(
            title=T("Картинка персонажа"),
            filetypes=[(T("Изображения"), "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), (T("Все файлы"), "*.*")])
        if not path:
            return
        try:
            im = Image.open(path).convert("RGBA")
            im.thumbnail(CHAR_STORE, Image.LANCZOS)
            im.save(character_path(), "PNG")
        except Exception as e:
            messagebox.showerror(APP_TITLE, T("Не удалось открыть картинку:\n%s") % e)
            return
        self.load_character()
        self._refit_window()
        self.log(T("Картинка персонажа обновлена"))

    def remove_character(self) -> None:
        try:
            os.remove(character_path())
        except OSError:
            pass
        self.load_character()
        self._refit_window()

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

    def switch_profile(self, name: str) -> None:
        if name not in self.cfg.get("profiles", {}):
            return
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

    # ----- установка -----
    def _maybe_install_prompt(self) -> None:
        mode = prompt_mode(self.cfg, getattr(sys, "frozen", False) or bool(os.environ.get("HD2_RPC_FORCE_INSTALL")),
                           self.config_existed)
        if mode:
            self.show_install_dialog(mode)

    def show_install_dialog(self, mode: str) -> None:
        win = tk.Toplevel(self.root)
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
                    self.install_update(info["download"])
            elif manual and info["url"] and messagebox.askyesno(
                    APP_TITLE, text + "\n\n" + T("Открыть страницу загрузки?")):
                import webbrowser
                webbrowser.open(info["url"])
        elif manual:
            self.log(T("У вас последняя версия (%s)") % APP_VERSION)

    def install_update(self, url: str) -> None:
        """Качает новый exe рядом с текущим; когда готово, программа закроется и bat-файл подменит exe."""
        cur = sys.executable
        new = os.path.join(os.path.dirname(cur), "hd2_rpc.update.exe")
        self.log(T("Скачиваю обновление..."))

        def work() -> None:
            try:
                download_exe(url, new)
                self.events.put(("update_ready", new, cur, None))
            except Exception as e:
                self.events.put(("update_ready", new, cur, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _on_update_ready(self, new, cur, err) -> None:
        if err:
            self.log(T("Не удалось скачать обновление: %s") % err)
            return
        try:
            schedule_replace(new, cur)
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
                pystray.MenuItem(T("Выход"), on_ui(self.quit)),
            )
            self.tray = pystray.Icon(APP_NAME, tray_image(), self.window_title(), menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None

    def run(self) -> None:
        self.root.mainloop()

