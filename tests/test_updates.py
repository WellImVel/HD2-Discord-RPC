import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import _path  # noqa: F401
import os
import tempfile

from hd2rpc import updates
from hd2rpc.updates import (expected_sha256, build_swap_script, download_exe, fetch_update_info, is_newer, is_valid_source,
                            normalize_source, parse_version)


class Handler(BaseHTTPRequestHandler):
    PAGES = {"/j": json.dumps({"version": "9.0.0", "url": "https://example.com/d", "notes": "new"}),
             "/t": "3.1\n",
             "/gh": json.dumps({"tag_name": "v2.5.0", "html_url": "https://github.com/o/r/releases/tag/v2.5.0",
                                "body": "notes", "assets": [{"name": "src.zip", "browser_download_url": "https://x/src.zip"},
                                                            {"name": "hd2_rpc.exe", "browser_download_url": "https://x/hd2_rpc.exe"}]}),
             "/sum": "%s  hd2_rpc.exe\n" % ("ab" * 32),
             "/exe": "MZ" + "0" * 2000, "/notexe": "<html>" + "0" * 2000, "/empty": "{}", "/bad": json.dumps({"version": "9", "url": "javascript:x"})}

    def do_GET(self):
        body = self.PAGES.get(self.path)
        self.send_response(200 if body is not None else 404)
        self.end_headers()
        if body is not None:
            self.wfile.write(body.encode())

    def log_message(self, *a):
        pass


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_versions(self):
        self.assertEqual(parse_version("v2.1.0"), (2, 1, 0))
        self.assertTrue(is_newer("2.0.10", "2.0.9"))
        self.assertFalse(is_newer("2.0.0", "2.0.0"))
        self.assertFalse(is_newer("1.9", "2.0.0"))

    def test_json(self):
        self.assertEqual(fetch_update_info(self.base + "/j")["version"], "9.0.0")

    def test_plain_text(self):
        self.assertEqual(fetch_update_info(self.base + "/t")["version"], "3.1")

    def test_unsafe_link_dropped(self):
        self.assertEqual(fetch_update_info(self.base + "/bad")["url"], "")

    def test_github_release(self):
        i = fetch_update_info(self.base + "/gh")
        self.assertEqual((i["version"], i["download"]), ("v2.5.0", "https://x/hd2_rpc.exe"))
        self.assertTrue(is_newer(i["version"], "2.0.0"))

    def test_checksum_sources(self):
        info = {"sha256_url": self.base + "/sum", "sha256": "cd" * 32}
        self.assertEqual(expected_sha256(info), "ab" * 32)                  # файл .sha256 важнее
        self.assertEqual(expected_sha256({"sha256_url": self.base + "/nope", "sha256": "cd" * 32}), "cd" * 32)
        self.assertEqual(expected_sha256({}), "")

    def test_github_asset_digest(self):
        h = "ef" * 32
        Handler.PAGES["/gh2"] = json.dumps({"tag_name": "v3", "assets": [
            {"name": "hd2_rpc.exe", "browser_download_url": "https://x/e.exe", "digest": "sha256:" + h},
            {"name": "hd2_rpc.exe.sha256", "browser_download_url": "https://x/e.exe.sha256"}]})
        i = fetch_update_info(self.base + "/gh2")
        self.assertEqual((i["sha256"], i["sha256_url"]), (h, "https://x/e.exe.sha256"))

    def test_download_checks_hash(self):
        import hashlib
        dest = os.path.join(tempfile.mkdtemp(), "ok.exe")
        good = hashlib.sha256(("MZ" + "0" * 2000).encode()).hexdigest()
        self.assertEqual(download_exe(self.base + "/exe", dest, min_size=100, sha256=good), 2002)
        bad = os.path.join(tempfile.mkdtemp(), "bad.exe")
        with self.assertRaises(ValueError):
            download_exe(self.base + "/exe", bad, min_size=100, sha256="00" * 32)
        self.assertFalse(os.path.exists(bad) or os.path.exists(bad + ".part"))

    def test_normalize(self):
        api = "https://api.github.com/repos/o/r/releases/latest"
        self.assertEqual(normalize_source("o/r"), api)
        self.assertEqual(normalize_source("https://github.com/o/r"), api)
        self.assertEqual(normalize_source("https://github.com/o/r.git"), api)
        self.assertEqual(normalize_source("https://example.com/v.txt"), "https://example.com/v.txt")
        self.assertTrue(is_valid_source("o/r"))
        self.assertFalse(is_valid_source("ftp://x"))
        self.assertFalse(is_valid_source("just words"))

    def test_download_exe(self):
        d = tempfile.mkdtemp()
        dest = os.path.join(d, "new.exe")
        self.assertEqual(download_exe(self.base + "/exe", dest, min_size=100), 2002)
        self.assertTrue(os.path.exists(dest))
        bad = os.path.join(d, "bad.exe")
        with self.assertRaises(ValueError):
            download_exe(self.base + "/notexe", bad, min_size=100)      # не exe
        with self.assertRaises(ValueError):
            download_exe(self.base + "/exe", bad)                       # слишком маленький
        with self.assertRaises(ValueError):
            download_exe("http://example.com/a.exe", bad)               # только https
        self.assertEqual(os.listdir(d), ["new.exe"])                    # мусора не остаётся

    def test_swap_script(self):
        txt = build_swap_script(r"C:\app\new.exe", r"C:\app\hd2_rpc.exe")
        self.assertIn('move /y "C:\\app\\new.exe" "C:\\app\\hd2_rpc.exe"', txt)
        self.assertIn('start "" "C:\\app\\hd2_rpc.exe" --minimized', txt)
        self.assertIn("goto wait", txt)
        self.assertIn("PYINSTALLER_RESET_ENVIRONMENT=1", txt)
        self.assertFalse(updates.can_self_update())                     # из исходников само-обновления нет

    def test_errors(self):
        for url in (self.base + "/empty", self.base + "/nope", "file:///etc/passwd", "ftp://x"):
            with self.assertRaises(Exception):
                fetch_update_info(url)


if __name__ == "__main__":
    unittest.main()
