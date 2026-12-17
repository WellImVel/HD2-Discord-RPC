import os
import tempfile
import time
import unittest

import _path  # noqa: F401
from hd2rpc import covers, games, worker
from hd2rpc.config import DEFAULTS
from hd2rpc.presence import presence_args
from test_games import FakePresence, FakeProc


class CoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.tmp
        self.saved = (covers.http_json, covers.url_exists)

    def tearDown(self):
        covers.http_json, covers.url_exists = self.saved

    def make_steam(self):
        apps = os.path.join(self.tmp, "lib", "steamapps")
        os.makedirs(os.path.join(apps, "common", "Casualties Unknown"))
        with open(os.path.join(apps, "appmanifest_1.acf"), "w") as f:
            f.write('"AppState" { "appid" "1000" "name" "Other" "installdir" "Other" }')
        with open(os.path.join(apps, "appmanifest_2.acf"), "w") as f:
            f.write('"AppState" { "appid" "2386" "name" "Casualties: Unknown" "installdir" "Casualties Unknown" }')
        return os.path.join(apps, "common", "Casualties Unknown", "game.exe")

    def test_appid_from_exe(self):
        self.assertEqual(covers.appid_from_exe(self.make_steam()), 2386)
        self.assertIsNone(covers.appid_from_exe(r"C:\Program Files\Foo\foo.exe"))
        self.assertIsNone(covers.appid_from_exe(""))

    def test_search_exact_only(self):
        covers.http_json = lambda url: {"items": [{"id": 5, "name": "Casualties: Unknown Demo", "type": "app"},
                                                  {"id": 7, "name": "Casualties: Unknown", "type": "app"}]}
        self.assertEqual(covers.appid_from_search("casualties unknown"), 7)
        covers.http_json = lambda url: {"items": [{"id": 5, "name": "Something Else"}]}
        self.assertIsNone(covers.appid_from_search("Valheim"))
        covers.http_json = lambda url: 1 / 0
        self.assertIsNone(covers.appid_from_search("x"))

    def test_find_cover_fallback_and_cache(self):
        seen = []

        def exists(url):
            seen.append(url)
            return "header.jpg" in url and "cloudflare" in url          # вертикальной обложки нет

        covers.url_exists = exists
        url = covers.find_cover("Casualties: Unknown", self.make_steam())
        self.assertTrue(url.endswith("/2386/header.jpg"), url)
        covers.url_exists = lambda u: 1 / 0                              # из кэша сеть не нужна
        self.assertEqual(covers.find_cover("casualties unknown", ""), url)

    def test_not_found(self):
        covers.http_json = lambda url: {"items": []}
        self.assertEqual(covers.find_cover("Nope Game", ""), "")

    def test_https_only_download(self):
        with self.assertRaises(ValueError):
            covers.download_image("http://example.com/x.jpg")


class PresenceCoverTests(unittest.TestCase):
    def test_cover_used_unless_own_image(self):
        c = dict(DEFAULTS, other_large_image="")
        a = presence_args(c, "other_", 0, {"game": "G", "cover": "https://x/y.jpg"})
        self.assertEqual((a["large_image"], a["large_text"]), ("https://x/y.jpg", "G"))
        c["other_large_image"] = "mykey"
        self.assertEqual(presence_args(c, "other_", 0, {"game": "G", "cover": "https://x/y.jpg"})["large_image"], "mykey")


class WorkerCoverTests(unittest.TestCase):
    def test_cover_arrives_in_presence(self):
        os.environ["APPDATA"] = tempfile.mkdtemp()
        FakePresence.instances.clear()
        procs = [FakeProc("eldenring.exe", 5, created=1234.0)]
        saved = (worker.Presence, worker.find_game, worker.CHECK_INTERVAL, worker.MIN_UPDATE_GAP,
                 games.psutil.process_iter, worker.OTHER_SCAN_EVERY, worker.find_cover)
        worker.Presence = FakePresence
        worker.find_game = lambda: None
        worker.CHECK_INTERVAL, worker.MIN_UPDATE_GAP, worker.OTHER_SCAN_EVERY = 0.05, 0, 0
        games.psutil.process_iter = lambda attrs=None: iter(procs)
        worker.find_cover = lambda name, exe: "https://img/cover.jpg"
        cfg = dict(DEFAULTS, client_id="123", other_enabled=True, other_games="eldenring.exe = Elden Ring",
                   other_cover=True, exit_with_game=False)
        events = []
        w = worker.Worker(lambda: cfg, events.append)
        w.start()
        try:
            deadline = time.time() + 5
            while time.time() < deadline:
                inst = FakePresence.instances
                if inst and any(u.get("large_image") for u in inst[-1].updates):
                    break
                time.sleep(0.05)
            ups = FakePresence.instances[-1].updates
            self.assertEqual(ups[-1]["large_image"], "https://img/cover.jpg")
            self.assertIn(("cover", "Elden Ring", "https://img/cover.jpg"), events)
        finally:
            w.stop_event.set()
            w.join(3)
            (worker.Presence, worker.find_game, worker.CHECK_INTERVAL, worker.MIN_UPDATE_GAP,
             games.psutil.process_iter, worker.OTHER_SCAN_EVERY, worker.find_cover) = saved


if __name__ == "__main__":
    unittest.main()
