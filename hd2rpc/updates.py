"""Проверка и установка обновлений.

Источник версии (по умолчанию UPDATE_SOURCE из config.py; можно переопределить ключом update_url в config.json):
  1. «владелец/репозиторий» на GitHub (или ссылка на репозиторий): берётся последний Release,
     а exe для скачивания ищется среди его файлов.
  2. Ссылка на маленький файл: JSON {"version", "url", "notes", "download"} или просто номер версии.
Проверка выключается галочкой «Проверять при запуске». Скачивание и замена exe запускаются только по вашему
согласию (или по галочке «Ставить обновления сами»)."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

from .config import APP_VERSION, child_env

MIN_EXE_SIZE = 1024 * 1024          # настоящий exe заметно больше мегабайта
MAX_EXE_SIZE = 300 * 1024 * 1024


def parse_version(text):
    nums = re.findall(r"\d+", str(text))
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(remote, current=None):
    return parse_version(remote) > parse_version(current or APP_VERSION)


def normalize_source(text: str) -> str:
    """«owner/repo» и ссылка на репозиторий GitHub превращаются в адрес API последнего релиза."""
    t = (text or "").strip()
    if re.fullmatch(r"[\w.-]+/[\w.-]+", t):
        return "https://api.github.com/repos/%s/releases/latest" % t
    m = re.match(r"https?://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", t, re.I)
    if m:
        return "https://api.github.com/repos/%s/%s/releases/latest" % m.groups()
    return t


def is_valid_source(text: str) -> bool:
    return normalize_source(text).lower().startswith(("http://", "https://"))


def _https_or_empty(link) -> str:
    link = str(link or "")
    return link if link.lower().startswith(("http://", "https://")) else ""


_HEX64 = re.compile(r"\b[0-9a-fA-F]{64}\b")


def fetch_update_info(source, timeout=6.0):
    """Возвращает {"version", "url", "notes", "download"} (download - прямая ссылка на exe или "")."""
    url = normalize_source(source)
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("ссылка должна начинаться с http:// или https://")
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "hd2_rpc/" + APP_VERSION,
                                               "Accept": "application/vnd.github+json, application/json, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read(512 * 1024).decode("utf-8", "replace").strip()
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        obj = {"version": text.splitlines()[0] if text else ""}
    download = _https_or_empty(obj.get("download"))
    sha256, sha_url = str(obj.get("sha256") or "").lower(), _https_or_empty(obj.get("sha256_url"))
    if "tag_name" in obj:                                   # ответ GitHub Releases
        obj = {"version": obj.get("tag_name"), "url": obj.get("html_url"), "notes": obj.get("body")}
        for asset in json.loads(text).get("assets") or []:
            name = str(asset.get("name") or "").lower()
            if name.endswith(".exe") and not download:
                download = _https_or_empty(asset.get("browser_download_url"))
                digest = str(asset.get("digest") or "")                      # GitHub сам считает sha256 файла
                if digest.lower().startswith("sha256:"):
                    sha256 = digest[7:].lower()
            elif name.endswith(".exe.sha256") or name == "sha256sums.txt":
                sha_url = _https_or_empty(asset.get("browser_download_url"))
    if not str(obj.get("version") or "").strip():
        raise ValueError("в файле нет номера версии")
    return {"version": str(obj["version"]).strip()[:30], "url": _https_or_empty(obj.get("url")),
            "notes": str(obj.get("notes") or "").strip()[:300], "download": download,
            "sha256": sha256 if _HEX64.fullmatch(sha256 or "") else "", "sha256_url": sha_url}


def expected_sha256(info: dict, timeout: float = 10.0) -> str:
    """Ожидаемая контрольная сумма exe: из файла .sha256 у релиза, иначе из данных GitHub; "" если её нет нигде."""
    if info.get("sha256_url"):
        import urllib.request
        try:
            req = urllib.request.Request(info["sha256_url"], headers={"User-Agent": "hd2_rpc/" + APP_VERSION})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                m = _HEX64.search(resp.read(64 * 1024).decode("utf-8", "replace"))
            if m:
                return m.group(0).lower()
        except Exception:
            pass
    return info.get("sha256") or ""


def download_exe(url: str, dest: str, min_size: int = MIN_EXE_SIZE, timeout: float = 30.0, sha256: str = "") -> int:
    """Скачивает exe во временный файл рядом с целью и проверяет, что это похоже на программу Windows."""
    if not url.lower().startswith("https://") and not url.lower().startswith("http://127.0.0.1"):
        raise ValueError("скачивать можно только по https")
    import urllib.request
    tmp = dest + ".part"
    total = 0
    digest = hashlib.sha256()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "hd2_rpc/" + APP_VERSION})
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as f:
            head = b""
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                if not head:
                    head = chunk[:2]
                total += len(chunk)
                digest.update(chunk)
                if total > MAX_EXE_SIZE:
                    raise ValueError("файл слишком большой")
                f.write(chunk)
        if head != b"MZ" or total < min_size:
            raise ValueError("скачанный файл не похож на программу")
        if sha256 and digest.hexdigest() != sha256.lower():
            raise ValueError("контрольная сумма не совпала: файл повреждён или подменён")
        os.replace(tmp, dest)
        return total
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def build_swap_script(new_path: str, cur_path: str, tries: int = 60) -> str:
    """Bat-файл: ждёт, пока работающая программа закроется, подменяет exe и запускает его снова."""
    return (
        "@echo off\r\n"
        "set PYINSTALLER_RESET_ENVIRONMENT=1\r\n"
        "set /a n=0\r\n"
        ":wait\r\n"
        "set /a n+=1\r\n"
        "if %%n%% gtr %(tries)d goto giveup\r\n"
        "ping 127.0.0.1 -n 2 >nul\r\n"
        'move /y "%(new)s" "%(cur)s" >nul 2>&1\r\n'
        "if errorlevel 1 goto wait\r\n"
        'start "" "%(cur)s" --minimized\r\n'
        "goto end\r\n"
        ":giveup\r\n"
        ":end\r\n"
        '(goto) 2>nul & del "%%~f0"\r\n'
    ) % {"new": new_path, "cur": cur_path, "tries": tries}


def schedule_replace(new_path: str, cur_path: str) -> None:
    """Запускает bat-файл замены; после этого программа должна сразу закрыться."""
    fd, script = tempfile.mkstemp(suffix=".bat", prefix="hd2_rpc_update_")
    with os.fdopen(fd, "w", encoding="mbcs" if sys.platform == "win32" else "utf-8", newline="") as f:
        f.write(build_swap_script(new_path, cur_path))
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    subprocess.Popen(["cmd", "/c", script], creationflags=flags, close_fds=True, env=child_env())


def can_self_update() -> bool:
    return bool(getattr(sys, "frozen", False))
