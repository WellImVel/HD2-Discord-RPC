"""Настройки, профили, автозапуск, расшифровка ошибок."""
import ctypes
import json
import os
import sys
from .i18n import T, set_language

APP_VERSION = "2.5.0"
UPDATE_SOURCE = "WellImVel/HD2-Discord-RPC"      # GitHub-репозиторий, откуда берутся обновления
APP_NAME = "hd2_rpc"
APP_TITLE = "Helldivers 2 - Discord Rich Presence"
DEFAULT_HEADER = ("Helldivers 2", "Discord Rich Presence")
PROCESS_NAME = "helldivers2.exe"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

CHECK_INTERVAL = 3          # как часто искать игру, сек
PRESENCE_REFRESH = 15       # как часто обновлять статус, сек
LAUNCH_DELAY = 10           # пауза после запуска игры, сек
RPC_BACKOFF_BASE = 5        # пауза после неудачного подключения к Discord
RPC_BACKOFF_MAX = 120
MIN_UPDATE_GAP = 4          # не чаще одного обновления статуса в N секунд (лимиты Discord)
PARTY_MIN_INTERVAL = 5      # нижняя граница настройки «как часто проверять отряд», сек
MEMORY_LOG_EVERY = 600      # раз в столько секунд писать в журнал расход памяти
PARTY_RECHECK = 5          # если замер отличается от принятого, перепроверка через столько сек
OTHER_SCAN_EVERY = 5         # как часто искать другие игры, сек
EXIT_AFTER_CHECKS = 3       # сколько проверок подряд игры нет, прежде чем выйти вместе с ней

SCHEMA_VERSION = 2          # номер схемы файла настроек: растёт, когда ключи переименовываются или меняют смысл

DEFAULTS = {
    "schema": SCHEMA_VERSION,
    "client_id": "",

    # --- профиль «в игре» ---
    "name": "HELLDIVERS™ 2",       # что написано после «Играет в» (пусто = имя приложения в Discord)
    "details": "Fighting For Super Earth!",
    "state": "Bugdiving",
    "large_image": "icon",
    "large_text": "Helldivers 2",
    "small_image": "small_icon",
    "small_text": "Helldivers 2",
    "show_buttons": True,
    "b1_label": "Utility page on NexusMods",
    "b1_url": "https://www.nexusmods.com/helldivers2/mods/14507",
    "b2_label": "",
    "b2_url": "",
    "show_timer": True,             # показывать «прошло времени» (выключите, чтобы скрыть)
    "party_enabled": False,         # показывать «(2 из 4)»
    "party_current": 1,
    "party_max": 4,
    "party_auto": False,            # определять размер отряда по экрану
    "party_interval": 8,            # как часто проверять экран, сек
    "place_auto": True,             # определять «на корабле» или «в миссии» по экрану
    "state_ship": "Aboard the Destroyer",
    "state_mission": "On a mission",
    "timer_per_place": False,       # таймер начинается заново при смене «корабль/миссия»
    "small_image_ship": "",         # малая иконка на корабле (пусто = общая)
    "small_image_mission": "",      # малая иконка в миссии (пусто = общая)
    "b1_on_ship": True,             # показывать кнопку 1 на корабле / в миссии
    "b1_on_mission": True,
    "b2_on_ship": True,
    "b2_on_mission": True,
    "mission_counter": True,        # «Missions: N» - сколько миссий пройдено за эту игру
    "mission_counter_text": "Missions: {n}",

    # --- профиль «без игры» (показывается, когда Helldivers 2 не запущена) ---
    "idle_enabled": False,
    "idle_name": "HELLDIVERS™ 2",
    "idle_details": "Standing by on the Destroyer",
    "idle_state": "Waiting for the next drop",
    "idle_large_image": "icon",
    "idle_large_text": "Helldivers 2",
    "idle_small_image": "",
    "idle_small_text": "",
    "idle_show_buttons": True,
    "idle_b1_label": "Utility page on NexusMods",
    "idle_b1_url": "https://www.nexusmods.com/helldivers2/mods/14507",
    "idle_b2_label": "",
    "idle_b2_url": "",
    "idle_show_timer": False,
    "other_enabled": False,         # показывать любую игру, кроме Helldivers 2
    "other_known": False,           # использовать каталог игр Discord (скачивается по кнопке)
    "other_cover": True,            # брать обложку игры из Steam
    "other_auto": True,             # угадывать игры по папкам Steam / Epic / GOG
    "other_games": "",
    "other_ignore": "",             # что не считать играми: exe или название, по строке              # свой список: eldenring.exe = Elden Ring
    "other_details": "",
    "other_state": "",
    "other_large_image": "",
    "other_large_text": "",
    "other_show_timer": True,

    # --- программа ---
    "autostart": False,
    "start_minimized": False,
    "exit_with_game": False,
    "theme": "gold",
    "ui_lang": "auto",              # язык окна: auto / ru / en / uk
    "update_url": "",               # необязательно: свой источник вместо UPDATE_SOURCE (owner/repo или ссылка)
    "app_title": "",                # своё название в шапке окна ("" = Helldivers 2)
    "app_subtitle": "",             # своя подпись под ним ("" = Discord Rich Presence)
    "status_hidden": False,         # статус временно скрыт из Discord (кнопка в трее и в окне)
    "preview_mode": "card",         # предпросмотр: card (карточка), list (список друзей), self (как у вас)
    "hd2_enabled": True,            # вкладка и режим Helldivers 2 (выключено: вкладка скрыта, игра не отслеживается)
    "vrc_enabled": True,            # VRChat: мир, тип инстанса и игроки в Discord (по логу игры)
    "vrc_name_status": True,        # «Играет в <название мира>»
    "vrc_instance": True,           # тип инстанса и число игроков
    "vrc_platform": True,           # VR / Desktop
    "vrc_private_details": False,   # показывать название мира в приватных инстансах
    "vrc_join_button": True,        # кнопка «Присоединиться» (только для публичных)
    "vrc_timer": True,              # время в этом мире
    "vrc_cover": True,              # обложка VRChat из Steam вместо картинки мира
    "vrc_world_image": True,        # картинка и максимум игроков мира (работает только после входа в VRChat)
    "vrc_media": False,             # «Смотрит» / «Слушает»: что играет в видеоплеере мира (по логу и публичному oEmbed)
    "vrc_media_progress": True,     # полоса прогресса ролика (если известна длительность; сейчас только YouTube)
    "vrc_large_image": "",          # свой ключ или ссылка картинки
    "vrc_log_dir": "",              # папка логов, если не стандартная
    "install_choice": "",           # "" = ещё не спрашивали, "installed" / "portable"
    "start_menu": False,            # есть ярлык в меню Пуск
    "update_auto": False,           # скачивать и ставить новую версию без вопросов
    "update_check": True,           # проверять при запуске, если ссылка задана

    # --- профили настроек ---
    "profiles": {},
    "active_profile": "",
    # свои тексты для отдельных игр во вкладке «Другие игры»: {"название игры": {"details": ..., ...}}
    "other_game_texts": {},
    # правила автопереключения: [{"kind": "time"|"exe", "value": "22:00-06:00"|"game.exe", "profile": "..." или "__hide__", "days": "1-5" или ""}]
    "auto_rules": [],
    "whatsnew": {},                 # заметки о версии, которые покажутся после обновления: {"version", "notes", "url"}
    "auto_base": "",                # профиль, выбранный вручную, пока работает автопереключение
    "auto_hide": False,             # статус скрыт правилом автопереключения (само снимается, когда правило не подходит)
    "wizard_done": False,           # мастер первого запуска уже показан
    "char_size": "compact",         # картинка персонажа: compact / medium / large
    "mini_mode": False,             # маленькое окно: состояние, профиль, «Скрыть статус»
    "hotkey": "",                   # горячая клавиша «Скрыть статус», например Ctrl+Alt+H ("" = выключена)
    "stats_enabled": True,          # считать время в играх и мирах VRChat (только на этом компьютере)
}

# что входит в профиль: всё про вид статуса, но не программа, не ID и не тема
NOT_IN_PROFILE = {"other_enabled", "other_known", "other_auto", "other_cover", "other_games", "other_ignore", "other_details", "other_state", "other_large_image", "other_large_text", "other_show_timer", "client_id", "autostart", "start_minimized", "exit_with_game", "theme", "ui_lang", "update_url", "update_check", "update_auto", "install_choice", "start_menu", "app_title", "app_subtitle",
                  "party_interval", "profiles", "active_profile"}
NOT_IN_PROFILE |= {k for k in DEFAULTS if k.startswith("vrc_")} | {"schema", "hd2_enabled", "status_hidden", "auto_hide", "preview_mode", "other_game_texts", "auto_rules", "auto_base", "wizard_done", "whatsnew", "char_size", "mini_mode", "hotkey", "stats_enabled"}
PROFILE_KEYS = [k for k in DEFAULTS if k not in NOT_IN_PROFILE]
DEFAULT_PROFILE = "Основной"
QUIET_PROFILE = "Тихий"


# ---------------- Конфиг ----------------

def config_path() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, APP_NAME)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "config.json")


def _m1_renamed_keys(data: dict) -> None:
    """Версия 0 -> 1: так назывались настройки кнопки в самых первых версиях."""
    for old_key, new_key in (("button_label", "b1_label"), ("button_url", "b1_url"),
                             ("show_button", "show_buttons")):
        if old_key in data and new_key not in data:
            data[new_key] = data[old_key]


def _m2_rules(data: dict) -> None:
    """Версия 1 -> 2: у правил автопереключения появились дни недели. Старые правила работают каждый день."""
    rules = data.get("auto_rules")
    if isinstance(rules, list):
        data["auto_rules"] = [dict(r, days=str(r.get("days") or "")) for r in rules if isinstance(r, dict)]


MIGRATIONS = {1: _m1_renamed_keys, 2: _m2_rules}      # номер схемы, к которой приводит шаг -> функция шага


def migrate(data: dict) -> dict:
    """Приводит настройки из файла к текущей схеме, не трогая исходный словарь. Файл новее программы
    (схема больше известной) читается как есть: лишние ключи отбросятся, известные сохранятся."""
    data = dict(data)
    try:
        version = int(data.get("schema", 0))
    except (TypeError, ValueError, OverflowError):
        version = 0
    for target in sorted(MIGRATIONS):
        if version < target:
            MIGRATIONS[target](data)
            version = target
    data["schema"] = max(version, SCHEMA_VERSION)
    return data


def _set_aside_broken_config(path: str) -> None:
    """Файл настроек не читается (повреждён или записан не как JSON): откладываем его в config.json.bad, чтобы
    следующее сохранение не затёрло то, что ещё можно спасти вручную."""
    try:
        os.replace(path, path + ".bad")
    except OSError:
        pass


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    file_schema = 0
    path = config_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as f:         # utf-8-sig: Блокнот и PowerShell добавляют BOM
            data = json.load(f)
        if isinstance(data, dict):
            data = migrate(data)
            file_schema = data["schema"] if isinstance(data.get("schema"), int) else 0
            for key in DEFAULTS:
                if key in data and isinstance(data[key], type(DEFAULTS[key])):
                    cfg[key] = data[key]
        else:
            _set_aside_broken_config(path)
    except FileNotFoundError:
        pass
    except OSError:
        pass
    except Exception:                                           # ValueError, RecursionError, OverflowError...
        _set_aside_broken_config(path)
    cfg["schema"] = max(SCHEMA_VERSION, file_schema)            # файл от более новой версии не «понижаем»
    set_language(cfg.get("ui_lang", "auto"))
    ensure_profiles(cfg)
    return cfg


def profile_snapshot(cfg: dict) -> dict:
    return {k: cfg.get(k, DEFAULTS[k]) for k in PROFILE_KEYS}


def ensure_profiles(cfg: dict) -> None:
    """Если профилей ещё нет, создаёт «Основной» (текущие настройки) и «Тихий» (без кнопок и времени)."""
    if not isinstance(cfg.get("profiles"), dict) or not cfg["profiles"]:
        main = profile_snapshot(cfg)
        quiet = dict(main, show_buttons=False, show_timer=False, party_enabled=False,
                     idle_show_buttons=False, idle_show_timer=False)
        cfg["profiles"] = {T(DEFAULT_PROFILE): main, T(QUIET_PROFILE): quiet}
        cfg["active_profile"] = T(DEFAULT_PROFILE)
    if cfg.get("active_profile") not in cfg["profiles"]:
        cfg["active_profile"] = next(iter(cfg["profiles"]))


def apply_profile(cfg: dict, name: str) -> dict:
    """Новый конфиг с настройками профиля name (client_id, программа и тема не трогаются)."""
    new = dict(cfg)
    prof = cfg.get("profiles", {}).get(name)
    if isinstance(prof, dict):
        for k in PROFILE_KEYS:
            if k in prof and isinstance(prof[k], type(DEFAULTS[k])):
                new[k] = prof[k]
        new["active_profile"] = name
    return new


def save_config(cfg: dict) -> None:
    """Пишет во временный файл и подменяет им настоящий: если программа упадёт посередине, старый файл цел."""
    path = config_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.flush()
        try:
            os.fsync(f.fileno())            # иначе при отключении питания NTFS может оставить пустой файл
        except OSError:
            pass
    os.replace(tmp, path)


# ---------------- Автозагрузка ----------------

def launch_command(flag: str = "--minimized") -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" {flag}'
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    interpreter = pythonw if os.path.exists(pythonw) else sys.executable
    return f'"{interpreter}" "{os.path.abspath(sys.argv[0])}" {flag}'


def child_env() -> dict:
    """Окружение для запуска новой копии программы из работающего exe.

    exe, собранный PyInstaller в один файл, распаковывается во временную папку _MEIxxxx и оставляет в окружении
    служебные переменные. Если запустить из него другую копию exe с этими переменными, она полезет в
    папку старой копии, а та удаляется при выходе: ошибка «Failed to load Python DLL». Поэтому для нового
    процесса переменные чистим и просим загрузчик начать с нуля."""
    env = {k: v for k, v in os.environ.items() if not (k.startswith("_PYI") or k.startswith("_MEIPASS"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def set_autostart(enabled: bool) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                        winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


def already_running() -> bool:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)     # GetLastError через обычный windll можно потерять между вызовами
    kernel32.CreateMutexW(None, False, f"Local\\{APP_NAME}_mutex")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def describe_error(e: Exception) -> str:
    """Человеческое объяснение ошибки pypresence + технические детали."""
    name = type(e).__name__
    hints = {
        "DiscordNotFound": T("Discord не найден (не запущен, это браузерная версия, "
                           "или он и программа запущены с разными правами)"),
        "InvalidID": T("Discord не принял Application ID, проверьте число"),
        "InvalidPipe": T("не удалось открыть канал связи с Discord"),
        "PipeClosed": T("Discord закрыл канал связи"),
        "ConnectionTimeout": T("Discord не ответил вовремя"),
        "ResponseTimeout": T("Discord не ответил вовремя"),
        "ServerError": T("ошибка со стороны Discord"),
    }
    detail = str(e).strip()
    text = hints.get(name, T("неизвестная ошибка"))
    return "%s [%s%s]" % (text, name, (": " + detail) if detail else "")


