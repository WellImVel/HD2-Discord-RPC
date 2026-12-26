"""VRChat в Discord: где сейчас игрок (мир, тип инстанса, число игроков).

Всё берётся из текстового лога VRChat (%LOCALAPPDATA%Low\\VRChat\\VRChat\\output_log_*.txt).
Память игры и сеть VRChat не трогаются: логин в VRChat не нужен. Обратная сторона: из лога нельзя узнать
картинку мира и максимум игроков (они берутся из API после входа в аккаунт)."""
import os
import re
import time

import psutil

from .i18n import T
from .media import usable_url

PROCESS_NAME = "vrchat.exe"
STEAMVR_PROCESSES = {"vrserver.exe", "vrcompositor.exe"}
HIDDEN_TYPES = {"Invite", "Invite+", "Group", "Group+"}        # у них название мира по умолчанию не показываем
PUBLIC_TYPES = {"Public"}

_TS = re.compile(r"^(\d{4}\.\d\d\.\d\d \d\d:\d\d:\d\d) ")
_TAG = r"\[(?:Behaviour|RoomManager|NetworkManager)\] "
_JOINING = re.compile(_TAG + r"Joining (wrld_[0-9a-fA-F-]+):(\S+)")
_ROOM_NAME = re.compile(_TAG + r"(?:Entering Room|Joining or Creating Room): (.+?)\s*$")
_PLAYER = re.compile(_TAG + r"OnPlayer(Joined|Left) (.+?)(?: \((usr_[0-9a-fA-F-]+)\))?\s*$")
_VIDEO_ERROR = re.compile(r"\[Video Playback\].*\b(?:error|failed|unable to|could not|couldn't)\b", re.I)
_VIDEO = re.compile(r"\[Video Playback\] (?:Attempting to resolve|Resolving) URL '(.+?)'\s*$")
_LEFT_ROOM = re.compile(_TAG + r"OnPlayerLeftRoom\s*$")


def _timestamp(line: str):
    m = _TS.match(line)
    if m:
        try:
            return int(time.mktime(time.strptime(m.group(1), "%Y.%m.%d %H:%M:%S")))
        except (ValueError, OverflowError):
            pass
    return None


def default_log_dir() -> str:
    override = os.environ.get("HD2_RPC_VRC_LOGS")
    if override:
        return override
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(os.path.dirname(local), "LocalLow", "VRChat", "VRChat")


def parse_instance(instance_id: str) -> dict:
    """«12345~private(usr_x)~canRequestInvite~region(eu)» -> тип, номер, регион."""
    parts = (instance_id or "").split("~")
    flags = {}
    for p in parts[1:]:
        m = re.match(r"(\w+)(?:\((.*)\))?$", p)
        if m:
            flags[m.group(1)] = m.group(2) or ""
    if "group" in flags:
        kind = {"public": "Group Public", "plus": "Group+"}.get(flags.get("groupAccessType", ""), "Group")
    elif "private" in flags:
        kind = "Invite+" if "canRequestInvite" in flags else "Invite"
    elif "friends" in flags:
        kind = "Friends"
    elif "hidden" in flags:
        kind = "Friends+"
    else:
        kind = "Public"
    return {"number": parts[0], "type": kind, "region": (flags.get("region") or "us").upper(),
            "public": kind in ("Public", "Group Public")}


class VRChatTracker:
    """Читает свежий лог VRChat по кусочкам и помнит текущий мир."""

    def __init__(self, log_dir=None):
        self.dir = log_dir or default_log_dir()
        self.path = None
        self.offset = 0
        self.buf = b""
        self._reset_world()

    def _reset_world(self) -> None:
        self.world_id = ""
        self.instance_id = ""
        self.world_name = ""
        self.players = set()
        self.since = None
        self.in_world = False
        self.media_url = ""             # последняя ссылка, которую загрузил видеоплеер мира
        self.media_ts = None
        self._name_ts = None            # когда в логе встретилось название мира (оно может идти раньше «Joining»)

    def newest_log(self):
        """Самый свежий лог из выбранной папки и стандартной. Стандартная смотрится всегда: в поле часто
        указывают папку кэша VRChat, а логи при переносе кэша остаются в LocalLow."""
        best, best_t = None, -1.0
        for folder in dict.fromkeys((self.dir, default_log_dir())):
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for n in names:
                if not (n.startswith("output_log_") and n.endswith(".txt")):
                    continue
                p = os.path.join(folder, n)
                try:
                    mt = os.path.getmtime(p)
                except OSError:
                    continue
                if mt > best_t:
                    best, best_t = p, mt
        return best

    def log_state(self) -> str:
        """"none": лог не найден; "other": читается не из выбранной папки; "ok"."""
        if self.path is None:
            return "none"
        same = os.path.normcase(os.path.abspath(os.path.dirname(self.path))) == os.path.normcase(os.path.abspath(self.dir))
        return "ok" if same else "other"

    def poll(self) -> None:
        """Дочитывает новые строки лога. Новый файл (перезапуск VRChat) начинает всё заново."""
        path = self.newest_log()
        if path is None:
            return
        if path != self.path:
            self.path, self.offset, self.buf = path, 0, b""
            self._reset_world()
        try:
            size = os.path.getsize(path)
            if size < self.offset:                  # файл перезаписали
                self.offset, self.buf = 0, b""
                self._reset_world()
            with open(path, "rb") as f:
                f.seek(self.offset)
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    self.offset += len(chunk)
                    self.buf += chunk
                    *lines, self.buf = self.buf.split(b"\n")
                    for raw in lines:
                        self.feed(raw.decode("utf-8", "replace").rstrip("\r"))
        except OSError:
            return

    def feed(self, line: str) -> None:
        # лог бывает в сотни тысяч строк: всё дорогое (регулярки, разбор даты) только для нужных строк
        if not ("[Behaviour]" in line or "[Video Playback]" in line or "[RoomManager]" in line
                or "[NetworkManager]" in line):
            return
        m = _JOINING.search(line)
        if m:
            ts = _timestamp(line)
            name = self.world_name if (ts is not None and ts == self._name_ts) else ""
            self._reset_world()
            self.world_name = name
            self.world_id, self.instance_id = m.group(1), m.group(2)
            self.in_world = True
            self.since = ts or int(time.time())
            return
        m = _ROOM_NAME.search(line)
        if m:
            self.world_name = m.group(1)
            self._name_ts = _timestamp(line)
            self.in_world = True
            return
        if "[Video Playback]" in line:
            m = _VIDEO.search(line)
            if m and self.in_world and usable_url(m.group(1)):
                self.media_url, self.media_ts = m.group(1), _timestamp(line) or int(time.time())
            elif not m and self.media_url and _VIDEO_ERROR.search(line):
                self.media_url, self.media_ts = "", None            # ролик не загрузился: показывать нечего
            return
        if _LEFT_ROOM.search(line):
            self._reset_world()
            return
        m = _PLAYER.search(line)
        if m:
            who = m.group(3) or m.group(2)
            if m.group(1) == "Joined":
                self.players.add(who)
            else:
                self.players.discard(who)

    def snapshot(self):
        """Где игрок сейчас или None (в меню / между мирами / лога нет)."""
        if not self.in_world or not self.world_id:
            return None
        inst = parse_instance(self.instance_id)
        return {"world_id": self.world_id, "instance_id": self.instance_id, "world_name": self.world_name,
                "type": inst["type"], "number": inst["number"], "region": inst["region"],
                "public": inst["public"], "players": max(len(self.players), 1), "since": self.since,
                "media_url": self.media_url, "media_ts": self.media_ts}


def find_vrchat():
    for proc in psutil.process_iter(["name"]):
        name = proc.info.get("name")
        if name and name.lower() == PROCESS_NAME:
            return proc
    return None


def detect_platform(proc=None) -> str:
    """«VR» или «Desktop». По параметру запуска --no-vr и по запущенному SteamVR (это оценка, не точное знание)."""
    try:
        if proc is not None and "--no-vr" in [a.lower() for a in proc.cmdline()]:
            return "Desktop"
    except (psutil.Error, OSError):
        pass
    try:
        for p in psutil.process_iter(["name"]):
            if (p.info.get("name") or "").lower() in STEAMVR_PROCESSES:
                return "VR"
    except psutil.Error:
        pass
    return "Desktop"


def join_url(snap: dict) -> str:
    return "https://vrchat.com/home/launch?worldId=%s&instanceId=%s" % (snap["world_id"], snap["instance_id"])


def is_hidden(cfg: dict, snap) -> bool:
    """Скрывать ли название мира (приватный инстанс и не включено «показывать детали»)."""
    return bool(snap and snap["type"] in HIDDEN_TYPES and not cfg.get("vrc_private_details"))


def vrchat_args(cfg: dict, snap, start: int, cover: str = "", platform: str = "") -> dict:
    """Поля статуса для Discord по настройкам vrc_* и текущему миру.
    snap может содержать capacity (максимум игроков), если он известен из аккаунта VRChat."""
    name = "VRChat"
    hide = is_hidden(cfg, snap)
    world = ""
    if snap and snap["world_name"] and not hide:
        world = snap["world_name"]
    args = {}
    if snap is None:
        args["details"] = T("VRChat: между мирами")
    elif hide:
        args["details"] = T("Приватный мир")
    else:
        args["details"] = world or T("Мир загружается")
    if cfg.get("vrc_name_status") and world:
        name = world[:128]
    args["name"] = name
    if snap and cfg.get("vrc_instance"):
        parts = [snap["type"] if hide else "%s #%s (%s)" % (snap["type"], snap["number"], snap["region"]),
                 (T("игроков: %d из %d") % (snap["players"], snap["capacity"]) if snap.get("capacity")
                  else T("игроков: %d") % snap["players"])]
        if cfg.get("vrc_platform") and platform:
            parts.append(platform)
        args["state"] = " · ".join(parts)
    elif cfg.get("vrc_platform") and platform:
        args["state"] = platform
    img = (cfg.get("vrc_large_image") or "").strip() or cover
    if img:
        args["large_image"] = img
        args["large_text"] = world or "VRChat"
    media = (snap or {}).get("media")
    if media and cfg.get("vrc_media") and not hide:
        # плеер в мире что-то играет: «Смотрит» / «Слушает», название ролика, обложка ролика (если есть)
        args["activity_type"] = "listening" if media.get("kind") == "listen" else "watching"
        args["details"] = media.get("title") or media.get("host") or args["details"]
        args["state"] = " · ".join(x for x in (world, args.get("state")) if x)
        if media.get("thumb") and not (cfg.get("vrc_large_image") or "").strip():
            if img:
                args["small_image"], args["small_text"] = img, world or "VRChat"
            args["large_image"] = media["thumb"]
            args["large_text"] = " — ".join(x for x in (media.get("title"), media.get("author")) if x)[:128]
        if not args["state"]:
            args.pop("state")
    if cfg.get("vrc_timer"):
        args["start"] = int((snap or {}).get("since") or start)
    if media and cfg.get("vrc_media") and not hide and cfg.get("vrc_media_progress", True) \
            and media.get("duration") and media.get("started"):
        # полоса прогресса ролика вместо времени в мире (длительность известна, начало взято из лога)
        args["start"] = int(media["started"])
        args["end"] = int(media["started"]) + int(media["duration"])
    if snap and cfg.get("vrc_join_button") and snap["public"]:
        args["buttons"] = [{"label": T("Присоединиться")[:32], "url": join_url(snap)}]
    for k in ("details", "state"):
        if k in args:
            args[k] = args[k][:128]
    return args
