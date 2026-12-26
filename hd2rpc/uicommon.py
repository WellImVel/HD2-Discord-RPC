"""Общие импорты, палитры и мелкие функции для окна программы (его части лежат в ui_*.py)."""
import base64
import io
import json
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
from .library import exe_for, item_from_exe, items_from_folder, list_programs
from .appassets import asset_ids, fetch_asset
from . import appicon
from .covers import download_image
from .installer import APP_FOLDER, copy_program, create_shortcut, default_install_dir, launch_after_exit, prompt_mode, same_path
from .config import DEFAULT_HEADER, UPDATE_SOURCE, APP_NAME, APP_TITLE, APP_VERSION, DEFAULT_PROFILE, PROFILE_KEYS, apply_profile, config_path, ensure_profiles, launch_command, load_config, profile_snapshot, save_config, set_autostart
from .i18n import T, set_language
from .worker import Worker, find_game
from .presence import presence_args
from .transfer import export_profile, load_profile_file, log_report, read_log_file
from .crash import read_crash
from . import vrcapi
from .media import media_for
from .vrchat import default_log_dir, is_hidden, vrchat_args
from .detect import PartyDetector, bring_game_to_front
from .updates import (backup_config, can_self_update, download_exe, expected_sha256, fetch_update_info, is_newer,
                      schedule_replace)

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
# размер картинки персонажа: (самая большая ширина, во сколько раз можно быть выше настроек)
CHAR_SIZES = {"compact": (520, 1.0), "medium": (620, 1.4), "large": (760, 10.0)}


def tray_image():
    custom = appicon.load_custom()
    if custom is not None:
        return custom
    return Image.open(io.BytesIO(base64.b64decode(ICON_128_B64))).convert("RGBA")


def character_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "character.png")
