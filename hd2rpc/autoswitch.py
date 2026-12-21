"""Автопереключение профиля: по времени суток или по запущенной программе. Только логика, без окон."""
import os
import re
from datetime import datetime

import psutil

_RANGE = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*[-–—]\s*(\d{1,2}):(\d{2})\s*$")

KIND_TIME = "time"
KIND_EXE = "exe"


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
        if not profile:
            continue
        if kind == KIND_TIME and parse_range(value):
            out.append({"kind": kind, "value": value, "profile": profile})
        elif kind == KIND_EXE and normalize_exe(value):
            out.append({"kind": kind, "value": normalize_exe(value), "profile": profile})
    return out


def match_rule(rules, now: datetime, running, profiles):
    """Имя профиля по первому подходящему правилу или None. Правила на несуществующие профили пропускаются."""
    minute = now.hour * 60 + now.minute
    for r in clean_rules(rules):
        if r["profile"] not in profiles:
            continue
        if r["kind"] == KIND_TIME and in_range(minute, parse_range(r["value"])):
            return r["profile"]
        if r["kind"] == KIND_EXE and r["value"] in running:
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
