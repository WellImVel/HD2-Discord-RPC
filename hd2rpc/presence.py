"""Сборка полей Rich Presence из настроек (шаблоны, кнопки, место)."""
import re

# Подстановок больше нет, но старые настройки могут содержать {planet}: такие куски просто пропадают.
TEMPLATE_NAMES = ("planet", "faction")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def render_template(text, ctx):
    """Подставляет {planet} и {faction}. Кусок в [квадратных скобках] показывается, только если все
    подстановки внутри него найдены: «On a mission[ · {planet}]» без планеты даёт «On a mission»."""
    if not text or ("{" not in text and "[" not in text):
        return text
    ctx = ctx or {}

    def fill(m):
        name = m.group(1)
        return str(ctx.get(name) or "") if name in TEMPLATE_NAMES else m.group(0)

    def block(m):
        names = [n for n in _PLACEHOLDER.findall(m.group(1)) if n in TEMPLATE_NAMES]
        if not names:
            return m.group(0)                   # обычные скобки в тексте не трогаем
        return _PLACEHOLDER.sub(fill, m.group(1)) if all(ctx.get(n) for n in names) else ""

    out = re.sub(r"\[([^\[\]]*)\]", block, text)
    out = _PLACEHOLDER.sub(fill, out)
    return re.sub(r"\s{2,}", " ", out).strip(" \t-\u2013\u2014\u00b7|:,")


def presence_args(cfg: dict, prefix: str, start: int, ctx=None) -> dict:
    """Собирает поля статуса из настроек.
    prefix "" - профиль «в игре», "idle_" - профиль «без игры».
    ctx - что известно с экрана: {"place": "ship"/"mission"}."""
    def val(key):
        return (cfg.get(prefix + key) or "").strip() or None

    args = {k: val(k) for k in ("name", "details", "state", "large_image", "large_text",
                                "small_image", "small_text")}
    if args.get("name") is None:
        args.pop("name", None)              # пусто: Discord сам подставит имя приложения
    place = None
    if prefix == "":
        place = (ctx or {}).get("place") if cfg.get("place_auto") else None
        if place not in ("ship", "mission"):
            place = None
        if place:
            override = (cfg.get("state_" + place) or "").strip()
            if override:
                args["state"] = override    # «на корабле» / «в миссии»
            icon = (cfg.get("small_image_" + place) or "").strip()
            if icon:
                args["small_image"] = icon  # своя малая иконка для этого места
        for k in ("details", "state"):
            if args.get(k):
                args[k] = render_template(args[k], ctx) or None
        missions = (ctx or {}).get("missions") or 0
        if cfg.get("mission_counter") and missions > 0:
            text = (cfg.get("mission_counter_text") or "").replace("{n}", str(missions)).strip()
            if text:
                args["state"] = (args["state"] + " · " if args.get("state") else "") + text
    if prefix == "other_":
        game = (ctx or {}).get("game") or ""
        if game:
            args["name"] = game             # Discord покажет «Играет в <игра>»
            cover = (ctx or {}).get("cover")
            if cover and not args.get("large_image"):
                args["large_image"] = cover     # ссылка на обложку; свой ключ картинки главнее
                args["large_text"] = args.get("large_text") or game
        for k in ("details", "state"):
            if args.get(k):
                args[k] = args[k].replace("{game}", game).strip() or None
    if cfg.get(prefix + "show_timer"):
        args["start"] = start               # без этого поля Discord не показывает время
    if cfg.get(prefix + "show_buttons"):
        buttons = []
        for i in (1, 2):                    # Discord разрешает максимум две кнопки
            if place and not cfg.get("b%d_on_%s" % (i, place), True):
                continue                    # эта кнопка скрыта для корабля / миссии
            label, url = val("b%d_label" % i), val("b%d_url" % i)
            if label and url:
                buttons.append({"label": label[:32], "url": url})
        if buttons:
            args["buttons"] = buttons
    if prefix == "" and cfg.get("party_enabled"):
        cur = max(1, int(cfg.get("party_current", 1)))
        mx = max(cur, int(cfg.get("party_max", 4)))
        args["party_id"] = "hd2-party"
        args["party_size"] = [cur, mx]
    return args


