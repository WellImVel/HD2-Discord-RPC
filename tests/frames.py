"""Синтетические кадры для тестов: рисуем полоски карточек и метки миссии там, где их ищет детектор.
Настоящих скриншотов (с чужими никами) в архиве нет."""
import colorsys
import numpy as np

W, H = 1917, 1078
HUES = (28, 108, 219, 296)


def rgb(hue, s=0.9, v=0.95):
    return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hue / 360, s, v))


def blank(w=W, h=H, bg=(18, 20, 26)):
    img = np.empty((h, w, 3), np.uint8)
    img[:] = bg
    return img


def ship_frame(n, w=W, h=H):
    """n карточек на корабле: цветная полоска 3 px высотой ~4.6% кадра, у левого края."""
    img = blank(w, h)
    x = int(w * 0.0433)
    sh = int(h * 0.046)
    for i in range(n):
        y = int(h * 0.62) + i * int(sh * 1.5)
        img[y:y + sh, x:x + 3] = rgb(HUES[i])
        img[y:y + sh, x + 3:int(w * 0.12)] = (34, 36, 44)       # серая карточка рядом
    return img


def mission_frame(n, w=W, h=H):
    """n цветных меток-рамок (~2.7% высоты, тонкая рамка) у самого края."""
    img = blank(w, h)
    x = int(w * 0.027)
    th = int(h * 0.027)
    t = max(2, int(h * 0.0028))
    tw = int(w * 0.02)
    for i in range(n):
        y = int(h * 0.70) + i * int(th * 1.8)
        c = rgb(HUES[i])
        img[y:y + th, x:x + tw] = (30, 30, 36)
        img[y:y + th, x:x + t + 1] = c
        img[y:y + th, x + tw - t:x + tw] = c
        img[y:y + t, x:x + tw] = c
        img[y + th - t:y + th, x:x + tw] = c
    return img
