"""Автопереключение профиля: по времени суток или по запущенной программе. Только логика, без окон."""
import os
import re
from datetime import datetime

import psutil

_RANGE = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*[-–—]\s*(\d{1,2}):(\d{2})\s*$")

KIND_TIME = "time"
KIND_EXE = "exe"
HIDE = "__hide__"           # вместо имени профиля: пока правило подходит, статус скрыт

# названия дней недели для записи правил (понедельник = 1); принимаются русские, украинские и английские
_DAY_WORDS = {}
for _n, _words in enumerate((("пн", "пон", "mon", "monday"), ("вт", "вів", "tue", "tuesday"),
                             ("ср", "сер", "wed", "wednesday"), ("чт", "чет", "thu", "thursday"),
                             ("пт", "пят", "fri", "friday"), ("сб", "суб", "sat", "saturday"),
                             ("вс", "нд", "нед", "sun", "sunday")), start=1):
    for _w in _words:
        _DAY_WORDS[_w] = _n


def parse_range(text):
    """«22:00-06:00» -> (минута начала, минута конца) от полуночи, либо None, если запись неверна."""
    m = _RANGE.match(text or "")
    if not m:
        return None
    h1, m1, h2, m2 = (int(x) for x in m.groups())
    if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
        return None
    return h1 * 60 + m1, h2 * 60 + m2


def in_range(minute: int, rng) -> bool:
    """Попадает ли минута суток в промежуток; промежуток может переходить через полночь (22:00-06:00)."""
    a, b = rng
    if a == b:
        return False
    return a <= minute < b if a < b else (minute >= a or minute < b)


def parse_days(text):
    """«пн-пт», «сб,вс», «1-5», «mon-fri» -> множество дней 0..6 (понедельник = 0). Пустая запись = все дни.
    Неверная запись даёт None. Диапазон может переходить через воскресенье (сб-пн)."""
    raw = (text or "").strip().lower()
    if not raw:
        return set(range(7))
    days = set()
    for part in re.split(r"[,;\s]+", raw):
        if not part:
            continue
        ends = re.split(r"\s*[-–—]\s*", part)
        if len(ends) > 2:
            return None
        nums = []
        for e in ends:
            n = int(e) if e.isdigit() else _DAY_WORDS.get(e)
            if n is None or not 1 <= n <= 7:
                return None
            nums.append(n)
        a, b = nums[0], nums[-1]
        span = [a] if len(nums) == 1 else [((a - 1 + i) % 7) + 1 for i in range(((b - a) % 7) + 1)]
        days.update(n - 1 for n in span)
    return days or None


def canonical_days(text) -> str:
    """Запись дней в одном виде: «1-5», «6-7», «1,3,5»; пусто, если подходят все дни; None, если запись неверна."""
    days = parse_days(text)
    if days is None:
        return None
    if len(days) == 7:
        return ""
    nums = sorted(d + 1 for d in days)
    parts, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append("%d-%d" % (nums[i], nums[j]) if j - i >= 2 else ",".join(str(n) for n in nums[i:j + 1]))
        i = j + 1
    return ",".join(parts)


def days_label(canon: str, names, every_day: str) -> str:
    """Дни для показа в таблице: «Пн–Пт», «Сб, Вс». names - семь коротких названий, начиная с понедельника."""
    days = parse_days(canon)
    if not days or len(days) == 7:
        return every_day
    nums, parts, i = sorted(days), [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append("%s–%s" % (names[nums[i]], names[nums[j]]) if j - i >= 2
                     else ", ".join(names[n] for n in nums[i:j + 1]))
        i = j + 1
    return ", ".join(parts)


def day_allowed(days, weekday: int, minute: int, rng=None) -> bool:
    """Подходит ли этот момент по дням. Для промежутка через полночь («22:00-06:00») часть после полуночи
    считается продолжением предыдущего дня: «пт 22:00-06:00» работает и в субботу до шести утра."""
    if rng is not None and rng[0] > rng[1] and minute < rng[1]:
        weekday = (weekday - 1) % 7
    return weekday in days


def normalize_exe(text: str) -> str:
    name = os.path.basename((text or "").strip().replace("\\", "/")).lower()
    if name and not name.endswith(".exe"):
        name += ".exe"
    return name


def clean_rules(rules) -> list:
    """Оставляет только правильные правила; всё лишнее из файла настроек отбрасывается."""
    out = []
    for r in rules if isinstance(rules, list) else []:
        if not isinstance(r, dict):
            continue
        kind, value, profile = r.get("kind"), str(r.get("value") or "").strip(), str(r.get("profile") or "")
        days = canonical_days(r.get("days"))
        if not profile or days is None:
            continue
        if kind == KIND_TIME and parse_range(value):
            out.append({"kind": kind, "value": value, "profile": profile, "days": days})
        elif kind == KIND_EXE and normalize_exe(value):
            out.append({"kind": kind, "value": normalize_exe(value), "profile": profile, "days": days})
    return out


def match_rule(rules, now: datetime, running, profiles):
    """Имя профиля (или HIDE) по первому подходящему правилу, либо None. Правила на несуществующие профили
    пропускаются."""
    minute = now.hour * 60 + now.minute
    for r in clean_rules(rules):
        if r["profile"] != HIDE and r["profile"] not in profiles:
            continue
        days = parse_days(r["days"])
        if r["kind"] == KIND_TIME:
            rng = parse_range(r["value"])
            if in_range(minute, rng) and day_allowed(days, now.weekday(), minute, rng):
                return r["profile"]
        elif r["value"] in running and day_allowed(days, now.weekday(), minute):
            return r["profile"]
    return None


def needs_processes(rules) -> bool:
    return any(r["kind"] == KIND_EXE for r in clean_rules(rules))


def running_names() -> set:
    """Имена запущенных процессов в нижнем регистре."""
    names = set()
    for proc in psutil.process_iter(["name"]):
        try:
            name = proc.info.get("name")
        except psutil.Error:
            continue
        if name:
            names.add(name.lower())
    return names
