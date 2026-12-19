"""Установка exe: выбор папки, ярлык в меню Пуск.

Спрашивается один раз:
  first   - человек скачал exe впервые (настроек ещё нет): где поставить + ярлык в Пуск;
  upgrade - обновился со старой версии (настройки есть, а про установку ещё не спрашивали): только ярлык в Пуск.
Настройки живут в %APPDATA%\\hd2_rpc и при переезде программы не теряются."""
import ntpath
import os
import shutil
import subprocess
import sys
import tempfile

from .config import child_env

APP_FOLDER = "HD2 Rich Presence"
EXE_NAME = "hd2_rpc.exe"


def default_install_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Programs", APP_FOLDER)


def shortcut_path() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs", APP_FOLDER + ".lnk")


def prompt_mode(cfg: dict, frozen: bool, config_existed: bool):
    """'first' / 'upgrade' / None (не спрашивать)."""
    if not frozen or cfg.get("install_choice"):
        return None
    return "upgrade" if config_existed else "first"


def same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def copy_program(src_exe: str, dest_dir: str) -> str:
    """Копирует exe в выбранную папку (создаёт её). Возвращает путь к копии."""
    dest_dir = os.path.abspath(os.path.expanduser(dest_dir.strip().strip('"')))
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, EXE_NAME)
    if same_path(src_exe, dest):
        return dest
    part = dest + ".part"
    shutil.copy2(src_exe, part)
    os.replace(part, dest)
    return dest


def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def shortcut_script(target: str, lnk: str, icon: str = "") -> str:
    return (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(%s); "
        "$s.TargetPath = %s; $s.WorkingDirectory = %s; $s.IconLocation = %s; "
        "$s.Description = 'Helldivers 2 Discord Rich Presence'; $s.Save()"
    ) % (_ps_quote(lnk), _ps_quote(target), _ps_quote(ntpath.dirname(target)), _ps_quote(icon or (target + ",0")))


def create_shortcut(target: str, lnk: str = "", icon: str = "") -> bool:
    """Ярлык в меню Пуск (через PowerShell, лишних пакетов не нужно)."""
    lnk = lnk or shortcut_path()
    try:
        os.makedirs(os.path.dirname(lnk), exist_ok=True)
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                              shortcut_script(target, lnk, icon)], capture_output=True, timeout=30,
                             creationflags=flags)
        return res.returncode == 0 and os.path.exists(lnk)
    except (OSError, subprocess.SubprocessError):
        return False


def remove_shortcut(lnk: str = "") -> None:
    try:
        os.remove(lnk or shortcut_path())
    except OSError:
        pass


def launch_script(new_exe: str, delay: int = 3) -> str:
    """Bat: подождать, пока закроется текущая копия, и запустить установленную."""
    return ("@echo off\r\nset PYINSTALLER_RESET_ENVIRONMENT=1\r\nping 127.0.0.1 -n %d >nul\r\nstart \"\" \"%s\"\r\n"
            "(goto) 2>nul & del \"%%~f0\"\r\n") % (delay + 1, new_exe)


def launch_after_exit(new_exe: str) -> None:
    fd, script = tempfile.mkstemp(suffix=".bat", prefix="hd2_rpc_start_")
    with os.fdopen(fd, "w", encoding="mbcs" if sys.platform == "win32" else "utf-8", newline="") as f:
        f.write(launch_script(new_exe))
    flags = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if sys.platform == "win32" else 0
    subprocess.Popen(["cmd", "/c", script], creationflags=flags, close_fds=True, env=child_env())
