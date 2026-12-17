"""Распознавание отряда и места (корабль/миссия) по кадрам окна игры."""
import colorsys
import ctypes
import sys
import threading
import time
from .deps import np, HAVE_NUMPY, Image, HAVE_PIL, WindowsCapture, HAVE_WGC
from .i18n import T

# ---------------- Распознавание отряда по экрану ----------------
# На корабле слева внизу виден список карточек отряда. У каждой карточки тонкая (3 px)
# яркая цветная полоска; цвет зависит от места игрока (оранжевый, зелёный, синий, розовый).
# Программа снимает картинку окна игры (как это делает OBS) и считает такие полоски.
# В игру она не лезет: память и процесс игры не читаются и не изменяются.

SLOT_HUES = (28, 108, 219, 296)     # оттенки цветов мест игроков, измерены на скриншотах
HUE_TOL = 16


def _slot_of(rgb):
    h = colorsys.rgb_to_hsv(*[v / 255 for v in rgb])[0] * 360
    for i, ref in enumerate(SLOT_HUES):
        d = abs(h - ref)
        if min(d, 360 - d) <= HUE_TOL:
            return i
    return None


def count_ship_party(img, ref_h=None, x_frac=1.0, y_frac=0.0, min_h=0.028, max_h=0.10, x_max=None):
    """img: HxWx3 uint8 (RGB) - левый нижний угол кадра игры. ref_h - высота ВСЕГО кадра игры
    (размеры полосок считаются от неё). Возвращает (число, x, [(y0, y1, слот), ...])."""
    H, W, _ = img.shape
    ref = ref_h or H
    xm = max(int(W * x_frac), 20)
    y0 = int(H * y_frac)
    sub = img[y0:, :xm].astype(np.float32) / 255
    mx = sub.max(2)
    chroma = mx - sub.min(2)
    stripe = (mx > 0.45) & (chroma > 0.25)
    gap = 3
    lo, hi = int(ref * min_h), int(ref * max_h)
    best = (0, None, [])
    xe = xm - gap if x_max is None else min(xm - gap, x_max)
    for x in range(gap, xe):
        contrast = chroma[:, x] - np.maximum(chroma[:, x - gap], chroma[:, x + gap])
        ok = stripe[:, x] & (contrast > 0.18)           # резкий цветной контраст с соседями
        runs = []
        y = 0
        n = ok.shape[0]
        while y < n:
            if ok[y]:
                st = y
                while y < n and ok[y]:
                    y += 1
                if lo <= y - st <= hi:
                    slot = _slot_of((sub[st:y, x].mean(0) * 255).astype(int))
                    if slot is not None:                # рамки кнопок и т.п. по цвету отсекаются
                        runs.append((st + y0, y - 1 + y0, slot))
            else:
                y += 1
        if len({r[2] for r in runs}) > len({r[2] for r in best[2]}):
            best = (len({r[2] for r in runs}), x, runs)  # разные цвета = разные игроки
    return best


def count_party_place(img, frame_h, frame_w):
    """img - левый нижний угол кадра игры. Сначала ищем карточки отряда на корабле (полоски
    высотой ~4.6% кадра), если их нет - цветные метки C3/B2/M1/V4 в миссии (~2.3%, у самого края).
    Возвращает (число, x, полоски, место), место: "ship", "mission" или None."""
    res = count_ship_party(img, ref_h=frame_h)
    if res[0]:
        return res + ("ship",)
    res = count_ship_party(img, ref_h=frame_h, min_h=0.018, max_h=0.030, x_max=int(frame_w * 0.045))
    return res + ("mission" if res[0] else None,)


def count_party(img, frame_h, frame_w):
    return count_party_place(img, frame_h, frame_w)[:3]


def game_window(pid):
    """Главное окно игры: (hwnd, клиентская область на экране (l,t,r,b), внешний прямоугольник
    окна (l,t,r,b)) или None (Windows)."""
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []
    enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid:
                rect = wintypes.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(rect))
                pt = wintypes.POINT(0, 0)
                user32.ClientToScreen(hwnd, ctypes.byref(pt))
                outer = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(outer))
                found.append((int(hwnd), (pt.x, pt.y, pt.x + rect.right, pt.y + rect.bottom),
                              (outer.left, outer.top, outer.right, outer.bottom)))
        return True

    user32.EnumWindows(enum_proc(cb), 0)
    if not found:
        return None
    return max(found, key=lambda f: (f[1][2] - f[1][0]) * (f[1][3] - f[1][1]))


def game_client_rect(pid):
    """Прямоугольник клиентской области окна игры на экране (Windows) или None."""
    win = game_window(pid)
    return win[1] if win else None


class GameCapture:
    """Один постоянный сеанс Windows Graphics Capture на всё время игры. Из каждого кадра
    (не чаще раза в 5 секунд) копируется только левый нижний угол со списком отряда, а не весь экран:
    так память не растёт. Сеанс не пересоздаётся на каждом замере."""

    MAX_AGE = 30.0                      # кадр старше этого (окно свёрнуто) считается устаревшим

    def __init__(self):
        self.ctl = None
        self.key = None
        self.latest = None              # (RGB-кусок, время)
        self.closed = False
        self.fresh = threading.Event()

    @property
    def active(self):
        return self.ctl is not None

    def close(self):
        ctl, self.ctl = self.ctl, None
        self.key = None
        self.latest = None
        self.fresh.clear()
        if ctl is not None:
            try:
                ctl.stop()
            except Exception:
                pass

    def _start(self, hwnd, client, outer):
        ox, oy = client[0] - outer[0], client[1] - outer[1]       # рамка и заголовок окна
        cw, ch = client[2] - client[0], client[3] - client[1]
        ow, oh = outer[2] - outer[0], outer[3] - outer[1]
        self.closed = False
        self.fresh.clear()
        state = {"t": 0.0}
        cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=hwnd,
                             minimum_update_interval=5000)

        @cap.event
        def on_frame_arrived(frame, control):
            now = time.time()
            if now - state["t"] < 5.0:
                return
            state["t"] = now
            try:
                a = frame.frame_buffer
                fh, fw = a.shape[:2]
                if abs(fw - ow) <= 2 and abs(fh - oh) <= 2 and (ox or oy):
                    a = a[oy:oy + ch, ox:ox + cw]
                crop = crop_hud(a)                                      # вид, без копирования
                self.latest = (np.ascontiguousarray(crop[:, :, 2::-1]), now)   # BGRA -> RGB, копия куска
                self.fresh.set()
            except Exception:
                pass

        @cap.event
        def on_closed():
            self.closed = True

        self.ctl = cap.start_free_threaded()
        self.key = (hwnd, client, outer)

    def get(self, hwnd, client, outer, timeout=3.0):
        """Свежий кусок кадра (RGB) или None."""
        if not (HAVE_WGC and HAVE_NUMPY):
            return None
        try:
            if self.ctl is not None and (self.closed or self.key != (hwnd, client, outer)):
                self.close()
            if self.ctl is None:
                self._start(hwnd, client, outer)
        except Exception:
            self.close()
            return None
        if self.latest is None:
            self.fresh.wait(timeout)
        got = self.latest
        if got is None or time.time() - got[1] > self.MAX_AGE:
            return None
        return got[0]


def crop_hud(full):
    """Из полного кадра игры берёт левый нижний угол, где стоит список отряда."""
    h, w = full.shape[:2]
    return full[int(h * 0.5):, :int(w * 0.14)]


def foreground_pid():
    """PID процесса, чьё окно сейчас на переднем плане (Windows), иначе None."""
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        return owner.value or None
    except Exception:
        return None


def bring_game_to_front(pid):
    """Разворачивает окно игры и выводит его на передний план. True, если окно найдено."""
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found = []
        enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lparam):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user32.IsWindowVisible(hwnd):
                rect = wintypes.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(rect))
                found.append((rect.right * rect.bottom, hwnd))
            return True

        user32.EnumWindows(enum_proc(cb), 0)
        if not found:
            return False
        hwnd = max(found)[1]
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)          # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


class PartyDetector:
    """Читает размер отряда с экрана. Сглаживает: значение принимается после двух одинаковых
    замеров подряд; если список скрыт (0 полосок), остаётся последнее известное значение."""

    def __init__(self):
        self.hist = []
        self.last = None
        self._warned = None
        self.method = None
        self.capture = GameCapture()
        self.place_raw = None
        self.place = None               # "ship" / "mission" / None
        self.place_hist = []

    def close(self):
        self.capture.close()

    def clear_screen(self):
        self.place = self.place_raw = None
        self.place_hist = []

    def reset(self):
        self.hist = []
        self.last = None
        self.clear_screen()
        self.capture.close()

    def _warn(self, log, key, text):
        if self._warned != key:
            self._warned = key
            log(text)

    def read(self, pid, log, debug_path=None, require_front=True):
        """Один замер: число полосок (0 - список не виден) или None, если снять экран не удалось."""
        if not HAVE_NUMPY or not HAVE_PIL:
            self._warn(log, "deps", T("Распознавание отряда: не хватает numpy/pillow"))
            return None
        try:
            win = game_window(pid)
            if not win:
                self._warn(log, "norect", T("Распознавание отряда: окно игры не найдено"))
                return None
            hwnd, client, outer = win
            w, h = client[2] - client[0], client[3] - client[1]
            if w < 640 or h < 360:
                self._warn(log, "small", T("Распознавание отряда: окно игры свёрнуто или слишком маленькое"))
                return None
            arr = None
            self.method = None
            hud = self.capture.get(hwnd, client, outer)
            if hud is not None and hud.mean() >= 1.5:
                arr = hud
                self.method = "window"
            elif hud is not None:
                self._warn(log, "wgcblack", T("Распознавание отряда: окно игры отдало чёрный кадр, "
                                            "пробую снимок экрана"))
            if arr is None:                   # запасной способ: снимок экрана в месте, где стоит окно
                if require_front and sys.platform == "win32" and foreground_pid() != pid:
                    self._warn(log, "back", T("Распознавание отряда: окно игры не на переднем плане, "
                                            "замер пропущен"))
                    return None
                from PIL import ImageGrab
                l, t, r, b = client
                region = (l, t + int(h * 0.5), l + int(w * 0.14), b)
                arr = np.asarray(ImageGrab.grab(bbox=region, all_screens=True).convert("RGB"))
                self.method = "screen"
                if arr.mean() < 1.5:
                    self._warn(log, "black", T("Распознавание отряда: кадр чёрный. Включите в игре режим "
                                             "«Без рамки» или «Оконный» (в полноэкранном снять картинку нельзя)"))
                    return None
            n, x, runs, self.place_raw = count_party_place(arr, h, w)
            if debug_path:
                from PIL import ImageDraw
                dbg = Image.fromarray(arr)
                d = ImageDraw.Draw(dbg)
                for y0, y1, slot in runs:
                    d.rectangle((max((x or 0) - 4, 0), y0 - int(h * 0.5), (x or 0) + 4, y1 - int(h * 0.5)),
                                outline=(255, 255, 255), width=2)
                dbg.save(debug_path)
            self._warned = None
            return n
        except Exception as e:
            self._warn(log, "err:%s" % e, T("Распознавание отряда: ошибка: %s") % e)
            return None

    def pending(self):
        """True, если последний замер ещё не подтверждён вторым (значение не принято)."""
        return (bool(self.hist) and self.hist[-1] != self.last) or \
               (bool(self.place_hist) and self.place_hist[-1] != self.place)

    def update(self, pid, log):
        raw = self.read(pid, log)
        if raw is not None and raw > 0:         # нет данных или список скрыт: оставляем прошлое
            self.hist = (self.hist + [raw])[-2:]
            if len(self.hist) == 2 and self.hist[0] == self.hist[1]:
                self.last = raw
        if raw is not None and self.place_raw:
            self.place_hist = (self.place_hist + [self.place_raw])[-2:]
            if len(self.place_hist) == 2 and self.place_hist[0] == self.place_hist[1] \
                    and self.place != self.place_raw:
                self.place = self.place_raw
        return self.last


