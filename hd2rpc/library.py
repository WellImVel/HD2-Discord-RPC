"""Список программ для окна выбора: игровые сервисы (Steam, Epic, GOG), программы из диспетчера задач,
Unity (проекты из Unity Hub, окно редактора, собранные игры) и любые exe по выбору человека.
Читаются только служебные файлы сервисов и сами файлы, которые человек указал; память чужих процессов не трогаем."""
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
    return [name for name, _path in find_exe_paths(folder, depth, limit)]


def find_exe_paths(folder: str, depth: int = 2, limit: int = 3) -> list:
    """То же, но с путями: [(имя exe в нижнем регистре, полный путь)]."""
    found = []
    base_depth = folder.rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(folder):
        if root.count(os.sep) - base_depth >= depth:
            dirs[:] = []
        for fn in files:
            low = fn.lower()
            if low.endswith(".exe") and not any(p in low for p in SKIP_EXE_PARTS):
                try:
                    found.append((os.path.getsize(os.path.join(root, fn)), low, os.path.join(root, fn)))
                except OSError:
                    pass
    found.sort(reverse=True)
    out, seen = [], set()
    for _size, name, path in found:
        if name not in seen:
            seen.add(name)
            out.append((name, path))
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


# ---------- программы из диспетчера задач ----------
# Служебные программы Windows и сама программа: в списке «Запущенные» они только мешают.
SYSTEM_EXES = {"explorer.exe", "applicationframehost.exe", "textinputhost.exe", "systemsettings.exe",
               "searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
               "lockapp.exe", "widgets.exe", "dwm.exe", "taskmgr.exe", "hd2_rpc.exe", "pythonw.exe",
               "runtimebroker.exe", "csrss.exe", "winlogon.exe", "sihost.exe", "ctfmon.exe"}


def window_titles() -> dict:
    """{pid: заголовок} видимых окон верхнего уровня: то, что диспетчер задач показывает как «Приложения».
    Только Windows (EnumWindows); в остальных системах пусто."""
    if sys.platform != "win32":
        return {}
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    out = {}
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        try:
            if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):     # 4 = GW_OWNER: окно без хозяина
                n = user32.GetWindowTextLengthW(hwnd)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(hwnd, buf, n + 1)
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    out.setdefault(pid.value, buf.value)
        except Exception:
            pass
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    return out


# Краткие названия известных программ: в статусе «Blender», а не «Blender.exe» и не длинный заголовок окна.
KNOWN_NAMES = {
    "mspaint.exe": "Paint", "paintdotnet.exe": "Paint.NET", "krita.exe": "Krita", "gimp.exe": "GIMP",
    "clipstudiopaint.exe": "Clip Studio Paint", "sai.exe": "PaintTool SAI", "sai2.exe": "PaintTool SAI",
    "medibangpaint.exe": "MediBang Paint", "firealpaca.exe": "FireAlpaca", "photoshop.exe": "Photoshop",
    "aseprite.exe": "Aseprite", "inkscape.exe": "Inkscape", "blender.exe": "Blender", "unity.exe": "Unity",
}
_GIMP = re.compile(r"^gimp-\d[\d.]*\.exe$")


def short_name(exe: str) -> str:
    """Краткое название известной программы по имени exe или пустая строка."""
    exe = (exe or "").lower()
    return KNOWN_NAMES.get(exe) or ("GIMP" if _GIMP.match(exe) else "")


def file_description(path: str) -> str:
    """Описание программы из свойств exe: именно его диспетчер задач показывает как имя приложения
    («Blender», «Paint»). Только Windows; при любой неудаче пустая строка."""
    if sys.platform != "win32" or not path:
        return ""
    try:
        import ctypes
        from ctypes import wintypes
        ver = ctypes.windll.version
        size = ver.GetFileVersionInfoSizeW(path, None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        if not ver.GetFileVersionInfoW(path, 0, size, buf):
            return ""
        ptr, n = ctypes.c_void_p(), wintypes.UINT()
        if not ver.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(n)) or n.value < 4:
            return ""
        lang, codepage = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_ushort * 2)).contents
        sub = "\\StringFileInfo\\%04x%04x\\FileDescription" % (lang, codepage)
        if not ver.VerQueryValueW(buf, sub, ctypes.byref(ptr), ctypes.byref(n)) or n.value < 2:
            return ""
        return ctypes.wstring_at(ptr.value, n.value - 1).strip()[:128]
    except Exception:
        return ""


def auto_name(exe: str, path: str = "", pid=None, titles=None) -> str:
    """Название «как в диспетчере задач»: проект Unity из заголовка окна, краткое известное имя,
    описание из свойств exe, иначе имя файла."""
    exe = (exe or "").lower()
    if exe == "unity.exe":
        return refine_name(exe, "", pid, titles) or "Unity"
    return short_name(exe) or file_description(path) or pretty_name(exe)


def refine_name(exe: str, current: str, pid=None, titles=None) -> str:
    """Название для статуса запущенной программы. У редактора Unity это проект из заголовка окна
    («FemBeast - FEMBEAST - Windows, Mac, Linux - Unity 2022.3.22f1* <DX11>» -> «FemBeast»), так что
    при смене проекта название меняется само. Для остальных остаётся current."""
    if (exe or "").lower() == "unity.exe" and pid is not None:
        titles = window_titles() if titles is None else titles
        return unity_title_project(titles.get(pid, "")) or current
    return current


def pretty_name(exe: str) -> str:
    """«blender.exe» -> «Blender», «my_game-x64.exe» -> «My Game X64»; если регистр уже смешанный, оставляем как есть."""
    known = short_name(exe)
    if known:
        return known
    stem = re.sub(r"[_\-.]+", " ", os.path.splitext(exe)[0]).strip()
    return stem if stem != stem.lower() else stem.title()


def unity_product_name(exe_path: str) -> str:
    """Название игры, собранной в Unity: вторая строка файла «<имя>_Data/app.info» рядом с exe."""
    if not exe_path:
        return ""
    base, _ext = os.path.splitext(exe_path)
    lines = _read(base + "_Data" + os.sep + "app.info").splitlines()
    return lines[1].strip()[:128] if len(lines) >= 2 else ""


def unity_project_name(folder: str) -> str:
    """Название проекта Unity по <папка>/ProjectSettings/ProjectSettings.asset (поле productName)."""
    text = _read(os.path.join(folder, "ProjectSettings", "ProjectSettings.asset"))
    m = re.search(r"^\s*productName:\s*(.+?)\s*$", text, re.M)
    return m.group(1).strip("'\"")[:128] if m else ""


def unity_title_project(title: str) -> str:
    """Заголовок окна редактора «Проект - Сцена - Платформа - Unity 2022.3.10f1 <DX11>» -> «Проект»."""
    if " - Unity " not in (title or ""):
        return ""
    parts = title.split(" - ")
    idx = max((i for i, p in enumerate(parts) if p.startswith("Unity ")), default=len(parts))
    # проект, сцена, платформа, версия: название проекта может само содержать « - »
    return (" - ".join(parts[:idx - 2]) if idx >= 3 else parts[0]).strip()[:128]


def unity_hub_projects(path: str = "") -> list:
    """Проекты из Unity Hub (%APPDATA%\\UnityHub\\projects-v1.json). Формат файла у Unity менялся,
    поэтому разбор терпимый: ищем в JSON любые записи с полем path (и title, если есть)."""
    path = path or os.path.join(os.environ.get("APPDATA", ""), "UnityHub", "projects-v1.json")
    try:
        data = json.loads(_read(path))
    except ValueError:
        return []
    out, seen = [], set()

    def walk(node):
        if isinstance(node, dict):
            p = node.get("path")
            if isinstance(p, str) and p and p not in seen:
                seen.add(p)
                name = str(node.get("title") or "").strip() or unity_project_name(p) or os.path.basename(p.rstrip("\\/"))
                if name:
                    out.append({"name": name[:128], "source": "Unity", "dir": p, "exe": "unity.exe"})
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return out


def is_unity_project(folder: str) -> bool:
    return os.path.isfile(os.path.join(folder, "ProjectSettings", "ProjectSettings.asset")) or (
        os.path.isdir(os.path.join(folder, "Assets")) and os.path.isdir(os.path.join(folder, "ProjectSettings")))


def unity_recent_projects() -> list:
    """Пути проектов из последних открытых редактором Unity (реестр Windows, RecentlyUsedProjectPaths-N)."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
        out = []
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Unity Technologies") as root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(root, sub) as key:
                        j = 0
                        while True:
                            try:
                                name, value, _kind = winreg.EnumValue(key, j)
                            except OSError:
                                break
                            j += 1
                            if name.startswith("RecentlyUsedProjectPaths-") and isinstance(value, (bytes, bytearray)):
                                path = bytes(value).split(b"\0", 1)[0].decode("utf-8", "replace").strip()
                                if path:
                                    out.append(os.path.normpath(path))
                except OSError:
                    continue
        return out
    except Exception:
        return []


def default_unity_roots() -> list:
    home = os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    return [docs, os.path.join(docs, "Unity Projects"), os.path.join(docs, "UnityProjects"), os.path.join(docs, "Unity"),
            os.path.join(home, "Desktop"), os.path.join(home, "Unity Projects"), os.path.join(home, "source", "repos")]


def find_unity_projects(roots, depth: int = 1) -> list:
    """Папки проектов Unity внутри roots (на глубину depth)."""
    found = []

    def scan(folder, left):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return
        for n in names:
            path = os.path.join(folder, n)
            if n.startswith(".") or not os.path.isdir(path):
                continue
            if is_unity_project(path):
                found.append(path)
            elif left > 0:
                scan(path, left - 1)

    for root in roots:
        scan(root, depth - 1)
    return found


def unity_projects(hub_path: str = "", roots=None) -> list:
    """Проекты Unity из всех источников: Unity Hub, недавние проекты редактора (реестр), типичные папки."""
    items, seen = [], set()

    def add(item):
        key = os.path.normcase(os.path.normpath(item["dir"])) if item.get("dir") else item["name"].lower()
        if key not in seen:
            seen.add(key)
            items.append(item)

    for it in unity_hub_projects(hub_path):
        add(it)
    for path in unity_recent_projects() + find_unity_projects(default_unity_roots() if roots is None else roots):
        if os.path.isdir(path):
            name = unity_project_name(path) or os.path.basename(path.rstrip("\\/"))
            add({"name": name, "source": "Unity", "dir": path, "exe": "unity.exe"})
    return items


def running_apps(all_procs: bool = False, titles=None) -> list:
    """Запущенные программы как в диспетчере задач. По умолчанию только «Приложения» (у них есть окно);
    all_procs=True добавляет фоновые процессы (кроме папки Windows)."""
    titles = window_titles() if titles is None else titles
    win_dir = os.environ.get("SystemRoot", r"C:\Windows").lower()
    out, seen = [], set()
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            pid, base = proc.info.get("pid"), (proc.info.get("name") or "").lower()
            exe = proc.info.get("exe") or ""
        except psutil.Error:
            continue
        if not base or base in seen or base in SYSTEM_EXES or pid == os.getpid():
            continue
        if pid not in titles and not (all_procs and not exe.lower().startswith(win_dir)):
            continue
        seen.add(base)
        title = titles.get(pid, "")
        name, source = short_name(base) or file_description(exe) or pretty_name(base), \
            "window" if pid in titles else "process"
        project = unity_title_project(title) if base == "unity.exe" else ""
        built = unity_product_name(exe)
        if project or built:
            name, source = project or built, "Unity"
        out.append({"name": name, "source": source, "dir": os.path.dirname(exe), "exe": base,
                    "title": title, "running": True})
    return out


def item_from_exe(path: str) -> dict:
    """Программа по выбранному вручную exe. Игры на Unity узнаются по «<имя>_Data/app.info»."""
    base = os.path.basename(path).lower()
    built = unity_product_name(path)
    return {"name": built or pretty_name(base), "source": "Unity" if built else "file",
            "dir": os.path.dirname(path), "exe": base, "running": False}


def items_from_folder(folder: str) -> list:
    """Что можно добавить из выбранной папки: проект Unity (редактор) либо самые крупные exe игры."""
    project = unity_project_name(folder)
    if project or is_unity_project(folder):
        name = project or os.path.basename(folder.rstrip("\\/"))
        return [{"name": name, "source": "Unity", "dir": folder, "exe": "unity.exe", "running": False}]
    inside = find_unity_projects([folder], depth=2)           # выбрали папку, где лежат несколько проектов
    if inside:
        return [{"name": unity_project_name(p) or os.path.basename(p), "source": "Unity", "dir": p,
                 "exe": "unity.exe", "running": False} for p in inside]
    return [item_from_exe(path) for _name, path in find_exe_paths(folder)]


def list_programs(steam_root=None, epic_dir: str = "", all_procs: bool = False, titles=None,
                  hub_path: str = "", unity_roots=None) -> list:
    """Всё, из чего можно выбирать: [{name, source, dir, exe, running}], без повторов по названию."""
    items = []
    for fn in (lambda: steam_games(steam_root_path() if steam_root is None else steam_root),
               lambda: epic_games(epic_dir), gog_games, lambda: unity_projects(hub_path, unity_roots), running_games,
               lambda: running_apps(all_procs, titles)):
        try:
            items += fn()
        except Exception:
            pass
    taken = {it["exe"] for it in items if it.get("running") and it.get("source") != "window" and it.get("exe")
             and it.get("source") != "process"}
    items = [it for it in items if not (it.get("source") in ("window", "process") and it.get("exe") in taken)]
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
