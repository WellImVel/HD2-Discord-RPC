"""Фоновый поток: следит за игрой и обновляет Discord."""
import asyncio
import json
import sys
import threading
import time
import psutil
from pypresence import Presence
from .config import CHECK_INTERVAL, EXIT_AFTER_CHECKS, LAUNCH_DELAY, MEMORY_LOG_EVERY, MIN_UPDATE_GAP, OTHER_SCAN_EVERY, PARTY_MIN_INTERVAL, PARTY_RECHECK, PRESENCE_REFRESH, PROCESS_NAME, RPC_BACKOFF_BASE, RPC_BACKOFF_MAX, describe_error
from .covers import find_cover
from .detect import PartyDetector, foreground_pid
from .games import AUTO_NAME, find_other_game, load_known, parse_ignore, parse_manual
from .i18n import T
from .ipc import install_pipe_fallback, pipe_numbers
from .presence import presence_args, rpc_kwargs
from .stats import Stats
from . import crash, vrcapi
from .library import auto_name, pretty_name, refine_name
from .media import media_for
from .vrchat import VRChatTracker, detect_platform, find_vrchat, is_hidden, vrchat_args

def connect_discord(cid):
    """Подключается к Discord: сначала обычным способом, потом перебором найденных каналов discord-ipc-N
    (нужно для Discord Phoenix и случаев, когда занят канал номер 0)."""
    install_pipe_fallback()
    last = None
    for pipe in [None] + pipe_numbers():
        client = Presence(cid) if pipe is None else Presence(cid, pipe=pipe)
        try:
            client.connect()
            return client
        except Exception as e:
            last = e
            try:
                client.close()
            except Exception:
                pass
    raise last


def find_game():
    for proc in psutil.process_iter(["name"]):
        name = proc.info.get("name")
        if name and name.lower() == PROCESS_NAME:
            return proc
    return None



MAX_RESTARTS = 5              # сколько раз за RESTART_WINDOW фоновый поток перезапускается после ошибки
RESTART_WINDOW = 600


class Worker(threading.Thread):
    """Следит за игрой и обновляет статус. Сообщения для окна кладёт в emit()."""

    def __init__(self, get_cfg, emit):
        super().__init__(daemon=True)
        self.get_cfg = get_cfg
        self.emit = emit
        self.stop_event = threading.Event()
        self._last_log = None
        self.stats = Stats()

    def log(self, text: str) -> None:
        if text != self._last_log:          # не спамим одинаковыми строками
            self._last_log = text
            self.emit(("log", text))

    def status(self, game: bool, discord: bool) -> None:
        self.emit(("status", game, discord))

    def _start_cover(self, name, exe_path, cover) -> None:
        """Ищет обложку в фоне, чтобы не тормозить основной цикл; готовую кладёт в cover."""
        def work() -> None:
            url = ""
            try:
                url = find_cover(name, exe_path)
            except Exception:
                pass
            cover["url"], cover["name"] = url, name         # сначала ссылка, потом имя
            self.emit(("cover", name, url))
            if url:
                self.emit(("log", T("Обложка найдена: %s") % name))
            else:
                self.emit(("log", T("Обложка не найдена: %s") % name))

        threading.Thread(target=work, daemon=True).start()

    def run(self) -> None:
        """Присматривает за основным циклом: если в нём случилась ошибка, пишет её в crash.log и запускает цикл заново.
        Без этого одна неожиданная ошибка навсегда останавливала бы обновление статуса, пока окно выглядело живым."""
        crashes = []
        while not self.stop_event.is_set():
            try:
                self._run_once()
                return
            except Exception:
                crash.handle(*sys.exc_info(), where="worker")
                now = time.time()
                crashes = [t for t in crashes if now - t < RESTART_WINDOW] + [now]
                if len(crashes) > MAX_RESTARTS:
                    self.log(T("Фоновый поток остановлен после повторных ошибок. Перезапустите программу."))
                    self.status(False, False)
                    return
                self.log(T("Фоновый поток упал и запущен заново: см. crash.log"))
                self.stop_event.wait(5)

    def _run_once(self) -> None:
        asyncio.set_event_loop(asyncio.new_event_loop())   # pypresence живёт в этом потоке
        rpc = None
        rpc_cid = None
        failures = 0
        next_attempt = 0.0
        game_pid = None
        detected_at = 0.0
        last_update = 0.0
        last_sig = None
        seen_game = False
        absent = 0
        idle_since = time.time()
        detector = PartyDetector()
        self.detector = detector
        last_party_emit = object()
        last_screen_emit = object()
        last_place = None
        place_since = None
        missions = 0
        last_mem = time.time()
        party_next = 0.0
        known = None
        other_next = 0.0
        other_hit = None
        other_name = None
        last_other = None
        last_other_emit = object()
        cover = {"name": None, "url": ""}
        tracker = None
        tracker_dir = None
        vrc_proc = None
        vrc_next = 0.0
        vrc_platform = ""
        vrc_snap = None
        last_vrc_emit = object()
        last_cover_key = None
        vrc_view = None

        def disconnect():
            nonlocal rpc, rpc_cid, last_sig
            if rpc is not None:
                try:
                    rpc.clear()
                    rpc.close()
                except Exception:
                    pass
            rpc = None
            rpc_cid = None
            last_sig = None

        try:
            while not self.stop_event.is_set():
                cfg = self.get_cfg()
                cid = (cfg.get("client_id") or "").strip()
                proc = find_game() if cfg.get("hd2_enabled", True) else None
                now = time.time()
                idle_ok = bool(cfg.get("idle_enabled"))

                # --- какой профиль показывать ---
                if proc is None:
                    absent += 1
                    if game_pid is not None:        # игра только что закрылась
                        game_pid = None
                        idle_since = now
                    if not cfg.get("exit_with_game"):
                        seen_game = False           # включили галочку уже после закрытия игры: не выходим
                    if seen_game and absent >= EXIT_AFTER_CHECKS:
                        self.log(T("Игра закрыта, программа завершает работу"))
                        self.emit(("exit",))
                        return
                    mode = "idle" if idle_ok else None
                    start = int(idle_since)
                    other_name = None
                    if cfg.get("other_enabled"):
                        if cfg.get("other_known") and known is None:
                            known = load_known()
                        if now >= other_next:
                            other_next = now + OTHER_SCAN_EVERY
                            other_hit = find_other_game(parse_manual(cfg.get("other_games", "")),
                                                        known or {}, bool(cfg.get("other_known")),
                                                        bool(cfg.get("other_auto")),
                                                        parse_ignore(cfg.get("other_ignore", "")),
                                                        front_pid=foreground_pid(),
                                                        prefer_pid=other_hit[0].pid if other_hit else None)
                        if other_hit is not None:
                            oproc, other_name = other_hit
                            try:
                                exe_name = ""
                                try:
                                    exe_name = oproc.name()
                                    if other_name == AUTO_NAME:      # «unity.exe = *»: название определяется само
                                        other_name = auto_name(exe_name, oproc.exe(), oproc.pid)
                                    else:
                                        other_name = refine_name(exe_name, other_name, oproc.pid)
                                except Exception:
                                    pass                # название по окну необязательно: остаётся прежнее
                                if other_name == AUTO_NAME:
                                    other_name = pretty_name(exe_name) if exe_name else "?"
                                if not oproc.is_running():
                                    raise psutil.Error
                                start = int(oproc.create_time())
                                mode = "other"
                            except psutil.Error:
                                other_hit = None
                                other_next = 0.0
                                other_name = None
                    else:
                        other_hit = None
                    # VRChat важнее общего режима «другая игра»: у него свой статус (мир, игроки)
                    if cfg.get("vrc_enabled"):
                        if now >= vrc_next:
                            vrc_next = now + OTHER_SCAN_EVERY
                            vrc_proc = find_vrchat()
                            vrc_platform = detect_platform(vrc_proc) if vrc_proc is not None else ""
                        try:
                            if vrc_proc is not None and not vrc_proc.is_running():
                                vrc_proc = None
                        except psutil.Error:
                            vrc_proc = None
                        if vrc_proc is not None:
                            try:
                                start = int(vrc_proc.create_time())
                                mode = "vrchat"
                                other_name = "VRChat"
                            except psutil.Error:
                                vrc_proc = None
                    else:
                        vrc_proc = None
                else:
                    absent = 0
                    seen_game = True
                    if proc.pid != game_pid:
                        game_pid = proc.pid
                        detected_at = now
                        last_update = 0.0
                        last_sig = None
                        detector.reset()
                        party_next = 0.0
                        missions = 0
                        last_place = None
                        self.log(T("Игра найдена"))
                    if now - detected_at < LAUNCH_DELAY:
                        mode = "idle" if idle_ok else None
                        start = int(idle_since)
                    else:
                        mode = "game"
                        try:
                            start = int(proc.create_time())
                        except psutil.Error:
                            start = int(detected_at)
                in_game = proc is not None

                if mode == "vrchat":        # лог читается и при скрытом статусе: он нужен для статистики
                    wanted = (cfg.get("vrc_log_dir") or "").strip() or None
                    if tracker is None or wanted != tracker_dir:
                        tracker, tracker_dir = VRChatTracker(wanted), wanted
                    tracker.poll()
                    vrc_snap = tracker.snapshot()
                else:
                    tracker, vrc_snap = None, None
                if cfg.get("stats_enabled", True):
                    activity = "Helldivers 2" if in_game else other_name if mode in ("other", "vrchat") else None
                    self.stats.tick(activity, vrc_snap, now)
                else:
                    self.stats.tick(None, None, now)

                if mode is not None and (cfg.get("status_hidden") or cfg.get("auto_hide")):
                    if rpc is not None:                       # пользователь скрыл статус: убираем и ждём
                        disconnect()
                        self.log(T("Статус скрыт"))
                    self.status(in_game, False)
                    self.stop_event.wait(CHECK_INTERVAL)
                    continue

                if mode is None:
                    disconnect()
                    self.status(in_game, False)
                    if not in_game:
                        self.log(T("Игра не запущена, жду..."))
                    self.stop_event.wait(CHECK_INTERVAL if not in_game else 1)
                    continue

                if not cid.isdigit():
                    self.status(in_game, False)
                    self.log(T("Введите Application ID (только цифры) и нажмите «Сохранить»"))
                    self.stop_event.wait(CHECK_INTERVAL)
                    continue

                if rpc is not None and rpc_cid != cid:      # ID сменили в окне
                    disconnect()

                if rpc is None and now >= next_attempt:
                    try:
                        client = connect_discord(cid)
                        rpc, rpc_cid, failures = client, cid, 0
                        self.log(T("Подключено к Discord"))
                    except Exception as e:
                        failures += 1
                        delay = min(RPC_BACKOFF_BASE * 2 ** (failures - 1), RPC_BACKOFF_MAX)
                        next_attempt = now + delay
                        self.log(T("Не удаётся подключиться к Discord: %s. Повтор через %d сек")
                                 % (describe_error(e), delay))

                cfg_eff = cfg
                want_party = bool(cfg.get("party_enabled") and cfg.get("party_auto"))
                want_place = bool(cfg.get("place_auto") or cfg.get("mission_counter"))
                if mode != "game" or not (want_party or want_place):
                    if detector.capture.active:
                        detector.close()            # распознавание не нужно: освобождаем захват
                    detector.clear_screen()
                else:
                    if now >= party_next:
                        detector.update(proc.pid, self.log)
                        try:
                            every = min(max(int(cfg.get("party_interval", 8)), PARTY_MIN_INTERVAL), 120)
                        except (TypeError, ValueError):
                            every = 8
                        party_next = now + (PARTY_RECHECK if detector.pending() else every)
                    n = detector.last if want_party else None
                    if want_party:
                        if n != last_party_emit:
                            last_party_emit = n
                            self.emit(("party", n))
                        if n:
                            cfg_eff = dict(cfg, party_current=n, party_max=max(int(cfg.get("party_max", 4)), n))
                ctx = None
                if mode == "vrchat":
                    if other_name != last_other:
                        self.log(T("VRChat найден"))
                        cover["name"], cover["url"] = None, ""
                        if cfg.get("vrc_cover") and not (cfg.get("vrc_large_image") or "").strip():
                            try:
                                exe_path = vrc_proc.exe()
                            except (psutil.Error, OSError):
                                exe_path = ""
                            self._start_cover("VRChat", exe_path, cover)
                    steam = cover["url"] if cover["name"] == "VRChat" else ""
                    info = None
                    api = vrcapi.client()
                    if vrc_snap and cfg.get("vrc_world_image") and api.logged_in and not is_hidden(cfg, vrc_snap):
                        info = api.cached(vrc_snap["world_id"])
                        if info is None:
                            api.fetch_world_async(vrc_snap["world_id"])      # один запрос на мир, дальше из памяти
                    vrc_view = vrc_snap
                    if info:
                        vrc_view = dict(vrc_snap, capacity=info["capacity"],
                                        world_name=vrc_snap["world_name"] or info["name"])
                    if vrc_view and cfg.get("vrc_media") and not is_hidden(cfg, vrc_view):
                        media = media_for(vrc_view)
                        if media:
                            vrc_view = dict(vrc_view, media=media)
                    img = (info or {}).get("thumb") or steam
                    ctx = {"cover": img}
                    if (img, steam) != last_cover_key:
                        last_cover_key = (img, steam)
                        self.emit(("cover", "VRChat", img))          # для предпросмотра
                else:
                    last_cover_key = None
                log_state = tracker.log_state() if tracker else ""
                if (vrc_snap, vrc_platform, log_state) != last_vrc_emit:
                    last_vrc_emit = (vrc_snap, vrc_platform, log_state)
                    if log_state == "none":
                        self.log(T("Логи VRChat не найдены: очистите поле «Папка логов VRChat»"))
                    self.emit(("vrchat", vrc_snap, vrc_platform, log_state))                 # для вкладки VRChat и предпросмотра
                if mode == "other":
                    if other_name != last_other:
                        self.log(T("Другая игра: %s") % other_name)
                        cover["name"], cover["url"] = None, ""
                        if cfg.get("other_cover") and not (cfg.get("other_large_image") or "").strip():
                            try:
                                exe_path = oproc.exe()
                            except (psutil.Error, OSError):
                                exe_path = ""
                            self._start_cover(other_name, exe_path, cover)
                    ctx = {"game": other_name,
                           "cover": cover["url"] if cover["name"] == other_name else ""}
                cur_other = other_name if mode in ("other", "vrchat") else None
                if cur_other != last_other_emit:
                    last_other_emit = cur_other
                    self.emit(("other", cur_other))             # для предпросмотра в окне
                last_other = cur_other
                if mode == "game":
                    ctx = {"place": detector.place if want_place else None, "missions": missions}
                    if ctx["place"] != last_place:              # корабль <-> миссия
                        if last_place == "mission" and ctx["place"] == "ship":
                            missions += 1                       # вернулись с миссии на корабль
                            ctx["missions"] = missions
                        last_place = ctx["place"]
                        place_since = int(now) if last_place else None
                    if cfg.get("timer_per_place") and place_since:
                        start = place_since
                shown = (ctx["place"], ctx["missions"]) if mode == "game" and ctx else None
                if shown != last_screen_emit:
                    last_screen_emit = shown
                    self.emit(("screen", shown))
                if now - last_mem >= MEMORY_LOG_EVERY:
                    last_mem = now
                    try:
                        self.emit(("log", T("Память программы: %d МБ") % (
                            psutil.Process().memory_info().rss // 1048576)))
                    except Exception:
                        pass

                if rpc is not None:
                    if mode == "vrchat":
                        args = vrchat_args(cfg, vrc_view, start, ctx["cover"], vrc_platform)
                    else:
                        args = presence_args(cfg_eff, {"game": "", "idle": "idle_", "other": "other_"}[mode], start, ctx)
                    sig = json.dumps([mode, {k: v for k, v in args.items() if k != "start"},
                                      "start" in args], sort_keys=True)
                    if (sig != last_sig and now - last_update >= MIN_UPDATE_GAP) \
                            or now - last_update >= PRESENCE_REFRESH:
                        try:
                            try:
                                rpc.update(**rpc_kwargs(args))
                            except TypeError:       # старая pypresence без параметра name
                                args.pop("name", None)
                                args.pop("activity_type", None)
                                rpc.update(**rpc_kwargs(args))
                                self.log(T("Старая версия pypresence: название игры не меняется. "
                                         "Обновите: pip install -U pypresence"))
                            last_sig, last_update = sig, now
                            self.emit(("sent", mode, args.get("start", start)))        # какое время реально ушло в Discord
                            self.log(T("Статус обновлён (%s)") % (T("в игре") if mode == "game" else T("другая игра") if mode == "other" else "VRChat" if mode == "vrchat" else T("ожидание")))
                        except Exception as e:
                            self.log(T("Ошибка обновления статуса: %s") % e)
                            disconnect()
                self.status(in_game, rpc is not None)
                self.stop_event.wait(CHECK_INTERVAL)
        finally:
            self.stats.flush()
            disconnect()

