"""Масштаб экрана Windows: явная DPI-осведомлённость и подгонка окон под размер экрана."""
import ctypes
import sys

# окно не должно быть выше экрана минус панель задач и заголовок
SCREEN_MARGIN_W = 24
SCREEN_MARGIN_H = 96


def enable_dpi_awareness(windll=None) -> str:
    """Просит Windows не растягивать окно картинкой, а отдать программе настоящие пиксели (чёткий текст).
    Пробует самый новый способ, потом старые. Возвращает название сработавшего: для журнала и тестов.
    Вызывать надо до создания первого окна Tk."""
    if windll is None:
        windll = getattr(ctypes, "windll", None)
    if windll is None:
        return "none"
    try:     # Windows 10 1703+: раздельный масштаб для каждого монитора
        if windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return "per-monitor-v2"
    except Exception:
        pass
    try:     # Windows 8.1+: на каждый монитор
        if windll.shcore.SetProcessDpiAwareness(2) == 0:
            return "per-monitor"
    except Exception:
        pass
    try:     # Windows Vista+: один масштаб на всё
        if windll.user32.SetProcessDPIAware():
            return "system"
    except Exception:
        pass
    return "none"


def screen_limits(win) -> tuple:
    """Сколько пикселей можно занять окну: (ширина, высота)."""
    return (max(win.winfo_screenwidth() - SCREEN_MARGIN_W, 320),
            max(win.winfo_screenheight() - SCREEN_MARGIN_H, 240))


def fits_screen(win) -> bool:
    win.update_idletasks()
    mw, mh = screen_limits(win)
    return win.winfo_reqwidth() <= mw and win.winfo_reqheight() <= mh


def place_dialog(win, parent=None, dx: int = 50, dy: int = 60, scroll=None) -> tuple:
    """Ставит диалог рядом с главным окном, но целиком на экране. Если он выше экрана и в нём есть ScrollFrame
    (scroll), содержимое получает полосу прокрутки; иначе размер обрезается до экрана.
    Возвращает итоговые (ширина, высота)."""
    win.update_idletasks()
    mw, mh = screen_limits(win)
    if scroll is not None and win.winfo_reqheight() > mh:
        chrome = win.winfo_reqheight() - scroll.winfo_reqheight()        # всё, что вокруг прокручиваемой части
        scroll.set_max_height(mh - chrome)
        win.update_idletasks()
    w, h = min(win.winfo_reqwidth(), mw), min(win.winfo_reqheight(), mh)
    # рабочий стол целиком: при нескольких мониторах окно не должно «прыгать» на основной
    vx, vy = win.winfo_vrootx(), win.winfo_vrooty()
    vw = win.winfo_vrootwidth() or win.winfo_screenwidth()
    vh = win.winfo_vrootheight() or win.winfo_screenheight()
    if parent is not None:
        x, y = parent.winfo_rootx() + dx, parent.winfo_rooty() + dy
    else:
        x, y = vx + (vw - w) // 2, vy + (vh - h) // 2
    x = max(vx, min(x, vx + vw - w - 8))
    y = max(vy, min(y, vy + vh - h - 48))
    clipped = w < win.winfo_reqwidth() or h < win.winfo_reqheight()
    win.geometry("%dx%d+%d+%d" % (w, h, x, y) if clipped else "+%d+%d" % (x, y))
    return w, h
