"""Перехват необработанных ошибок: запись в crash.log и сигнал окну, чтобы предложить сохранить журнал.

Здесь только логика, без окон. Окно «Что-то сломалось» рисует App (ui_files.py)."""
import hashlib
import os
import re
import sys
import threading
import time
import traceback

from .config import APP_VERSION, config_path

MAX_SIZE = 200_000          # crash.log старше этого размера переименовывается в .old
DIALOG_GAP = 60             # окно с предложением не чаще раза в минуту
SAME_ERROR_GAP = 600        # одну и ту же ошибку второй раз не показываем 10 минут

_STAMP = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\s")      # первая строка записи: время и версия
_lock = threading.Lock()
_state = {"last_dialog": 0.0, "seen": {}, "notify": None, "installed": False}


def crash_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "crash.log")


def signature(text: str) -> str:
    """Одинаковые ошибки из одного места дают одинаковую подпись (номера строк входят, адреса памяти нет)."""
    lines = [ln for ln in text.splitlines()
             if not _STAMP.match(ln) and (ln.startswith("  File ") or not ln.startswith(" "))]
    return hashlib.sha1("\n".join(lines[-6:]).encode("utf-8", "replace")).hexdigest()[:12]


def format_error(exc_type, exc, tb, where: str = "") -> str:
    body = "".join(traceback.format_exception(exc_type, exc, tb)).rstrip()
    head = "%s  v%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), APP_VERSION, where or "main")
    return head + "\n" + body + "\n"


def write_crash(text: str) -> bool:
    """Дописывает ошибку в crash.log. Возвращает False, если не удалось (программу это не должно ронять)."""
    try:
        path = crash_path()
        if os.path.exists(path) and os.path.getsize(path) > MAX_SIZE:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8", errors="backslashreplace") as f:
            f.write(text + "\n")
        return True
    except (OSError, ValueError):
        return False


def read_crash(limit: int = 60_000) -> str:
    try:
        with open(crash_path(), "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - limit))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def should_show_dialog(text: str, now: float = None) -> bool:
    """Показывать ли окно: не чаще раза в DIALOG_GAP секунд и не повторять одну ошибку SAME_ERROR_GAP секунд."""
    now = time.time() if now is None else now
    sig = signature(text)
    with _lock:
        if now - _state["last_dialog"] < DIALOG_GAP:
            return False
        if now - _state["seen"].get(sig, 0.0) < SAME_ERROR_GAP:
            return False
        _state["last_dialog"] = now
        _state["seen"][sig] = now
        if len(_state["seen"]) > 50:
            _state["seen"].clear()
        return True


def handle(exc_type, exc, tb, where: str = "") -> str:
    """Записывает ошибку и (если пора) сообщает окну. Сама никогда не бросает исключений."""
    try:
        text = format_error(exc_type, exc, tb, where)
        write_crash(text)
        notify = _state.get("notify")
        if notify is not None and should_show_dialog(text):
            notify(text)
        return text
    except Exception:
        return ""


def _excepthook(exc_type, exc, tb) -> None:
    if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
        return
    handle(exc_type, exc, tb, "main thread")


def _thread_hook(args) -> None:
    if issubclass(args.exc_type, SystemExit):
        return
    handle(args.exc_type, args.exc_value, args.exc_traceback,
           "thread " + (args.thread.name if args.thread else "?"))


def set_notify(notify) -> None:
    _state["notify"] = notify


def install(notify=None) -> None:
    """Ставит перехватчики. notify(text) вызывается из любого потока; окно должно само перейти в поток Tk."""
    if notify is not None:
        _state["notify"] = notify
    if _state["installed"]:
        return
    _state["installed"] = True
    sys.excepthook = _excepthook
    threading.excepthook = _thread_hook


def hook_tk(root) -> None:
    """Ошибки в обработчиках кнопок и таймеров Tk по умолчанию только печатаются в консоль, которой у exe нет."""
    def report(exc_type, exc, tb):
        if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            return
        handle(exc_type, exc, tb, "tk callback")
    root.report_callback_exception = report


def reset_for_tests() -> None:
    with _lock:
        _state.update(last_dialog=0.0, seen={}, notify=None)
