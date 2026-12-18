import os
import tempfile
import unittest

import _path  # noqa: F401
from hd2rpc import installer as I


class InstallerTests(unittest.TestCase):
    def test_prompt_mode(self):
        self.assertEqual(I.prompt_mode({}, True, False), "first")        # скачал впервые
        self.assertEqual(I.prompt_mode({}, True, True), "upgrade")       # обновился со старой версии
        self.assertIsNone(I.prompt_mode({"install_choice": "portable"}, True, True))
        self.assertIsNone(I.prompt_mode({"install_choice": "installed"}, True, False))
        self.assertIsNone(I.prompt_mode({}, False, False))               # из исходников не спрашиваем

    def test_copy_program(self):
        d = tempfile.mkdtemp()
        src = os.path.join(d, "dl", "hd2_rpc.exe")
        os.makedirs(os.path.dirname(src))
        with open(src, "wb") as f:
            f.write(b"MZ" + b"1" * 100)
        dest = I.copy_program(src, os.path.join(d, "Programs", "App"))
        self.assertEqual(os.path.basename(dest), "hd2_rpc.exe")
        with open(dest, "rb") as f:
            self.assertEqual(f.read(), b"MZ" + b"1" * 100)
        self.assertEqual(I.copy_program(src, os.path.dirname(src)), src)   # та же папка: ничего не копируем
        self.assertFalse([n for n in os.listdir(os.path.dirname(dest)) if n.endswith(".part")])

    def test_shortcut_script_quotes(self):
        txt = I.shortcut_script(r"C:\Users\O'Neil\App\hd2_rpc.exe", r"C:\Start\HD2.lnk")
        self.assertIn("O''Neil", txt)
        self.assertIn("CreateShortcut('C:\\Start\\HD2.lnk')", txt)
        self.assertIn("WorkingDirectory = 'C:\\Users\\O''Neil\\App'", txt)

    def test_launch_script(self):
        txt = I.launch_script(r"C:\App\hd2_rpc.exe")
        self.assertIn('start "" "C:\\App\\hd2_rpc.exe"', txt)
        self.assertIn("ping", txt)
        self.assertIn("PYINSTALLER_RESET_ENVIRONMENT=1", txt)

    def test_paths(self):
        os.environ["LOCALAPPDATA"] = "/x/local"
        os.environ["APPDATA"] = "/x/roam"
        self.assertTrue(I.default_install_dir().endswith(os.path.join("Programs", "HD2 Rich Presence")))
        self.assertTrue(I.shortcut_path().endswith("HD2 Rich Presence.lnk"))


if __name__ == "__main__":
    unittest.main()
