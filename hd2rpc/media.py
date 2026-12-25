"""«Смотрит» / «Слушает» в VRChat: что играет в видеоплеере мира.

VRChat пишет в свой лог ссылку, которую загрузил плеер. Из неё программа показывает в статусе
название ролика (для YouTube и SoundCloud спрашивает его у их публичного oEmbed) либо хотя бы имя сайта.
Саму ссылку в Discord не отправляем и в журнал не пишем: в ней бывают ключи доступа.
Лог не говорит, когда ролик закончился. Поэтому для YouTube программа узнаёт длительность и гасит статус
сама (заодно Discord рисует полосу прогресса), а для остального статус гаснет по таймеру MAX_AGE."""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import APP_VERSION

MAX_AGE = 3600              # через столько секунд после запуска ролика статус «Смотрит» убирается сам
END_GRACE = 20              # запас после конца ролика с известной длительностью (загрузка, пауза в начале)
DURATION_HOSTS = ("youtube.com", "youtu.be")         # у этих сайтов длительность берётся со страницы ролика
_LENGTH = re.compile(r'"lengthSeconds":"(\d{1,6})"')
_TIME_PARAM = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$")
USER_AGENT = "HD2RichPresence/%s (github.com/WellImVel/HD2-Discord-RPC)" % APP_VERSION
OEMBED = {                  # сайт -> адрес oEmbed (публичный, без ключа)
    "youtube.com": "https://www.youtube.com/oembed?format=json&url=%s",
    "youtu.be": "https://www.youtube.com/oembed?format=json&url=%s",
    "soundcloud.com": "https://soundcloud.com/oembed?format=json&url=%s",
}
LISTEN_HOSTS = {"music.youtube.com", "soundcloud.com", "open.spotify.com", "bandcamp.com", "mixcloud.com"}
LISTEN_EXT = (".mp3", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wav", ".m4a")
IGNORED_HOSTS = ("googlevideo.com",)        # это уже готовый поток от YouTube, а не страница ролика
CACHE_MAX = 50


def clean_host(url: str) -> str:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def usable_url(url: str) -> bool:
    """Подходит ли ссылка из лога для показа: http(s) и не готовый поток."""
    p = urllib.parse.urlparse(url or "")
    host = (p.hostname or "").lower()
    return p.scheme in ("http", "https") and bool(host) and not any(
        host == h or host.endswith("." + h) for h in IGNORED_HOSTS)


def kind_of(url: str) -> str:
    """«listen» для музыки и радио, иначе «watch»."""
    p = urllib.parse.urlparse(url)
    host = clean_host(url)
    if host in LISTEN_HOSTS or host.endswith(".bandcamp.com"):
        return "listen"
    return "listen" if p.path.lower().endswith(LISTEN_EXT) else "watch"


def basic_info(url: str) -> dict:
    """Что известно без запросов: имя сайта (для прямых файлов и Twitch чуть точнее)."""
    p = urllib.parse.urlparse(url)
    host = clean_host(url)
    title = host
    name = os.path.basename(urllib.parse.unquote(p.path))
    if host == "twitch.tv" and name:
        title = "Twitch: " + name
    elif "." in name and len(name) <= 80 and name.lower().rsplit(".", 1)[-1] in (
            "mp4", "webm", "mkv", "mov", "m3u8", "ts") + tuple(e[1:] for e in LISTEN_EXT):
        title = name
    return {"kind": kind_of(url), "title": title[:128], "author": "", "thumb": "", "host": host}


def start_offset(url: str) -> int:
    """Секунда, с которой начат ролик по ссылке: ?t=90, &t=1m30s, &start=90 (YouTube). Иначе 0."""
    p = urllib.parse.urlparse(url)
    if not clean_host(url).endswith(DURATION_HOSTS):
        return 0
    q = urllib.parse.parse_qs(p.query)
    raw = (q.get("t") or q.get("start") or [""])[0]
    m = _TIME_PARAM.match(raw.strip().lower()) if raw else None
    if not m or not any(m.groups()):
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return min(h * 3600 + mi * 60 + s, 86400)


def duration_from_page(html: str) -> int:
    """Длительность ролика в секундах из страницы YouTube; 0, если не нашлась (прямые эфиры отдают 0)."""
    m = _LENGTH.search(html or "")
    return int(m.group(1)) if m else 0


def oembed_url(url: str):
    host = clean_host(url)
    for site, template in OEMBED.items():
        if host == site or host.endswith("." + site):
            return template % urllib.parse.quote(url, safe="")
    return None


class MediaResolver:
    """Название и обложка по ссылке. get() не ждёт сети: сразу отдаёт то, что есть, остальное дозагружает в фоне."""

    def __init__(self, fetch=None, fetch_page=None):
        self._fetch = fetch or self._http
        self._fetch_page = fetch_page or self._http_page
        self._info = {}             # url -> полные данные
        self._asked = set()
        self.lock = threading.Lock()

    @staticmethod
    def _http(endpoint: str) -> dict:
        req = urllib.request.Request(endpoint, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read(200000).decode("utf-8", "replace"))

    @staticmethod
    def _http_page(page_url: str) -> str:
        req = urllib.request.Request(page_url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en",
                                                        "Cookie": "CONSENT=YES+1"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read(600000).decode("utf-8", "replace")

    def get(self, url: str) -> dict:
        info = basic_info(url)
        with self.lock:
            done = self._info.get(url)
            ask = done is None and url not in self._asked and (
                oembed_url(url) is not None or clean_host(url).endswith(DURATION_HOSTS))
            if ask:
                self._asked.add(url)        # один запрос на ссылку, даже если он не удался
        if ask:
            threading.Thread(target=self._load, args=(url,), daemon=True).start()
        return dict(info, **done) if done else info

    def _load(self, url: str) -> None:
        extra = {}
        endpoint = oembed_url(url)
        data = None
        if endpoint:
            try:
                data = self._fetch(endpoint)
            except (OSError, ValueError, urllib.error.URLError):
                data = None
        if clean_host(url).endswith(DURATION_HOSTS):
            try:
                seconds = duration_from_page(self._fetch_page(url))
            except (OSError, ValueError, urllib.error.URLError):
                seconds = 0
            if seconds > 0:
                extra["duration"] = seconds
        if not isinstance(data, dict):
            data = {}
        if not data and not extra:
            return
        for src, dst in (("title", "title"), ("author_name", "author"), ("thumbnail_url", "thumb")):
            v = data.get(src)
            if isinstance(v, str) and v.strip():
                extra[dst] = v.strip()[:300] if dst == "thumb" else v.strip()[:128]
        if extra.get("thumb") and not extra["thumb"].startswith("https://"):
            extra.pop("thumb")
        with self.lock:
            if len(self._info) >= CACHE_MAX:
                self._info.pop(next(iter(self._info)))
            self._info[url] = extra


_resolver = None


def resolver() -> MediaResolver:
    global _resolver
    if _resolver is None:
        _resolver = MediaResolver()
    return _resolver


def media_for(snap, now=None, res=None):
    """Данные о ролике для статуса или None (нет ролика / он уже закончился или идёт слишком давно).
    В ответ добавлены: started (когда он начался с учётом ?t=…) и duration, если длительность известна."""
    if not snap or not snap.get("media_url"):
        return None
    now = now if now is not None else time.time()
    info = (res or resolver()).get(snap["media_url"])
    ts = snap.get("media_ts") or 0
    offset = start_offset(snap["media_url"])
    duration = int(info.get("duration") or 0)
    limit = MAX_AGE
    if duration > 0:
        limit = min(MAX_AGE, max(duration - offset, 1) + END_GRACE)
    if now - ts > limit:
        return None
    return dict(info, started=ts - offset)
