"""Общая горячая клавиша Windows (RegisterHotKey): работает и когда окно свёрнуто или открыта игра.

Это не перехват клавиатуры: система сообщает только о нажатии одной заранее выбранной комбинации."""
import ctypes
import sys
import threading

MODS = {"alt": 0x0001, "ctrl": 0x0002, "shift": 0x0004, "win": 0x0008}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
CHOICES = ("Ctrl+Alt+H", "Ctrl+Alt+F9", "Ctrl+Shift+F12", "Ctrl+Alt+P")


def parse(text: str):
    """«Ctrl+Alt+H» -> (модификаторы, код клавиши) или None. Буквы и цифры только вместе с Ctrl или Alt:
    иначе горячая клавиша отняла бы обычный набор текста."""
    parts = [p.strip().lower() for p in (text or "").split("+")]
    if not parts or not all(parts):
        return None
    *mods, key = parts
    flags = 0
    for m in mods:
        if m not in MODS:
            return None
        flags |= MODS[m]
    if len(key) == 1 and (key.isascii() and key.isalnum()):
        if not flags & (MODS["ctrl"] | MODS["alt"]):
            return None
        return flags, ord(key.upper())
    if key[:1] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        return flags, 0x70 + int(key[1:]) - 1
    return None


class HotKey:
    """Регистрирует комбинацию в своём потоке (Windows присылает нажатие тому потоку, что регистрировал)."""

    def __init__(self, on_press, user32=None, kernel32=None) -> None:
        self.on_press = on_press
        if user32 is None and sys.platform == "win32":
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user32, self.kernel32 = user32, kernel32
        self._thread = None
        self._tid = 0

    def set(self, text: str) -> bool:
        """Меняет комбинацию. Пустая строка выключает. False: не распознана или занята другой программой."""
        self.stop()
        if not text:
            return True
        combo = parse(text)
        if combo is None:
            return False
        if self.user32 is None:
            return False
        ready, result = threading.Event(), [False]
        self._thread = threading.Thread(target=self._loop, args=(combo, ready, result), daemon=True)
        self._thread.start()
        ready.wait(2)
        return result[0]

    def _loop(self, combo, ready, result) -> None:
        from ctypes import wintypes
        msg = wintypes.MSG()
        try:
            self._tid = self.kernel32.GetCurrentThreadId()
            self.user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)     # заводит очередь до PostThreadMessage
            result[0] = bool(self.user32.RegisterHotKey(None, 1, combo[0] | MOD_NOREPEAT, combo[1]))
        finally:
            ready.set()
        if not result[0]:
            return
        try:
            while self.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    self.on_press()
        finally:
            self.user32.UnregisterHotKey(None, 1)

    def stop(self) -> None:
        thread, self._thread = self._thread, None
        if thread is not None and thread.is_alive():
            self.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            thread.join(2)
