import os
import tempfile
import unittest

import _path  # noqa: F401
from hd2rpc import appicon, installer
from hd2rpc.deps import HAVE_PIL

if HAVE_PIL:
    from PIL import Image


@unittest.skipUnless(HAVE_PIL, "нужен pillow")
class AppIconTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.d

    def _src(self, size=(300, 120)):
        p = os.path.join(self.d, "src.png")
        Image.new("RGBA", size, (200, 30, 60, 255)).save(p)
        return p

    def test_fit_square_keeps_proportions(self):
        im = appicon.fit_square(Image.new("RGBA", (300, 120), (255, 0, 0, 255)))
        self.assertEqual(im.size, (256, 256))
        box = im.getbbox()
        w, h = box[2] - box[0], box[3] - box[1]
        self.assertAlmostEqual(w / h, 300 / 120, delta=0.1)
        self.assertEqual(im.getpixel((0, 0))[3], 0)               # углы прозрачные

    def test_set_and_clear(self):
        self.assertFalse(appicon.has_custom())
        appicon.set_custom(self._src())
        self.assertTrue(appicon.has_custom())
        ico = Image.open(appicon.ico_path())
        self.assertIn((256, 256), ico.info.get("sizes", {(256, 256)}))
        self.assertEqual(appicon.load_custom().size, (256, 256))
        appicon.clear_custom()
        self.assertFalse(appicon.has_custom())
        self.assertIsNone(appicon.load_custom())

    def test_bad_file_raises_and_keeps_old(self):
        appicon.set_custom(self._src())
        bad = os.path.join(self.d, "bad.png")
        open(bad, "wb").write(b"not an image")
        with self.assertRaises(Exception):
            appicon.set_custom(bad)
        self.assertTrue(appicon.has_custom())

    def test_shortcut_uses_custom_icon(self):
        txt = installer.shortcut_script(r"C:\A\hd2_rpc.exe", r"C:\S\x.lnk", r"C:\Data\app_icon.ico")
        self.assertIn(r"C:\Data\app_icon.ico", txt)
        self.assertNotIn("hd2_rpc.exe,0", txt)
        self.assertIn("hd2_rpc.exe,0", installer.shortcut_script(r"C:\A\hd2_rpc.exe", r"C:\S\x.lnk"))


if __name__ == "__main__":
    unittest.main()
