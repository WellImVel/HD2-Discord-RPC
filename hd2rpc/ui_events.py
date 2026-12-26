"""Статус в шапке, журнал, события от фоновых потоков, проверка распознавания отряда."""
import sys

from .uicommon import *  # noqa: F401,F403
from . import crash


class EventsMixin:
    """Подмешивается в App (gui.py)."""

    PLACE_NAMES = {"ship": "Корабль", "mission": "Миссия"}

    def refresh_status(self) -> None:
        game, discord = self.status_state
        t = self.t
        parts = []
        if game and self.bools.get("party_auto") is not None and self.bools["party_auto"].get():
            parts.append(T("отряд: %s") % (self.detected_party if self.detected_party else "?"))
        if game and self.detected_ctx:
            place, missions = self.detected_ctx
            if place:
                parts.append(T(self.PLACE_NAMES.get(place, place)))
            if missions:
                parts.append(T("миссий: %d") % missions)
        self.party_lbl.configure(text=("● " + " · ".join(parts)) if parts else "",
                                 fg=t["ok"] if parts else t["muted"])
        self.game_lbl.configure(text=T("● Игра запущена") if game else T("● Игра не запущена"),
                                fg=t["ok"] if game else t["muted"])
        if self.cfg.get("status_hidden") or self.cfg.get("auto_hide"):
            self.discord_lbl.configure(text=T("● Статус скрыт"), fg=t["accent2"])
        else:
            self.discord_lbl.configure(text=T("● Discord подключён") if discord else T("● Discord не подключён"),
                                       fg=t["ok"] if discord else t["muted"])

    # ----- журнал и события -----
    def _log_to_file(self, line: str) -> None:
        """Дублирует журнал в файл (рядом с настройками), чтобы после вылета было что присылать."""
        try:
            path = os.path.join(os.path.dirname(config_path()), "log.txt")
            if os.path.exists(path) and os.path.getsize(path) > 300_000:
                os.replace(path, path + ".old")
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def log(self, text: str) -> None:
        self._log_to_file(time.strftime("%Y-%m-%d %H:%M:%S  ") + text)
        self.log_box.configure(state="normal")
        self.log_box.insert("end", time.strftime("%H:%M:%S  ") + text + "\n")
        lines = int(self.log_box.index("end-1c").split(".")[0])
        if lines > 200:
            self.log_box.delete("1.0", "%d.0" % (lines - 200))
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _poll(self) -> None:
        """Раз в 300 мс разбирает события от фоновых потоков. Ошибка в одном обработчике пишется в crash.log,
        но цикл продолжает работать (иначе окно «замерзало» бы, а ошибка пряталась)."""
        stop = False
        try:
            while not stop:
                try:
                    ev = self.events.get_nowait()
                except queue.Empty:
                    break
                try:
                    stop = bool(self._handle_event(ev))
                except Exception:
                    crash.handle(*sys.exc_info(), where="event " + str(ev[0]))
        finally:
            if not stop:
                self.root.after(300, self._poll)

    def _handle_event(self, ev) -> bool:
        """Один пункт очереди. True: больше не опрашивать (программа закрывается или обновляется)."""
        if ev[0] == "hotkey":
            self.toggle_hidden()
        elif ev[0] == "exit":
            self.quit()
            return True
        if ev[0] == "log":
            self.log(ev[1])
        elif ev[0] == "status":
            self.status_state = (ev[1], ev[2])
            self.refresh_status()
        elif ev[0] == "party":
            self.detected_party = ev[1]
            self.refresh_status()
            self.refresh_preview()
        elif ev[0] == "other":
            if ev[1] != self.detected_other:
                self.detected_cover, self.cover_photo = "", None
            self.detected_other = ev[1]
            self.refresh_preview()
        elif ev[0] == "sent":
            self.sent_start[{"game": "", "idle": "idle_", "other": "other_", "vrchat": "vrc_"}[ev[1]]] = ev[2]
            self.refresh_preview()
        elif ev[0] == "autoscan":
            self._auto_scanning = False
            self.autoswitch_apply(ev[1])
        elif ev[0] == "releases":
            self._on_releases(*ev[1:])
        elif ev[0] == "vrcauth":
            self._on_vrc_auth(ev[1])
        elif ev[0] == "vrchat":
            self.detected_vrc, self.detected_platform = ev[1], ev[2]
            self.vrc_log_state = ev[3] if len(ev) > 3 else ""
            self._refresh_vrc_status()
            self.refresh_preview()
        elif ev[0] == "assetimg":
            self.asset_pending.discard((ev[1], ev[2]))
            self.asset_bytes[(ev[1], ev[2])] = ev[3] or b""
            self.refresh_preview()
        elif ev[0] == "cover":
            if ev[1] == self.detected_other:
                self.detected_cover = ev[2]
                self._load_cover(ev[2])
        elif ev[0] == "coverimg":
            self._set_cover_image(ev[1])
        elif ev[0] == "games":
            self._refresh_games_info()
            self.log(T("Каталог игр: ошибка: %s") % ev[2] if ev[2]
                     else T("Каталог игр загружен: %d программ") % ev[1])
        elif ev[0] == "update_ready":
            self._on_update_ready(*ev[1:])
            return True
        elif ev[0] == "update":
            self._on_update_result(*ev[1:])
        elif ev[0] == "crash":
            self.show_crash_dialog(ev[1])
        elif ev[0] == "screen":
            self.detected_ctx = ev[1]           # (место, миссий) или None
            self.refresh_status()
            self.refresh_preview()
        return False

    # ----- проверка распознавания -----
    def _check_screen(self, game, only_window=False):
        """Один замер: отряд и место. Снимок для проверки лежит рядом с настройками (debug_squad.png).
        only_window: ничего не писать, если игру не удалось снять напрямую (дальше сработает запасной путь).
        Возвращает способ снимка или None."""
        folder = os.path.dirname(config_path())
        det = PartyDetector()
        n = det.read(game.pid, self.log if not only_window else (lambda _t: None),
                     debug_path=os.path.join(folder, "debug_squad.png"))
        method, place = det.method, det.place_raw
        det.close()
        if n is None or (only_window and method != "window"):
            return None
        self.log(T("Проверка (%s): отряд %d, место: %s. Снимок: %s") % (
            {"window": T("окно игры"), "screen": T("снимок экрана")}.get(method, "?"), n,
            {"ship": T("корабль"), "mission": T("миссия")}.get(place, T("не определено")), folder))
        return method

    def check_party(self) -> None:
        """Пробный замер для настройки. Если окно игры снимается напрямую, ничего прятать не нужно;
        иначе окно программы скрывается на пару секунд, а игра выходит вперёд."""
        game = find_game()
        if game is None:
            self.log(T("Проверка: игра не запущена"))
            return
        if HAVE_WGC and self._check_screen(game, only_window=True) == "window":
            return
        self.log(T("Проверка: окно программы скроется на пару секунд, игра выйдет вперёд"))
        self.root.update_idletasks()
        self.root.withdraw()
        if not bring_game_to_front(game.pid):
            self.root.deiconify()
            self.log(T("Проверка: окно игры не найдено"))
            return

        def finish() -> None:
            try:
                self._check_screen(game)
            finally:
                self.root.deiconify()

        self.root.after(2000, finish)
