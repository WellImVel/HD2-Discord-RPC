"""Helldivers 2 -> Discord Rich Presence. Точка входа: python hd2_rpc.py"""
import argparse
import ctypes

from hd2rpc.config import load_config, set_autostart, already_running
from hd2rpc.gui import App


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minimized", action="store_true", help="стартовать свёрнутой в трей (если включено в настройках)")
    parser.add_argument("--hidden", action="store_true", help="всегда стартовать свёрнутой в трей")
    parser.add_argument("--remove-autostart", action="store_true", help="убрать из автозагрузки и выйти")
    args = parser.parse_args()

    if args.remove_autostart:
        try:
            set_autostart(False)
        except OSError:
            pass
        return
    if already_running():
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # чёткий текст на HiDPI
    except Exception:
        pass

    cfg = load_config()
    App(args.hidden or (args.minimized and cfg["start_minimized"])).run()


if __name__ == "__main__":
    main()
