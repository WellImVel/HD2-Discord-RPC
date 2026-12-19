"""Своя иконка программы: окно, трей, ярлык в меню Пуск.

Картинка хранится только у пользователя (%APPDATA%\\hd2_rpc\\app_icon.png и .ico).
Сам exe-файл свою иконку не меняет: она вшивается при сборке."""
import io
import os

from .config import config_path
from .deps import HAVE_PIL, Image

ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def png_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "app_icon.png")


def ico_path() -> str:
    return os.path.join(os.path.dirname(config_path()), "app_icon.ico")


def has_custom() -> bool:
    return os.path.exists(png_path()) and os.path.exists(ico_path())


def fit_square(im, size: int = 256, margin: float = 0.04):
    """Вписывает картинку в квадрат с прозрачными полями (форма не искажается)."""
    im = im.convert("RGBA")
    box = im.getbbox()                    # лишние прозрачные поля по краям убираем
    if box:
        im = im.crop(box)
    inner = max(1, int(size * (1 - 2 * margin)))
    scale = inner / max(im.size)
    w, h = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    im = im.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, ((size - w) // 2, (size - h) // 2), im)
    return out


def set_custom(src_path: str) -> None:
    """Делает иконку из выбранного файла. Бросает исключение, если файл не картинка."""
    if not HAVE_PIL:
        raise RuntimeError("нужен pillow")
    im = fit_square(Image.open(src_path))
    os.makedirs(os.path.dirname(png_path()), exist_ok=True)
    im.save(png_path(), "PNG")
    im.save(ico_path(), sizes=ICO_SIZES)


def clear_custom() -> None:
    for p in (png_path(), ico_path()):
        try:
            os.remove(p)
        except OSError:
            pass


def load_custom():
    """PIL-картинка своей иконки или None."""
    if not HAVE_PIL or not has_custom():
        return None
    try:
        return Image.open(png_path()).convert("RGBA")
    except Exception:
        return None


def to_png_bytes(im, size: int) -> bytes:
    buf = io.BytesIO()
    im.resize((size, size), Image.LANCZOS).save(buf, "PNG")
    return buf.getvalue()
