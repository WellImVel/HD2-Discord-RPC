import os
import sys
import tempfile
import threading
import unittest

import _path  # noqa: F401
from hd2rpc import crash
from hd2rpc import config as C


def make_error():
    try:
        raise ValueError("секретная ошибка 42")
    except ValueError:
        return sys.exc_info()


class CrashTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.tmp
        crash.reset_for_tests()
        self.old_hooks = sys.excepthook, threading.excepthook

    def tearDown(self):
        sys.excepthook, threading.excepthook = self.old_hooks
        crash._state["installed"] = False
        crash.reset_for_tests()

    def test_handle_writes_file_with_version(self):
        text = crash.handle(*make_error(), where="тест")
        self.assertIn("ValueError: секретная ошибка 42", text)
        saved = crash.read_crash()
        self.assertIn("v" + C.APP_VERSION, saved)
        self.assertIn("тест", saved)
        self.assertTrue(os.path.exists(crash.crash_path()))

    def test_notify_is_throttled(self):
        got = []
        crash.set_notify(got.append)
        crash.handle(*make_error())
        crash.handle(*make_error())                         # та же ошибка сразу же: окно второй раз не нужно
        self.assertEqual(len(got), 1)

    def test_other_error_waits_for_gap(self):
        self.assertTrue(crash.should_show_dialog("a\n  File x, line 1\nE: 1", now=1000.0))
        self.assertFalse(crash.should_show_dialog("b\n  File y, line 2\nE: 2", now=1010.0))   # слишком скоро
        self.assertTrue(crash.should_show_dialog("b\n  File y, line 2\nE: 2", now=1000.0 + crash.DIALOG_GAP + 1))
        self.assertFalse(crash.should_show_dialog("a\n  File x, line 1\nE: 1", now=1000.0 + 2 * crash.DIALOG_GAP))  # повтор

    def test_signature_ignores_timestamp(self):
        a = "2026-01-01 10:00:00  v1  main\nTraceback (most recent call last):\n  File \"a.py\", line 3, in f\nValueError: x"
        b = "2026-02-02 11:11:11  v1  main\nTraceback (most recent call last):\n  File \"a.py\", line 3, in f\nValueError: x"
        self.assertEqual(crash.signature(a), crash.signature(b))

    def test_log_rotates(self):
        with open(crash.crash_path(), "w", encoding="utf-8") as f:
            f.write("x" * (crash.MAX_SIZE + 10))
        crash.write_crash("новая ошибка")
        self.assertTrue(os.path.exists(crash.crash_path() + ".old"))
        self.assertEqual(crash.read_crash().strip(), "новая ошибка")

    def test_handler_never_raises(self):
        crash.set_notify(lambda t: 1 / 0)                   # сломанный получатель не должен ронять программу
        crash.handle(*make_error())

    def test_hooks_installed(self):
        got = []
        crash.install(got.append)
        t = threading.Thread(target=lambda: 1 / 0, name="worker-x")
        t.start()
        t.join()
        self.assertIn("ZeroDivisionError", crash.read_crash())
        self.assertIn("thread worker-x", crash.read_crash())
        self.assertEqual(len(got), 1)

    def test_system_exit_and_keyboard_interrupt_ignored(self):
        crash.install()
        sys.excepthook(SystemExit, SystemExit(0), None)
        sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
        self.assertEqual(crash.read_crash(), "")

    def test_report_contains_errors(self):
        from hd2rpc.transfer import log_report
        report = log_report({"details": "x"}, "строка журнала", "Traceback: boom")
        self.assertIn("--- errors (crash.log) ---", report)
        self.assertIn("Traceback: boom", report)
        self.assertIn("строка журнала", report)
        self.assertNotIn("errors (crash.log)", log_report({"details": "x"}, "строка журнала"))


if __name__ == "__main__":
    unittest.main()
