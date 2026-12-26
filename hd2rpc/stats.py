"""Сколько времени проведено в играх и мирах VRChat. Всё лежит только на этом компьютере (stats.json).

Других игроков, номера инстансов и тексты статуса сюда не записывают: только названия игр и миров и секунды."""
import json
import os
import threading
import time

from .config import config_path

KEEP_DAYS = 90
KEEP_WORLDS = 100
MAX_STEP = 30           # если между замерами прошло больше (сон компьютера, зависание), лишнее не считаем
SAVE_EVERY = 60


def stats_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "stats.json")


def day_key(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def _number(x) -> float:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x < 1e12 else 0.0


def _clean(data) -> dict:
    """Только то, что имеет ожидаемый вид: испорченные или чужие значения отбрасываются."""
    out = {"days": {}, "worlds": []}
    if not isinstance(data, dict):
        return out
    if isinstance(data.get("days"), dict):
        for day, items in data["days"].items():
            if isinstance(items, dict):
                out["days"][str(day)] = {str(k): _number(v) for k, v in items.items() if _number(v)}
    if isinstance(data.get("worlds"), list):
        for w in data["worlds"]:
            if isinstance(w, dict) and isinstance(w.get("id"), str) and w["id"].startswith("wrld_"):
                out["worlds"].append({"id": w["id"], "name": str(w.get("name") or ""), "last": _number(w.get("last")),
                                      "seconds": _number(w.get("seconds")), "visits": int(_number(w.get("visits")))})
    return out


class Stats:
    """Пишет фоновый поток, читает окно статистики: всё под замком."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.data = None
        self.dirty = False
        self._activity = None           # что шло на прошлом замере
        self._world = ""
        self._ts = 0.0
        self._saved_at = 0.0

    def _load(self) -> dict:
        if self.data is None:
            path = stats_path()
            raw = None
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    raw = json.load(f)
            except OSError:
                pass
            except Exception:               # повреждён: откладываем, чтобы не затереть безвозвратно
                try:
                    os.replace(path, path + ".bad")
                except OSError:
                    pass
            self.data = _clean(raw)
        return self.data

    def tick(self, activity, world=None, now=None) -> None:
        """Очередной замер. activity: название игры или None; world: снимок VRChat (vrchat.snapshot) или None.
        Время между двумя замерами засчитывается тому, что шло на обоих."""
        now = time.time() if now is None else now
        world_id = (world or {}).get("world_id", "")
        with self.lock:
            step = now - self._ts
            step = step if 0 < step <= MAX_STEP else 0.0
            if activity or world_id:
                data = self._load()
                if activity and activity == self._activity and step:
                    day = data["days"].setdefault(day_key(now), {})
                    day[activity] = day.get(activity, 0.0) + step
                    self.dirty = True
                if world_id:
                    self._tick_world(data, world, step if world_id == self._world else 0.0, now)
            self._activity, self._world, self._ts = activity, world_id, now
            if self.dirty and (now - self._saved_at >= SAVE_EVERY or not activity):
                self.flush(now)

    def _tick_world(self, data, world, step, now) -> None:
        worlds = data["worlds"]                 # самый недавний мир всегда первый
        entry = next((w for w in worlds if w["id"] == world["world_id"]), None)
        if entry is None:
            entry = {"id": world["world_id"], "name": "", "last": 0.0, "seconds": 0.0, "visits": 0}
        else:
            worlds.remove(entry)
        if self._world != world["world_id"]:
            entry["visits"] += 1
        entry["name"] = world.get("world_name") or entry["name"]
        entry["last"] = now
        entry["seconds"] += step
        worlds.insert(0, entry)
        del worlds[KEEP_WORLDS:]
        self.dirty = True

    def flush(self, now=None) -> None:
        now = time.time() if now is None else now
        with self.lock:
            if not self.dirty or self.data is None:
                return
            for day in sorted(self.data["days"])[:-KEEP_DAYS]:
                del self.data["days"][day]
            path = stats_path()
            try:
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False)
                os.replace(path + ".tmp", path)
            except OSError:
                return
            self.dirty = False
            self._saved_at = now

    def clear(self) -> None:
        with self.lock:
            self.data = {"days": {}, "worlds": []}
            self.dirty = True
            self.flush()

    def totals(self, now=None) -> list:
        """[(название, сегодня, за 7 дней, за 90 дней)] в секундах, самые долгие за неделю первыми."""
        now = time.time() if now is None else now
        today = day_key(now)
        noon = time.mktime(time.strptime(today + " 12", "%Y-%m-%d %H"))       # полдень: перевод часов не сдвинет дату
        week = {day_key(noon - i * 86400) for i in range(7)}
        rows = {}
        with self.lock:
            for day, items in self._load()["days"].items():
                for name, sec in items.items():
                    row = rows.setdefault(name, [0.0, 0.0, 0.0])
                    if day == today:
                        row[0] += sec
                    if day in week:
                        row[1] += sec
                    row[2] += sec
        return sorted(((n,) + tuple(r) for n, r in rows.items()), key=lambda x: (-x[2], -x[3], x[0]))

    def worlds(self) -> list:
        with self.lock:
            return [dict(w) for w in self._load()["worlds"]]
