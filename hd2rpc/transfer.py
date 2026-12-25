"""Файлы для обмена: профиль настроек (экспорт и импорт) и отчёт с журналом для поддержки."""
import json
import os
import platform
import re
import sys

from .config import APP_VERSION, DEFAULTS, PROFILE_KEYS, config_path, profile_snapshot

FORMAT = "hd2rpc-profile"
SECRET_HINTS = ("token", "password", "cookie", "secret")


def export_profile(cfg: dict, name: str = "") -> dict:
    """Всё, что нужно другу: настройки профиля и Application ID (это не секрет, он виден в ссылках Discord)."""
    return {"format": FORMAT, "version": 1, "app_version": APP_VERSION,
            "name": (name or cfg.get("active_profile") or "")[:30],
            "client_id": str(cfg.get("client_id", "")),
            "settings": profile_snapshot(cfg)}


def _same_kind(value, default) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, type(default))


def parse_profile(data) -> dict:
    """Проверяет файл профиля. Берутся только известные настройки правильного типа; остальное игнорируется.
    Бросает ValueError, если это не файл профиля."""
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("settings"), dict):
        raise ValueError("это не файл профиля HD2 Rich Presence")
    settings = {k: v for k, v in data["settings"].items()
                if k in PROFILE_KEYS and _same_kind(v, DEFAULTS[k])}
    name = re.sub(r"[\x00-\x1f]", "", str(data.get("name") or "")).strip()[:30]
    cid = str(data.get("client_id") or "")
    return {"name": name, "settings": settings, "client_id": cid if re.fullmatch(r"\d{15,21}", cid) else ""}


def load_profile_file(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        text = f.read(2_000_000)
    try:
        return parse_profile(json.loads(text))
    except json.JSONDecodeError:
        raise ValueError("файл не читается: это не JSON") from None


def log_report(cfg: dict, log_text: str, crash_text: str = "") -> str:
    """Текст для отправки разработчику: версия, система, настройки (без профилей и секретов), ошибки и журнал."""
    safe = {k: v for k, v in cfg.items()
            if k != "profiles" and not any(h in k.lower() for h in SECRET_HINTS)}
    head = ["HD2 Rich Presence %s" % APP_VERSION,
            "Python %s, %s" % (platform.python_version(), platform.platform()),
            "frozen: %s" % bool(getattr(sys, "frozen", False)),
            "config: %s" % config_path(), "", "--- settings ---",
            json.dumps(safe, ensure_ascii=False, indent=1, sort_keys=True), ""]
    if crash_text.strip():
        head += ["--- errors (crash.log) ---", crash_text.rstrip(), ""]
    head.append("--- log ---")
    return "\n".join(head) + "\n" + log_text


def read_log_file(limit: int = 200_000) -> str:
    path = os.path.join(os.path.dirname(config_path()), "log.txt")
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - limit))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""
