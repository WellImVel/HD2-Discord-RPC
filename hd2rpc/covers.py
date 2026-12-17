"""Обложка игры для режима «Другие игры».

Берётся из Steam: если игра установлена через Steam, номер (appid) читается из манифеста в её библиотеке;
иначе ищем по названию в поиске магазина Steam (берём только точное совпадение имени, чтобы не
подставить чужую картинку). Найденная ссылка кладётся в large_image статуса; Discord подтягивает
картинку по ссылке сам. В сеть уходит только название игры (запрос к store.steampowered.com) и
проверка, что картинка существует. Результаты хранятся в %APPDATA%\\hd2_rpc\\covers.json."""
import glob
import json
import os
import re
import urllib.parse
import urllib.request

from .config import config_path



def _key(text: str) -> str:
    """Для сравнения названий: только буквы и цифры (двоеточия, дефисы, регистр не важны)."""
    return re.sub(r"[\W_]+", "", str(text).lower())

SEARCH_URL = "https://store.steampowered.com/api/storesearch/?term=%s&cc=us&l=en"
# По порядку: вертикальная обложка (в Discord обрежется по центру), затем широкая шапка магазина.
IMAGE_URLS = (
    "https://cdn.cloudflare.steamstatic.com/steam/apps/%d/library_600x900.jpg",
    "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/%d/library_600x900.jpg",
    "https://cdn.cloudflare.steamstatic.com/steam/apps/%d/header.jpg",
    "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/%d/header.jpg",
)
_STEAM_PATH = re.compile(r"^(.*?[/]steamapps)/common/([^/]+)/", re.I)


def _request(url: str, method: str = "GET", timeout: float = 6.0):
    return urllib.request.urlopen(
        urllib.request.Request(url, method=method, headers={"User-Agent": "hd2_rpc"}), timeout=timeout)


def http_json(url: str):
    with _request(url) as resp:
        return json.loads(resp.read(512 * 1024).decode("utf-8", "replace"))


def url_exists(url: str) -> bool:
    try:
        with _request(url, "HEAD") as resp:
            return resp.status == 200
    except Exception:
        return False


def appid_from_exe(exe_path: str):
    """Номер Steam-приложения по пути к exe внутри steamapps/common/<папка>/ или None."""
    m = _STEAM_PATH.match((exe_path or "").replace("\\", "/") + "")
    if not m:
        return None
    steamapps, folder = m.group(1), m.group(2).lower()
    for acf in glob.glob(os.path.join(steamapps, "appmanifest_*.acf")):
        try:
            with open(acf, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        inst = re.search(r'"installdir"\s+"([^"]*)"', text)
        app = re.search(r'"appid"\s+"(\d+)"', text)
        if inst and app and inst.group(1).lower() == folder:
            return int(app.group(1))
    return None


def appid_from_search(name: str):
    try:
        data = http_json(SEARCH_URL % urllib.parse.quote(name))
    except Exception:
        return None
    for item in (data.get("items") or []) if isinstance(data, dict) else []:
        if item.get("type", "app") == "app" and _key(item.get("name", "")) == _key(name):
            try:
                return int(item["id"])
            except (KeyError, ValueError, TypeError):
                return None
    return None


def cache_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "covers.json")


def _load_cache() -> dict:
    try:
        with open(cache_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def find_cover(name: str, exe_path: str = "") -> str:
    """Ссылка на обложку или "" (если не нашли). Положительные ответы запоминаются на диске."""
    key = _key(name)
    cache = _load_cache()
    if cache.get(key):
        return cache[key]
    appid = appid_from_exe(exe_path) or appid_from_search(name)
    if not appid:
        return ""
    for template in IMAGE_URLS:
        url = template % appid
        if url_exists(url):
            cache[key] = url
            try:
                with open(cache_path(), "w", encoding="utf-8") as f:
                    json.dump(cache, f, ensure_ascii=False)
            except OSError:
                pass
            return url
    return ""


def download_image(url: str, limit: int = 2 * 1024 * 1024) -> bytes:
    """Картинка для предпросмотра в окне."""
    if not url.lower().startswith("https://"):
        raise ValueError("https only")
    with _request(url, timeout=8.0) as resp:
        return resp.read(limit)
