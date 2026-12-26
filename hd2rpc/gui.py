"""Главное окно программы: сборка из частей. Каждая часть (вкладки, тема, события, профили, трей…) лежит в своём ui_*.py."""
from .uicommon import *  # noqa: F401,F403
from . import openfile
from .ui_autoswitch import AutoSwitchMixin
from .ui_gametexts import GameTextsMixin
from .ui_wizard import WizardMixin
from .ui_whatsnew import WhatsNewMixin
from .ui_vrchat import VRChatTabMixin
from .ui_other import OtherTabMixin
from .ui_preview import PreviewMixin
from .ui_custom import CustomizeMixin
from .ui_install import InstallMixin
from .ui_files import FilesMixin
from .ui_crash import CrashMixin
from .ui_tabs import TabsMixin
from .ui_theme import ThemeMixin
from .ui_events import EventsMixin
from .ui_profiles import ProfilesMixin
from .ui_lifecycle import LifecycleMixin
from .ui_mini import MiniMixin
from .ui_stats import StatsMixin
from .ui_versions import VersionsMixin


class App(MiniMixin, StatsMixin, VersionsMixin, TabsMixin, ThemeMixin, EventsMixin, ProfilesMixin, LifecycleMixin, AutoSwitchMixin, GameTextsMixin, WizardMixin, WhatsNewMixin, VRChatTabMixin, OtherTabMixin, PreviewMixin, CustomizeMixin, InstallMixin, FilesMixin, CrashMixin):
    def __init__(self, start_hidden: bool, config_existed=None, open_file: str = "") -> None:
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
        self.root.withdraw()             # показываем только готовое окно, без белого мелькания
        self.root.title(APP_TITLE)       # настоящее название ставит apply_titles()
        self._crash_setup()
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
        self.app32 = self.app48 = self.app128 = self.app64 = None      # значок программы (свой или стандартный)
        self.header_icon = self.icon_prev = self.theme_box = self.custom_win = None
        self._load_app_icons()
        if self.app128 is not None:
            try:
                self.root.iconphoto(True, self.app128)
            except tk.TclError:
                pass

        self.char_img = None
        self._build_ui()
        self._build_mini()
        self.refresh_profiles()
        self._refresh_hide_btn()
        self._bind_layout_keys()
        self.load_character()
        self.apply_theme(self.theme_key)
        self.apply_mini()
        self._place_window()

        if vrcapi.client().cookies.get("auth"):          # сохранённый ключ мог устареть: проверяем в фоне
            threading.Thread(target=lambda: (vrcapi.client().check(), self.events.put(("vrcauth", {"status": "checked"}))),
                             daemon=True).start()
        self.worker = Worker(lambda: self.cfg, self.events.put)
        self.worker.start()
        self._autoswitch_start()
        self._setup_hotkey()
        self.keep_current_exe()
        self._openfile_setup(open_file)

        if HAVE_TRAY:
            self._start_tray()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        if not (start_hidden and self.tray is not None):
            self.show()
        self.root.after(300, self._poll)
        self.root.after(2500, self._after_update_checks)
        if self.cfg.get("update_check"):
            self.root.after(4000, self.check_updates)
        if getattr(sys, "frozen", False) and self.cfg.get("autostart"):
            try:
                set_autostart(True)             # автозапуск должен вести на ту копию, что работает сейчас
            except OSError:
                pass
        try:
            openfile.refresh_association()      # то же для двойного щелчка по .hd2profile, если он включён
        except Exception:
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
