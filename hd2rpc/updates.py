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
import shutil
import subprocess
import sys
import tempfile

from .config import APP_VERSION, child_env, config_path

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
    return release_info(obj)


def release_info(obj: dict) -> dict:
    """Разбирает ответ GitHub Releases (или свой маленький JSON) в единый вид."""
    download = _https_or_empty(obj.get("download"))
    sha256, sha_url = str(obj.get("sha256") or "").lower(), _https_or_empty(obj.get("sha256_url"))
    if "tag_name" in obj:                                   # ответ GitHub Releases
        assets = obj.get("assets") or []
        obj = {"version": obj.get("tag_name"), "url": obj.get("html_url"), "notes": obj.get("body")}
        for asset in assets:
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
            "notes": str(obj.get("notes") or "").strip()[:300], "body": str(obj.get("notes") or "").strip()[:4000],
            "download": download,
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


def clean_notes(text: str, limit: int = 4000) -> str:
    """Заметки релиза из Markdown GitHub в простой текст для окна «Что нового»."""
    out = []
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)                  # заголовки
        line = re.sub(r"^\s*[-*+]\s+", "• ", line)                     # маркеры списков
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)               # картинки
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)          # [текст](ссылка) -> текст
        line = re.sub(r"(\*\*|__|`)", "", line)                        # жирный и код
        out.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()[:limit]


def config_dir() -> str:
    return os.path.dirname(config_path())


def flag_paths():
    """(флаг «новая версия запустилась», флаг «обновление откатилось») в папке настроек."""
    return os.path.join(config_dir(), "update_ok.flag"), os.path.join(config_dir(), "update_failed.flag")


def mark_started() -> None:
    """Новая версия сообщает bat-файлу обновления, что дошла до работающего окна (иначе он вернёт старую)."""
    try:
        with open(flag_paths()[0], "w", encoding="utf-8") as f:
            f.write(APP_VERSION)
    except OSError:
        pass


def take_failed_update() -> str:
    """Версия, до которой не удалось обновиться (bat-файл откатил exe), или "". Флаг при этом удаляется."""
    path = flag_paths()[1]
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            version = f.read().strip()[:30] or "?"
        os.remove(path)
        return version
    except OSError:
        return ""


def backup_config(keep: int = 3):
    """Копия настроек перед обновлением: config.backup-<версия>.json, хранятся последние keep штук."""
    src = config_path()
    if not os.path.isfile(src):
        return None
    dst = os.path.join(os.path.dirname(src), "config.backup-%s.json" % APP_VERSION)
    shutil.copy2(src, dst)
    old = sorted((os.path.join(os.path.dirname(src), n) for n in os.listdir(os.path.dirname(src))
                  if n.startswith("config.backup-") and n.endswith(".json")), key=os.path.getmtime, reverse=True)
    for path in old[keep:]:
        try:
            os.remove(path)
        except OSError:
            pass
    return dst


def build_swap_script(new_path: str, cur_path: str, tries: int = 60, ok_flag: str = "", fail_flag: str = "",
                      version: str = "", wait_ok: int = 60) -> str:
    """Bat-файл: ждёт, пока работающая программа закроется, подменяет exe и запускает его снова.
    С ok_flag ещё и откат: перед заменой делается копия старого exe; если новая версия за wait_ok секунд не создала
    ok_flag (то есть не запустилась), она закрывается, старый exe возвращается на место, а в fail_flag пишется версия."""
    rollback = bool(ok_flag and fail_flag)
    bak = cur_path + ".bak"
    lines = ["@echo off", "set PYINSTALLER_RESET_ENVIRONMENT=1"]
    if rollback:
        lines.append('copy /y "@CUR@" "@BAK@" >nul 2>&1')
    lines += ["set /a n=0", ":wait", "set /a n+=1", "if %n% gtr @TRIES@ goto giveup", "ping 127.0.0.1 -n 2 >nul",
              'move /y "@NEW@" "@CUR@" >nul 2>&1', "if errorlevel 1 goto wait"]
    if rollback:
        lines += ['del "@OK@" >nul 2>&1', 'start "" "@CUR@" --minimized', "set /a m=0", ":check",
                  'if exist "@OK@" goto good', "set /a m+=1", "if %m% gtr @WAITOK@ goto bad",
                  "ping 127.0.0.1 -n 2 >nul", "goto check",
                  ":good", 'del "@BAK@" >nul 2>&1', "goto end",
                  ":bad", 'taskkill /f /im "@EXE@" >nul 2>&1', "ping 127.0.0.1 -n 4 >nul",
                  '>"@FAIL@" echo @VERSION@', "set /a r=0",
                  ":restore", "set /a r+=1", "if %r% gtr 20 goto end",
                  'move /y "@BAK@" "@CUR@" >nul 2>&1', "if errorlevel 1 goto restorewait",
                  'start "" "@CUR@" --minimized', "goto end",
                  ":restorewait", "ping 127.0.0.1 -n 2 >nul", "goto restore",
                  ":giveup", 'del "@BAK@" >nul 2>&1']
    else:
        lines += ['start "" "@CUR@" --minimized', "goto end", ":giveup"]
    lines += [":end", '(goto) 2>nul & del "%~f0"']
    text = "\r\n".join(lines) + "\r\n"
    for key, value in (("@NEW@", new_path), ("@CUR@", cur_path), ("@BAK@", bak), ("@OK@", ok_flag),
                       ("@FAIL@", fail_flag), ("@EXE@", os.path.basename(cur_path.replace("\\", "/"))),
                       ("@VERSION@", re.sub(r"[^\w.+-]", "", version) or "unknown"),
                       ("@TRIES@", str(tries)), ("@WAITOK@", str(wait_ok))):
        text = text.replace(key, value)
    return text


def schedule_replace(new_path: str, cur_path: str, version: str = "", rollback: bool = True) -> None:
    """Запускает bat-файл замены (с откатом, если новая версия не запустится); после этого программа должна закрыться."""
    ok_flag, fail_flag = flag_paths() if rollback else ("", "")
    fd, script = tempfile.mkstemp(suffix=".bat", prefix="hd2_rpc_update_")
    with os.fdopen(fd, "w", encoding="mbcs" if sys.platform == "win32" else "utf-8", newline="") as f:
        f.write(build_swap_script(new_path, cur_path, ok_flag=ok_flag, fail_flag=fail_flag, version=version))
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    subprocess.Popen(["cmd", "/c", script], creationflags=flags, close_fds=True, env=child_env())


def can_self_update() -> bool:
    return bool(getattr(sys, "frozen", False))
