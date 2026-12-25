"""Режим «Другие игры»: показывать в статусе любую игру, кроме Helldivers 2.

Два источника названий:
  1. Ваш список (строки «процесс.exe = Название»).
  2. По желанию: список игр самого Discord (публичный каталог «detectable applications»).
     Он скачивается ТОЛЬКО по кнопке в окне и лежит в %APPDATA%\\hd2_rpc\\known_games.json.
Программа лишь читает имена процессов (и путь к exe, чтобы не путать одинаковые имена);
в сам процесс игры она не заглядывает."""
import json
import os
import re

import psutil

from .config import PROCESS_NAME, config_path

DETECTABLE_URL = "https://discord.com/api/v9/applications/detectable"

# Слишком общие имена файлов: по ним игру не определяем, чтобы не ловить лаунчеры и служебные программы.
GENERIC = {
    "launcher.exe", "game.exe", "client.exe", "main.exe", "start.exe", "setup.exe", "updater.exe",
    "launch.exe", "app.exe", "install.exe", "bootstrapper.exe", "steam.exe", "steamwebhelper.exe",
    "epicgameslauncher.exe", "javaw.exe", "java.exe", "python.exe", "pythonw.exe", "node.exe",
    "chrome.exe", "msedge.exe", "firefox.exe", "discord.exe", "explorer.exe", "cmd.exe",
    "powershell.exe", "code.exe", "game64.exe", "play.exe", "run.exe", "win64.exe", "editor.exe",
}


# Эвристика для игр, которых нет в каталоге: запущенный exe лежит в папке игр Steam / Epic / GOG и т.п.
# Название берётся из имени папки игры.
_LIBRARY = re.compile(
    r"(?:^|/)(?:steamapps/common|epic games|gog galaxy/games|gog games|ubisoft game launcher/games|"
    r"ea games|origin games|xboxgames)/([^/]+)/", re.I)
SKIP_FOLDERS = {"launcher", "epic online services", "steamworks shared", "steamvr", "directxredist",
                "easyanticheat", "battleye", "redist", "_commonredist", "steam controller configs",
                "proton experimental", "steam linux runtime", "wallpaper engine", "steamlinuxruntime"}
SKIP_EXE_PARTS = ("crash", "easyanticheat", "easy anti", "beclient", "battleye", "redist", "dxsetup",
                  "unins", "setup", "install", "launcher", "webhelper", "cefsharp", "report", "bugsplat",
                  "updater", "service", "helper", "eac_", "vc_", "dotnet", "unitycrash", "benchmark",
                  "editor", "server")


def guess_from_path(base: str, exe_path: str):
    """Название игры по пути к exe (Steam/Epic/GOG...) или None."""
    path = exe_path.replace("\\", "/")
    m = _LIBRARY.search(path + "/") if path else None
    if not m or not base.endswith(".exe") or any(p in base for p in SKIP_EXE_PARTS):
        return None
    folder = m.group(1).strip()
    if norm(folder) in {norm(x) for x in SKIP_FOLDERS} or not folder:
        return None
    return folder.replace("_", " ")[:128]


def known_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "known_games.json")


def norm(text: str) -> str:
    """Для сравнения названий: без регистра, _ - . как пробелы."""
    return " ".join(re.sub(r"[_\-.]+", " ", str(text).lower()).split())


def compact(text: str) -> str:
    """Для сравнения названий без оглядки на пробелы и знаки: «OVR Advanced Settings» == «OVR AdvancedSettings»."""
    return re.sub(r"[\W_]+", "", str(text).lower())


# Программы, которые лежат рядом с играми (или есть в каталоге), но играми не являются.
BUILTIN_IGNORE = {
    "wallpaper engine", "wallpaper64.exe", "wallpaper32.exe", "wallpaperservice32.exe", "ui32.exe",
    "lively wallpaper", "livelywpf.exe", "rainmeter", "rainmeter.exe", "soundpad", "soundpad.exe",
    "steamvr", "vrserver.exe", "vrmonitor.exe", "vrcompositor.exe", "steam link", "spacewar",
    "obs studio", "obs64.exe", "obs32.exe", "blender", "blender.exe", "krita.exe", "aseprite.exe",
    "vseeface.exe", "vtube studio", "vtubestudio.exe", "msiafterburner.exe", "rtss.exe",
    "nvcontainer.exe", "steamwebhelper.exe", "gamebar.exe", "xboxpcapp.exe",
}


def parse_ignore(text: str) -> set:
    out = set(BUILTIN_IGNORE) | {norm(x) for x in BUILTIN_IGNORE} | {compact(x) for x in BUILTIN_IGNORE}
    for line in (text or "").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(line.lower())
            out.add(norm(line))
            out.add(compact(line))
    return out


def is_ignored(base: str, name: str, ignore: set) -> bool:
    stem = os.path.splitext(base)[0]
    return (base in ignore or norm(base) in ignore or norm(name) in ignore
            or compact(base) in ignore or compact(stem) in ignore or compact(name) in ignore)


AUTO_NAME = "*"


def parse_manual(text: str) -> dict:
    """«eldenring.exe = Elden Ring» по строке -> {"eldenring.exe": "Elden Ring"}. # - комментарий.
    «unity.exe = *» или просто «unity.exe» - название определяется само (AUTO_NAME)."""
    out = {}
    for line in (text or "").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" in line:
            exe, name = (p.strip() for p in line.split("=", 1))
        else:
            exe, name = line, AUTO_NAME if line.lower().endswith(".exe") and " " not in line else ""
        if exe and name:
            out[os.path.basename(exe.replace("\\", "/")).lower()] = name[:128]
    return out


def parse_detectable(data) -> dict:
    """Каталог Discord -> {имя файла: [(хвост пути, название), ...]} только для Windows и не лаунчеров."""
    index = {}
    for app in data if isinstance(data, list) else []:
        name = str(app.get("name") or "").strip()
        if not name:
            continue
        for ex in app.get("executables") or []:
            if ex.get("is_launcher") or ex.get("os") != "win32":
                continue
            path = str(ex.get("name") or "").lstrip(">").replace("\\", "/").lower()
            base = path.rsplit("/", 1)[-1]
            if not base.endswith(".exe"):
                continue
            tail = path if "/" in path else ""
            if not tail and base in GENERIC:
                continue
            entry = (tail, name[:128])
            if entry not in index.setdefault(base, []):
                index[base].append(entry)
    return index


def save_known(index: dict) -> None:
    with open(known_path(), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))


def load_known() -> dict:
    try:
        with open(known_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return {k: [tuple(e) for e in v] for k, v in data.items()} if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def download_known(url: str = DETECTABLE_URL, timeout: float = 20.0) -> int:
    """Скачивает каталог игр Discord, сохраняет сжатую версию. Возвращает число exe-файлов."""
    import urllib.request
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("bad url")
    req = urllib.request.Request(url, headers={"User-Agent": "hd2_rpc"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read(40 * 1024 * 1024).decode("utf-8", "replace"))
    index = parse_detectable(data)
    if not index:
        raise ValueError("empty list")
    save_known(index)
    return len(index)


def match_known(index: dict, base: str, exe_path: str):
    for tail, name in index.get(base, ()):
        if not tail or exe_path.replace("\\", "/").lower().endswith("/" + tail.lstrip("/")):
            return name
    return None


def _choose(hits, front_pid=None, prefer_pid=None):
    """Из процессов с одним и тем же exe (например, несколько окон Unity) берёт тот, чьё окно сейчас в фокусе;
    если фокус не у них, прежний выбор (чтобы статус не прыгал); иначе самый первый."""
    by_pid = {item[0].pid: item for item in hits}
    for pid in (front_pid, prefer_pid):
        if pid in by_pid:
            return by_pid[pid]
    return hits[0]


def find_other_game(manual: dict, known: dict, use_known: bool, guess: bool = False, ignore=None,
                    front_pid=None, prefer_pid=None):
    """Ищет запущенную игру из списка. Возвращает (процесс, название) или None.
    front_pid - процесс с окном в фокусе, prefer_pid - тот, что показывался в прошлый раз: они нужны, когда
    одна и та же программа запущена несколько раз (несколько редакторов Unity)."""
    ignore = ignore if ignore is not None else parse_ignore("")
    primary, guessed = [], []
    for proc in psutil.process_iter(["name", "exe"] if guess else ["name"]):
        try:
            base = (proc.info.get("name") or "").lower()
            if not base or base == PROCESS_NAME:
                continue
            if base in manual:
                primary.append((proc, manual[base], base))
                continue
            if use_known and base in known:
                try:
                    path = proc.exe()
                except (psutil.Error, OSError):
                    path = ""
                name = match_known(known, base, path)
                if name and not is_ignored(base, name, ignore):
                    primary.append((proc, name, base))
                    continue
            if guess:
                name = guess_from_path(base, proc.info.get("exe") or "")
                if name and not is_ignored(base, name, ignore):
                    guessed.append((proc, name, base))
        except psutil.Error:
            continue
    if primary:
        same = [h for h in primary if h[2] == primary[0][2]]
        proc, name, _base = _choose(same, front_pid, prefer_pid)
        return proc, name
    if guessed:
        def started(item):
            try:
                return item[0].create_time()
            except psutil.Error:
                return float("inf")
        earliest = min(guessed, key=started)       # если запущено несколько процессов игры - самый ранний
        same = [h for h in guessed if h[2] == earliest[2]]
        same.sort(key=started)
        proc, name, _base = _choose(same, front_pid, prefer_pid)
        return proc, name
    return None
