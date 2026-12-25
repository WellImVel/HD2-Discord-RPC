"""Открытие файла профиля двойным щелчком, перетаскиванием на значок или в окно.

Если программа уже запущена, второй экземпляр кладёт запрос в «почтовый ящик» (папка open_requests рядом с
настройками) и выходит, а работающая программа его забирает."""
import os
import sys
import time

from .config import config_path, launch_command

PROFILE_EXT = ".hd2profile"
PROG_ID = "HD2RichPresence.Profile"
ACCEPTED = (PROFILE_EXT, ".json")


def is_profile_path(path: str) -> bool:
    return bool(path) and path.lower().endswith(ACCEPTED) and os.path.isfile(path)


def find_profile_arg(args) -> str:
    """Первый аргумент командной строки, который похож на существующий файл профиля."""
    for a in args or []:
        if isinstance(a, str) and not a.startswith("-") and is_profile_path(a):
            return os.path.abspath(a)
    return ""


REQUEST_MAX_AGE = 120       # секунд: запрос старше этого считается забытым (его хозяин давно закрылся)


def inbox_dir() -> str:
    return os.path.join(os.path.dirname(config_path()), "open_requests")


def _write_request(ext: str, text: str) -> bool:
    """Запрос = отдельный файл. Пишется во временный и переименовывается, поэтому читающий не увидит половину,
    а два быстрых запуска не затрут друг друга."""
    try:
        folder = inbox_dir()
        os.makedirs(folder, exist_ok=True)
        name = "%d_%d" % (time.time_ns(), os.getpid())
        tmp = os.path.join(folder, name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, os.path.join(folder, name + ext))
        return True
    except OSError:
        return False


def send_to_running(path: str) -> bool:
    """Просит работающую копию открыть файл профиля."""
    return _write_request(".req", os.path.abspath(path))


def send_show_request() -> bool:
    """Просит работающую копию показать своё окно (второй запуск без файла)."""
    return _write_request(".show", "")


def _pending(ext: str):
    """Свежие запросы вида ext, старые по очереди; забытые (старше REQUEST_MAX_AGE) удаляются."""
    try:
        folder = inbox_dir()
        names = sorted(n for n in os.listdir(folder) if n.endswith(ext))
    except OSError:
        return
    now = time.time()
    for name in names:
        full = os.path.join(folder, name)
        try:
            if now - os.path.getmtime(full) > REQUEST_MAX_AGE:
                os.remove(full)
                continue
        except OSError:
            continue
        yield full


def take_request() -> str:
    """Забирает один запрос на открытие профиля (самый старый свежий). Пустая строка, если ничего нет."""
    for full in _pending(".req"):
        try:
            with open(full, encoding="utf-8") as f:
                value = f.read().strip()
        except OSError:
            continue
        try:
            os.remove(full)
        except OSError:
            continue                # не удалось убрать: не открываем, иначе откроется снова и снова
        if is_profile_path(value):
            return value
    return ""


def take_show_request() -> bool:
    """Был ли запрос показать окно. Забирает все такие запросы."""
    found = False
    for full in list(_pending(".show")):
        try:
            os.remove(full)
            found = True
        except OSError:
            pass
    return found


def clear_inbox() -> None:
    """При старте: единственная копия программы здесь мы, значит всё в ящике осталось от прошлых запусков."""
    try:
        folder = inbox_dir()
        for name in os.listdir(folder):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
    except OSError:
        pass


def dropped_path(files) -> str:
    """Из списка перетащенных файлов берёт первый подходящий (windnd отдаёт bytes или str)."""
    for f in files or []:
        if isinstance(f, bytes):
            for enc in ("utf-8", "mbcs", "cp1251"):
                try:
                    f = f.decode(enc)
                    break
                except (UnicodeDecodeError, LookupError):
                    continue
            else:
                continue
        if is_profile_path(f):
            return os.path.abspath(f)
    return ""


# ----- связь расширения .hd2profile с программой (только для текущего пользователя, права администратора не нужны) -----

def _classes_key():
    import winreg
    return winreg, r"Software\Classes"


def association_command() -> str:
    return launch_command("").rstrip() + ' "%1"'


def register_association() -> None:
    winreg, base = _classes_key()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + "\\" + PROFILE_EXT) as k:
        winreg.SetValue(k, "", winreg.REG_SZ, PROG_ID)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + "\\" + PROG_ID) as k:
        winreg.SetValue(k, "", winreg.REG_SZ, "HD2 Rich Presence profile")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + "\\" + PROG_ID + "\\shell\\open\\command") as k:
        winreg.SetValue(k, "", winreg.REG_SZ, association_command())
    _notify_shell()


def unregister_association() -> None:
    """Снимает связь. Проводник сам добавляет в ключ расширения свои подключи (OpenWithProgids), поэтому ключ
    расширения целиком не удаляем: убираем только наше значение по умолчанию. Свои ключи удаляем."""
    winreg, base = _classes_key()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + "\\" + PROFILE_EXT, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "")
    except OSError:
        pass
    for sub in (PROG_ID + "\\shell\\open\\command", PROG_ID + "\\shell\\open", PROG_ID + "\\shell", PROG_ID):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + "\\" + sub)
        except OSError:
            pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + "\\" + PROFILE_EXT)       # получится, только если он пуст
    except OSError:
        pass
    _notify_shell()


def is_associated() -> bool:
    try:
        winreg, base = _classes_key()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + "\\" + PROFILE_EXT) as k:
            return winreg.QueryValue(k, "") == PROG_ID
    except (OSError, ImportError):
        return False


def refresh_association() -> bool:
    """Если связь включена, но команда в реестре ведёт не на эту копию (программу переместили или установили в
    другую папку), перезаписывает команду. Только из собранного exe: запуск из исходников не должен перехватывать
    связь у установленной программы. Возвращает True, если что-то поменяли."""
    if not getattr(sys, "frozen", False):
        return False
    try:
        if not is_associated():
            return False
        winreg, base = _classes_key()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + "\\" + PROG_ID + "\\shell\\open\\command") as k:
                current = winreg.QueryValue(k, "")
        except OSError:
            current = None
        if current == association_command():
            return False
        register_association()
        return True
    except (OSError, ImportError):
        return False


def _notify_shell() -> None:
    try:   # SHCNE_ASSOCCHANGED: проводник перечитывает связи
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:
        pass
