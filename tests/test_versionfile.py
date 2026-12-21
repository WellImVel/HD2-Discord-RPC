import unittest

import _path  # noqa: F401
import make_version_file as m


class VersionFileTests(unittest.TestCase):
    def test_valid_python_and_numbers(self):
        calls = {}

        def rec(name):
            def f(*a, **k):
                calls.setdefault(name, []).append((a, k))
                return (name, a, k)
            return f
        ns = {n: rec(n) for n in ("VSVersionInfo", "FixedFileInfo", "StringFileInfo", "StringTable",
                                  "StringStruct", "VarFileInfo", "VarStruct")}
        eval(m.build_text("2.2.2"), ns)
        self.assertEqual(calls["FixedFileInfo"][0][1]["filevers"], (2, 2, 2, 0))
        strings = {a[0]: a[1] for a, _k in calls["StringStruct"]}
        self.assertEqual(strings["FileVersion"], "2.2.2.0")
        self.assertEqual(strings["OriginalFilename"], "hd2_rpc.exe")

    def test_short_and_long_versions(self):
        self.assertIn("(3, 0, 0, 0)", m.build_text("3"))
        self.assertIn("(1, 2, 3, 4)", m.build_text("1.2.3.4.5"))

    def test_reads_app_version(self):
        from hd2rpc.config import APP_VERSION
        self.assertEqual(m.app_version(), APP_VERSION)


if __name__ == "__main__":
    unittest.main()
