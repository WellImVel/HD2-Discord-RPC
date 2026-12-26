"""Переключение на другую версию: список релизов на GitHub и копии exe, сохранённые на этом компьютере."""
import json
import os
import shutil

from .config import APP_VERSION
from .updates import MIN_EXE_SIZE, config_dir, normalize_source, parse_version, release_info

KEEP_LOCAL = 4
ROLLBACK_SINCE = (2, 4, 0)          # с этой версии программа сообщает bat-файлу, что запустилась


def versions_dir() -> str:
    return os.path.join(config_dir(), "versions")


def local_versions(min_size: int = MIN_EXE_SIZE) -> dict:
    """{номер версии: путь к сохранённому exe}."""
    out = {}
    try:
        names = os.listdir(versions_dir())
    except OSError:
        return out
    for name in names:
        if name.startswith("hd2_rpc-") and name.endswith(".exe"):
            path = os.path.join(versions_dir(), name)
            try:
                if os.path.getsize(path) >= min_size:
                    out[name[len("hd2_rpc-"):-len(".exe")]] = path
            except OSError:
                pass
    return out


def keep_copy(exe: str, version: str = APP_VERSION, keep: int = KEEP_LOCAL) -> str:
    """Откладывает копию работающего exe, чтобы к этой версии можно было вернуться без интернета."""
    os.makedirs(versions_dir(), exist_ok=True)
    dst = os.path.join(versions_dir(), "hd2_rpc-%s.exe" % version)
    src = os.stat(exe)
    try:
        old = os.stat(dst)
        if old.st_size == src.st_size and int(old.st_mtime) == int(src.st_mtime):
            return dst
    except OSError:
        pass
    shutil.copy2(exe, dst + ".tmp")
    os.replace(dst + ".tmp", dst)
    others = [p for v, p in local_versions(0).items() if p != dst]
    for path in sorted(others, key=os.path.getmtime, reverse=True)[keep - 1:]:
        try:
            os.remove(path)
        except OSError:
            pass
    return dst


def releases_url(source: str) -> str:
    """Адрес списка релизов или "", если источник обновлений не репозиторий GitHub."""
    url = normalize_source(source)
    if url.startswith("https://api.github.com/repos/") and url.endswith("/releases/latest"):
        return url[:-len("/latest")] + "?per_page=20"
    return ""


def fetch_releases(source: str, timeout: float = 8.0) -> list:
    url = releases_url(source)
    if not url:
        return []
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "hd2_rpc/" + APP_VERSION,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read(4 * 1024 * 1024).decode("utf-8", "replace"))
    out = []
    for obj in data if isinstance(data, list) else []:
        if isinstance(obj, dict) and not obj.get("draft"):
            try:
                out.append(release_info(obj))
            except ValueError:
                pass
    return out


def version_label(tag: str) -> str:
    """«v2.4.0» -> «2.4.0»."""
    return str(tag).strip().lstrip("vV")


def merge(releases: list, local: dict, current: str = APP_VERSION) -> list:
    """Одна строка на версию, новые сверху: {"version", "release", "path", "current"}."""
    rows = {}

    def row(version):
        key = parse_version(version)
        return rows.setdefault(key, {"version": version_label(version), "release": None, "path": "",
                                     "current": key == parse_version(current)})

    for info in releases:
        if info.get("download"):
            row(info["version"])["release"] = info
    for version, path in local.items():
        row(version)["path"] = path
    row(current)
    return [rows[k] for k in sorted(rows, reverse=True)]
