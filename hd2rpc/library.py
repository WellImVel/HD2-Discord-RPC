"""Список программ из игровых сервисов (Steam, Epic, GOG) и запущенных сейчас игр.
Нужен окну выбора: вместо ручного ввода имён exe человек отмечает программы в списке.
Читаются только служебные файлы самих сервисов (манифесты установленных игр)."""
import glob
import json
import os
import re
import sys

import psutil

from .games import SKIP_EXE_PARTS, guess_from_path


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def find_exes(folder: str, depth: int = 2, limit: int = 3) -> list:
    """Подходящие exe в папке игры (крупные первыми), без краш-репортёров и лаунчеров."""
    found = []
    base_depth = folder.rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(folder):
        if root.count(os.sep) - base_depth >= depth:
            dirs[:] = []
        for fn in files:
            low = fn.lower()
            if low.endswith(".exe") and not any(p in low for p in SKIP_EXE_PARTS):
                try:
                    found.append((os.path.getsize(os.path.join(root, fn)), low))
                except OSError:
                    pass
    found.sort(reverse=True)
    out = []
    for _size, name in found:
        if name not in out:
            out.append(name)
    return out[:limit]


def steam_libraries(steam_root: str) -> list:
    libs = [steam_root] if steam_root else []
    text = _read(os.path.join(steam_root, "steamapps", "libraryfolders.vdf")) if steam_root else ""
    for m in re.finditer(r'"path"\s+"([^"]+)"', text):
        p = m.group(1).replace("\\\\", "\\")
        if p not in libs:
            libs.append(p)
    return libs


def steam_root_path() -> str:
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                return str(winreg.QueryValueEx(k, "SteamPath")[0]).replace("/", "\\")
        except OSError:
            pass
    for guess in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        if os.path.isdir(guess):
            return guess
    return ""


def steam_games(steam_root: str) -> list:
    out = []
    for lib in steam_libraries(steam_root):
        for acf in glob.glob(os.path.join(lib, "steamapps", "appmanifest_*.acf")):
            text = _read(acf)
            name = re.search(r'"name"\s+"([^"]*)"', text)
            inst = re.search(r'"installdir"\s+"([^"]*)"', text)
            if name and inst:
                out.append({"name": name.group(1), "source": "Steam",
                            "dir": os.path.join(lib, "steamapps", "common", inst.group(1))})
    return out


def epic_games(manifests_dir: str = "") -> list:
    manifests_dir = manifests_dir or os.path.join(
        os.environ.get("ProgramData", r"C:\ProgramData"), "Epic", "EpicGamesLauncher", "Data", "Manifests")
    out = []
    for item in glob.glob(os.path.join(manifests_dir, "*.item")):
        try:
            data = json.loads(_read(item))
        except ValueError:
            continue
        name, loc = data.get("DisplayName"), data.get("InstallLocation")
        if name and loc:
            exe = os.path.basename(str(data.get("LaunchExecutable") or "").replace("\\", "/")).lower()
            out.append({"name": str(name), "source": "Epic", "dir": loc, "exe": exe})
    return out


def gog_games() -> list:
    out = []
    if sys.platform != "win32":
        return out
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\GOG.com\Games") as root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(root, sub) as k:
                        name = winreg.QueryValueEx(k, "gameName")[0]
                        path = winreg.QueryValueEx(k, "path")[0]
                        try:
                            exe = os.path.basename(str(winreg.QueryValueEx(k, "exe")[0])).lower()
                        except OSError:
                            exe = ""
                    out.append({"name": name, "source": "GOG", "dir": path, "exe": exe})
                except OSError:
                    continue
    except OSError:
        pass
    return out


def running_games() -> list:
    out = []
    seen = set()
    for proc in psutil.process_iter(["name", "exe"]):
        try:
            base = (proc.info.get("name") or "").lower()
            name = guess_from_path(base, proc.info.get("exe") or "")
        except psutil.Error:
            continue
        if name and base not in seen:
            seen.add(base)
            out.append({"name": name, "source": "", "dir": os.path.dirname(proc.info.get("exe") or ""),
                        "exe": base, "running": True})
    return out


def list_programs(steam_root=None, epic_dir: str = "") -> list:
    """Всё, из чего можно выбирать: [{name, source, dir, exe, running}], без повторов по названию."""
    items = []
    for fn in (lambda: steam_games(steam_root_path() if steam_root is None else steam_root),
               lambda: epic_games(epic_dir), gog_games, running_games):
        try:
            items += fn()
        except Exception:
            pass
    merged = {}
    for it in items:
        key = re.sub(r"[\W_]+", "", it["name"].lower())
        cur = merged.setdefault(key, dict(it, running=False))
        if it.get("running"):
            cur["running"] = True
            cur["exe"] = it.get("exe") or cur.get("exe", "")
        elif not cur.get("source"):
            cur.update(source=it["source"], dir=it["dir"])
        cur.setdefault("exe", it.get("exe", ""))
    out = sorted(merged.values(), key=lambda x: (not x["running"], x["name"].lower()))
    return out


def exe_for(item: dict) -> str:
    """Имя exe программы: известное, либо самое крупное в папке игры."""
    if item.get("exe"):
        return item["exe"]
    exes = find_exes(item.get("dir") or "") if item.get("dir") and os.path.isdir(item["dir"]) else []
    return exes[0] if exes else ""
