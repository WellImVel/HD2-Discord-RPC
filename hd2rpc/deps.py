"""Необязательные зависимости (программа работает и без них, теряя часть функций)."""
import sys

__all__ = ["np", "HAVE_NUMPY", "Image", "ImageDraw", "HAVE_PIL", "WindowsCapture", "HAVE_WGC", "pystray", "HAVE_TRAY"]

np = Image = ImageDraw = WindowsCapture = pystray = None

try:  # numpy нужен только для распознавания отряда по экрану
    import numpy as np
    HAVE_NUMPY = True
except Exception:
    HAVE_NUMPY = False
try:  # pillow нужен для значка в трее и картинки персонажа
    from PIL import Image, ImageDraw
    HAVE_PIL = True
except Exception:
    HAVE_PIL = False
try:  # захват содержимого окна игры (Windows Graphics Capture, как «Захват окна» в OBS)
    from windows_capture import WindowsCapture
    HAVE_WGC = sys.platform == "win32"
except Exception:
    HAVE_WGC = False
try:  # значок в трее необязателен
    import pystray
    HAVE_TRAY = HAVE_PIL
except Exception:
    HAVE_TRAY = False
