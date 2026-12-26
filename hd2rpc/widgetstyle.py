"""Скруглённые кнопки и вкладки в цветах темы. Картинки рисуются через Pillow; без него остаётся плоский вид."""
import base64
import io
import tkinter as tk

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = ImageDraw = None


def mix(a: str, b: str, k: float) -> str:
    """Цвет между a и b: k=0 даёт a, k=1 даёт b."""
    ca, cb = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * k) for x, y in zip(ca, cb))


# Tk растягивает картинку элемента, укладывая её середину плиткой. Из маленькой картинки с прозрачностью
# получаются тысячи кусочков на каждую перерисовку, и окно заметно тормозит. Поэтому картинки большие
# (середина укладывается один раз) и непрозрачные (углы сразу залиты цветом фона).


def _photo(root, im, back):
    flat = Image.new("RGB", im.size, back)
    flat.paste(im, (0, 0), im)
    buf = io.BytesIO()
    flat.save(buf, "PNG")
    return tk.PhotoImage(master=root, data=base64.b64encode(buf.getvalue()))


def _image(root, size, radius, back, fill=None, outline=None, line=1, underline=None):
    """Скруглённый прямоугольник на фоне back (рисуется вчетверо крупнее ради сглаживания)."""
    w, h = size
    big_w, big_h = w * 4, h * 4
    im = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if fill or outline:
        d.rounded_rectangle((0, 0, big_w - 1, big_h - 1), radius * 4, fill=fill, outline=outline,
                            width=line * 4 if outline else 0)
    if underline:
        d.rounded_rectangle((radius * 4, big_h - line * 8, big_w - radius * 4, big_h - 1), line * 4, fill=underline)
    return _photo(root, im.resize(size, Image.LANCZOS), back)


def _element(root, style, name, specs, radius, back, size):
    """Создаёт элемент из картинок один раз: ttk не даёт переопределить элемент с тем же именем."""
    if not hasattr(root, "_style_images"):
        root._style_images = {}
    if name not in root._style_images:
        images = [(state, _image(root, size, radius, back, **kw)) for state, kw in specs]
        least = radius * 2 + 4          # без этого кнопка не могла бы стать меньше исходной картинки
        style.element_create(name, "image", images[-1][1], *[(s, i) for s, i in images[:-1]],
                             border=radius + 1, sticky="nsew", width=least, height=least)
        root._style_images[name] = images       # ссылки нужны, иначе Tk потеряет картинки
    return name


def _check_image(root, size, radius, back, fill, outline, line, tick=None, gap=6):
    """Квадратик флажка с галочкой; справа пустой отступ до подписи."""
    big = size * 4
    im = Image.new("RGBA", (big + gap * 4, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius * 4, fill=fill, outline=outline, width=line * 4)
    if tick:
        d.line([(big * .22, big * .52), (big * .42, big * .72), (big * .79, big * .30)], fill=tick,
               width=max(round(big * .13), 4), joint="curve")
    return _photo(root, im.resize((size + gap, size), Image.LANCZOS), back)


def _checkbox(root, style, key, t, scale, line):
    name = "%s.check.box" % key
    if name not in root._style_images:
        size, gap, radius = round(15 * scale), round(6 * scale), max(round(4 * scale), 3)
        looks = [("disabled selected", t["border"], t["border"], t["muted"]),
                 ("disabled", t["bg"], t["border"], None),
                 ("selected", t["accent"], t["accent"], t["accent_fg"]),
                 ("active", t["entry"], t["accent"], None),
                 ("", t["entry"], mix(t["border"], t["muted"], 0.5), None)]
        images = [(st, _check_image(root, size, radius, t["bg"], f, o, line, tick, gap)) for st, f, o, tick in looks]
        style.element_create(name, "image", images[-1][1], *[(tuple(s.split()), i) for s, i in images[:-1]],
                             sticky="w")
        root._style_images[name] = images
    style.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nsew", "children": [
        (name, {"side": "left", "sticky": ""}),
        ("Checkbutton.label", {"side": "left", "sticky": "nsew"})]})])
    style.configure("TCheckbutton", padding=0)


def apply(root, style, key: str, t: dict) -> bool:
    scale = max(root.winfo_fpixels("1i") / 96.0, 1.0)
    radius, line = max(round(6 * scale), 4), max(round(scale), 1)
    pad = (round(10 * scale), round(2 * scale))
    mini = (round(3 * scale), round(1 * scale))
    fill, edge = t["btn"], t["border"]
    hover = mix(t["btn"], t["accent"], 0.22)
    accent, accent_hover = t["accent"], mix(t["accent"], "#ffffff", 0.16)

    if Image is None:
        style.configure("TButton", padding=pad, width=0, relief="flat", lightcolor=fill, darkcolor=fill)
        return False

    big = (round(420 * scale), round(48 * scale))
    looks = {
        "TButton": [("disabled", dict(fill=t["bg"], outline=edge, line=line)),
                    ("pressed", dict(fill=accent, outline=accent, line=line)),
                    ("active", dict(fill=hover, outline=accent, line=line)),
                    ("focus", dict(fill=fill, outline=accent, line=line)),
                    ("", dict(fill=fill, outline=edge, line=line))],
        "Accent.TButton": [("disabled", dict(fill=edge)),
                           ("pressed", dict(fill=t["accent2"])),
                           ("active", dict(fill=accent_hover)),
                           ("focus", dict(fill=accent, outline=t["fg"], line=line)),
                           ("", dict(fill=accent))],
    }
    for name, specs in looks.items():
        element = _element(root, style, "%s.%s.face" % (key, name.replace(".", "_")), specs, radius, t["bg"], big)
        style.layout(name, [(element, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
        style.configure(name, background=t["bg"], padding=pad, width=0, anchor="center")
        style.map(name, background=[])
    style.configure("TButton", foreground=t["fg"])
    style.map("TButton", foreground=[("disabled", t["muted"]), ("pressed", t["accent_fg"])])
    style.configure("Accent.TButton", foreground=t["accent_fg"])
    style.map("Accent.TButton", foreground=[])

    style.layout("Mini.TButton", style.layout("TButton"))       # маленькие квадратные: + × ▲ ▼
    style.configure("Mini.TButton", background=t["bg"], foreground=t["fg"], padding=mini, width=2, anchor="center")

    _checkbox(root, style, key, t, scale, line)
    style.configure("TSeparator", background=t["border"])

    tab = _element(root, style, "%s.tab.face" % key, [
        ("selected", dict(fill=t["btn"], underline=accent, line=line + 1)),
        ("active", dict(fill=mix(t["bg"], t["btn"], 0.7))),
        ("", dict())], radius, t["bg"], big)
    style.layout("TNotebook.Tab", [(tab, {"sticky": "nsew", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nsew", "children": [
            ("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    style.configure("TNotebook", tabmargins=(0, 0, 0, round(3 * scale)))
    style.configure("TNotebook.Tab", background=t["bg"], padding=(round(9 * scale), round(3 * scale)))
    style.map("TNotebook.Tab", background=[], padding=[], expand=[],
              foreground=[("selected", t["accent"]), ("active", t["fg"])])
    return True
