"""Переключение версий и быстрые картинки кнопок."""
import os
import tempfile
import unittest
from unittest import mock

from hd2rpc import updates, versions


def release(tag, exe=True):
    assets = [{"name": "hd2_rpc.exe", "browser_download_url": "https://x/%s.exe" % tag,
               "digest": "sha256:" + "a" * 64}] if exe else []
    return {"tag_name": tag, "html_url": "https://x", "body": "", "assets": assets}


class VersionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"APPDATA": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def exe(self, name="app.exe", size=10):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(b"MZ" + b"0" * size)
        return path

    def test_copies_are_kept_and_old_ones_pruned(self):
        src = self.exe()
        for i in range(6):
            os.utime(src, (1000 + i, 1000 + i))
            versions.keep_copy(src, "2.0.%d" % i)
        self.assertEqual(sorted(versions.local_versions(0)), ["2.0.2", "2.0.3", "2.0.4", "2.0.5"])

    def test_same_version_new_build_replaces_copy(self):
        versions.keep_copy(self.exe(size=10), "2.5.0")
        path = versions.keep_copy(self.exe(size=20), "2.5.0")
        self.assertEqual(os.path.getsize(path), 22)

    def test_merge(self):
        found = [versions.release_info(release(t, e)) for t, e in (("v2.5.0", True), ("2.4.0", True), ("2.3.0", False))]
        rows = versions.merge(found, {"2.4.0": "p", "2.2.0": "q"}, current="2.5.0")
        self.assertEqual([(r["version"], r["current"], bool(r["release"]), r["path"]) for r in rows],
                         [("2.5.0", True, True, ""), ("2.4.0", False, True, "p"), ("2.2.0", False, False, "q")])

    def test_releases_url(self):
        self.assertEqual(versions.releases_url("a/b"), "https://api.github.com/repos/a/b/releases?per_page=20")
        self.assertEqual(versions.releases_url("https://example.com/v.json"), "")

    def test_no_rollback_script_for_very_old_versions(self):
        with mock.patch.object(updates.subprocess, "Popen") as popen:
            updates.schedule_replace("new.exe", "cur.exe", "2.2.0", rollback=False)
        script = popen.call_args[0][0][2]
        with open(script, encoding="utf-8") as f:
            text = f.read()
        os.remove(script)
        self.assertNotIn("taskkill", text)


class StyleImagesTest(unittest.TestCase):
    """Маленькая картинка элемента укладывается плиткой тысячи раз: окно тормозит и белеет."""

    def test_button_images_are_large_and_opaque(self):
        import tkinter as tk
        from tkinter import ttk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("нет экрана")
        from hd2rpc import widgetstyle
        from hd2rpc.uicommon import THEMES
        try:
            st = ttk.Style(root)
            st.theme_use("clam")
            if not widgetstyle.apply(root, st, "crimson", THEMES["crimson"]):
                self.skipTest("нет Pillow")
            for name, images in root._style_images.items():
                for _state, image in images:
                    if ".check." not in name:
                        self.assertGreaterEqual(image.width(), 400, name)
                        self.assertGreaterEqual(image.height(), 48, name)
                    self.assertFalse(image.transparency_get(0, 0), name)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
