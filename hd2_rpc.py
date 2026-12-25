"""Helldivers 2 -> Discord Rich Presence. Точка входа: python hd2_rpc.py"""
import argparse
import os
import sys
import tempfile
import threading
import traceback

from hd2rpc.dpi import enable_dpi_awareness

DPI_MODE = enable_dpi_awareness()          # до создания первого окна Tk, иначе Windows растянет окно картинкой

from hd2rpc import crash, openfile
from hd2rpc.config import load_config, save_config, set_autostart, already_running


def selftest(result_path: str) -> int:
    """Проверка собранной программы: открывает окно во временной папке, ждёт пару секунд и закрывает.
    Результат пишется в файл, потому что у exe без консоли вывода нет. Используется в GitHub Actions."""
    code, text = 1, ""
    watchdog = threading.Timer(100, lambda: os._exit(3))     # окно с сообщением, которое никто не закроет, не должно вешать проверку
    watchdog.daemon = True
    watchdog.start()
    try:
        os.environ["APPDATA"] = tempfile.mkdtemp(prefix="hd2rpc_selftest_")
        crash.install()
        cfg = load_config()
        cfg.update(wizard_done=True, install_choice="portable", update_check=False, update_auto=False,
                   autostart=False, whatsnew={})
        save_config(cfg)
        from hd2rpc.gui import App
        app = App(False)
        app.root.after(2500, app.quit)
        app.run()
        records = [r for r in crash.read_crash().strip().split("\n\n") if r.strip()]
        tray = [r for r in records if "pystray" in r]       # трей на сервере без рабочего стола может не встать: это не поломка программы
        errors = [r for r in records if r not in tray]
        if errors:                                          # программа запустилась, но по пути были необработанные ошибки
            text = "SELFTEST FAILED: errors were written to crash.log\n" + "\n\n".join(errors)[-3000:] + "\n"
        else:
            text = "SELFTEST OK dpi=%s worker_alive=%s tray_warnings=%d\n" % (DPI_MODE, app.worker.is_alive(), len(tray))
            code = 0
    except BaseException:
        text = "SELFTEST FAILED\n" + traceback.format_exc()
    try:
        with open(result_path, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    return code


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", nargs="*", default=[], help="файл профиля (.hd2profile), чтобы открыть его в программе")
    parser.add_argument("--minimized", action="store_true", help="стартовать свёрнутой в трей (если включено в настройках)")
    parser.add_argument("--hidden", action="store_true", help="всегда стартовать свёрнутой в трей")
    parser.add_argument("--remove-autostart", action="store_true", help="убрать из автозагрузки и выйти")
    parser.add_argument("--selftest", metavar="FILE", help="проверить, что программа запускается, записать результат в FILE")
    args = parser.parse_args()

    if args.selftest:
        code = selftest(args.selftest)
        os._exit(code)          # результат уже записан; не ждём фоновые потоки (трей, worker), чтобы проверка не зависала
    if args.remove_autostart:
        try:
            set_autostart(False)
        except OSError:
            pass
        return 0
    profile = openfile.find_profile_arg(args.profile)
    if already_running():
        if profile:
            openfile.send_to_running(profile)       # работающая программа сама откроет файл
        elif not (args.minimized or args.hidden):
            openfile.send_show_request()            # обычный запуск ярлыком: показать окно уже работающей копии
        return 0
    crash.install()
    openfile.clear_inbox()                          # всё, что лежит в ящике, осталось от прошлых запусков

    try:
        cfg = load_config()
        from hd2rpc.gui import App
        App(args.hidden or (args.minimized and cfg["start_minimized"]), open_file=profile).run()
    except BaseException as e:
        if isinstance(e, SystemExit):
            raise
        # Запуск не удался. Без этого в трее мог бы остаться значок без окна, а занятый mutex не пускал бы новые запуски.
        crash.handle(type(e), e, e.__traceback__, "startup")
        os._exit(1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
