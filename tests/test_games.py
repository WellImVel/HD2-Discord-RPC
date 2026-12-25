import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import _path  # noqa: F401
from hd2rpc import games, worker
from hd2rpc.config import DEFAULTS
from hd2rpc.presence import presence_args

CATALOG = [
    {"name": "Elden Ring", "executables": [{"name": "eldenring.exe", "os": "win32", "is_launcher": False},
                                           {"name": "elden ring/start_protected_game.exe", "os": "win32"}]},
    {"name": "Some Launcher", "executables": [{"name": "somelauncher.exe", "os": "win32", "is_launcher": True}]},
    {"name": "Generic", "executables": [{"name": "game.exe", "os": "win32"}]},
    {"name": "Linux Only", "executables": [{"name": "linuxgame", "os": "linux"}]},
    {"name": "Pathy", "executables": [{"name": ">pathy/bin/pathy.exe", "os": "win32"}]},
]


class FakeProc:
    def __init__(self, name, pid=1, exe="", created=1000.0):
        self.info = {"name": name, "exe": exe}
        self.pid = pid
        self._exe = exe
        self._created = created

    def exe(self):
        return self._exe

    def create_time(self):
        return self._created

    def is_running(self):
        return True


class ParseTests(unittest.TestCase):
    def test_manual(self):
        m = games.parse_manual("EldenRing.exe = Elden Ring  # comment\n\nbad line\nC:\\x\\Doom.EXE=DOOM")
        self.assertEqual(m, {"eldenring.exe": "Elden Ring", "doom.exe": "DOOM"})

    def test_manual_auto_name(self):
        m = games.parse_manual("unity.exe = *\nBlender.exe\nnot an exe\nC:\\p\\mspaint.exe  # Paint")
        self.assertEqual(m, {"unity.exe": "*", "blender.exe": "*", "mspaint.exe": "*"})

    def test_ignore_ignores_spaces_and_exe(self):
        ign = games.parse_ignore("OVR Advanced Settings\novradvancedsettings.exe")
        self.assertTrue(games.is_ignored("x.exe", "OVR AdvancedSettings", ign))      # название без пробелов
        self.assertTrue(games.is_ignored("ovradvancedsettings.exe", "Что-то иное", ign))
        self.assertTrue(games.is_ignored("OVRAdvancedSettings.exe", "Что-то иное", games.parse_ignore("OVR Advanced Settings")))
        self.assertFalse(games.is_ignored("game.exe", "Elden Ring", ign))

    def test_detectable(self):
        idx = games.parse_detectable(CATALOG)
        self.assertIn("eldenring.exe", idx)
        self.assertNotIn("somelauncher.exe", idx)       # лаунчеры пропускаем
        self.assertNotIn("game.exe", idx)               # слишком общее имя без пути
        self.assertNotIn("linuxgame", idx)
        self.assertEqual(games.match_known(idx, "pathy.exe", r"D:\Games\Pathy\bin\pathy.exe"), "Pathy")
        self.assertIsNone(games.match_known(idx, "pathy.exe", r"D:\Other\pathy.exe"))

    def test_find_other(self):
        idx = games.parse_detectable(CATALOG)
        procs = [FakeProc("explorer.exe"), FakeProc("helldivers2.exe"), FakeProc("EldenRing.exe", 5)]
        real = games.psutil.process_iter
        games.psutil.process_iter = lambda attrs=None: iter(procs)
        try:
            proc, name = games.find_other_game({}, idx, True)
            self.assertEqual((proc.pid, name), (5, "Elden Ring"))
            self.assertIsNone(games.find_other_game({}, idx, False))             # каталог выключен
            self.assertEqual(games.find_other_game({"explorer.exe": "X"}, {}, False)[1], "X")
            self.assertIsNone(games.find_other_game({"helldivers2.exe": "HD"}, {}, False))  # HD2 не считаем
        finally:
            games.psutil.process_iter = real


class GuessTests(unittest.TestCase):
    def test_paths(self):
        g = games.guess_from_path
        self.assertEqual(g("valheim.exe", r"D:\SteamLibrary\steamapps\common\Valheim\valheim.exe"), "Valheim")
        self.assertEqual(g("x.exe", r"C:\Program Files\Epic Games\Some_Game\Bin\x.exe"), "Some Game")
        self.assertIsNone(g("unitycrashhandler64.exe", r"D:\steamapps\common\Valheim\unitycrashhandler64.exe"))
        self.assertIsNone(g("epicgameslauncher.exe", r"C:\Program Files (x86)\Epic Games\Launcher\x.exe"))
        self.assertIsNone(g("vrserver.exe", r"D:\steamapps\common\SteamVR\bin\vrserver.exe"))
        self.assertIsNone(g("chrome.exe", r"C:\Program Files\Google\Chrome\chrome.exe"))
        self.assertIsNone(g("a.exe", ""))

    def test_find_guessed(self):
        procs = [FakeProc("chrome.exe", 1, r"C:\Chrome\chrome.exe"),
                 FakeProc("late.exe", 2, r"D:\steamapps\common\Late Game\late.exe", created=50.0),
                 FakeProc("early.exe", 3, r"D:\steamapps\common\Early Game\early.exe", created=10.0)]
        real = games.psutil.process_iter
        games.psutil.process_iter = lambda attrs=None: iter(procs)
        try:
            self.assertEqual(games.find_other_game({}, {}, False, True)[1], "Early Game")
            self.assertIsNone(games.find_other_game({}, {}, False, False))
            self.assertEqual(games.find_other_game({"chrome.exe": "Man"}, {}, False, True)[1], "Man")  # свой список главнее
        finally:
            games.psutil.process_iter = real


class IgnoreTests(unittest.TestCase):
    def run_find(self, procs, **kw):
        real = games.psutil.process_iter
        games.psutil.process_iter = lambda attrs=None: iter(procs)
        try:
            return games.find_other_game(**kw)
        finally:
            games.psutil.process_iter = real

    def test_wallpaper_engine_is_not_a_game(self):
        wp = FakeProc("wallpaper64.exe", 1, r"D:\steamapps\common\wallpaper_engine\wallpaper64.exe")
        self.assertIsNone(self.run_find([wp], manual={}, known={}, use_known=False, guess=True))
        # из каталога тоже
        idx = games.parse_detectable([{"name": "Wallpaper Engine",
                                       "executables": [{"name": "wallpaper32.exe", "os": "win32"}]}])
        wp2 = FakeProc("wallpaper32.exe", 2, r"C:\x\wallpaper32.exe")
        self.assertIsNone(self.run_find([wp2], manual={}, known=idx, use_known=True, guess=True))
        # а вот вручную - пожалуйста
        self.assertEqual(self.run_find([wp], manual={"wallpaper64.exe": "WE"}, known={}, use_known=False)[1], "WE")

    def test_user_ignore_by_name_and_exe(self):
        p = FakeProc("some.exe", 3, r"D:\steamapps\common\Cool_Tool\some.exe")
        self.assertEqual(self.run_find([p], manual={}, known={}, use_known=False, guess=True)[1], "Cool Tool")
        ign = games.parse_ignore("cool tool\n# comment")
        self.assertIsNone(self.run_find([p], manual={}, known={}, use_known=False, guess=True, ignore=ign))
        ign = games.parse_ignore("SOME.EXE")
        self.assertIsNone(self.run_find([p], manual={}, known={}, use_known=False, guess=True, ignore=ign))


class CatalogDownloadTests(unittest.TestCase):
    def test_download_and_cache(self):
        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(CATALOG).encode())

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        os.environ["APPDATA"] = tempfile.mkdtemp()
        try:
            n = games.download_known("http://127.0.0.1:%d/" % srv.server_port)
            self.assertGreaterEqual(n, 2)
            self.assertIn("eldenring.exe", games.load_known())
        finally:
            srv.shutdown()
        with self.assertRaises(ValueError):
            games.download_known("file:///etc/passwd")


class PresenceOtherTests(unittest.TestCase):
    def test_name_and_placeholder(self):
        c = dict(DEFAULTS, other_details="Playing {game}", other_state="", other_show_timer=True)
        a = presence_args(c, "other_", 55, {"game": "Elden Ring"})
        self.assertEqual((a["name"], a["details"], a["start"]), ("Elden Ring", "Playing Elden Ring", 55))
        self.assertNotIn("state", {k for k, v in a.items() if v})


class FakePresence:
    instances = []

    def __init__(self, cid):
        self.updates = []
        FakePresence.instances.append(self)

    def connect(self):
        pass

    def update(self, **kw):
        self.updates.append(kw)

    def clear(self):
        pass

    def close(self):
        pass


class WorkerOtherTests(unittest.TestCase):
    def test_other_game_flow(self):
        FakePresence.instances.clear()
        state = {"procs": [FakeProc("eldenring.exe", 5, created=1234.0)]}
        saved = (worker.Presence, worker.find_game, worker.CHECK_INTERVAL, worker.MIN_UPDATE_GAP,
                 games.psutil.process_iter, worker.OTHER_SCAN_EVERY)
        worker.Presence = FakePresence
        worker.find_game = lambda: None                    # Helldivers не запущена
        worker.CHECK_INTERVAL = 0.05
        worker.MIN_UPDATE_GAP = 0
        worker.OTHER_SCAN_EVERY = 0
        games.psutil.process_iter = lambda attrs=None: iter(state["procs"])
        cfg = dict(DEFAULTS, client_id="123", other_enabled=True, other_games="eldenring.exe = Elden Ring",
                   idle_enabled=False, other_details="", exit_with_game=False, other_cover=False)
        events = []
        w = worker.Worker(lambda: cfg, events.append)
        w.start()
        try:
            deadline = time.time() + 5
            while time.time() < deadline and not (FakePresence.instances and FakePresence.instances[-1].updates):
                time.sleep(0.05)
            upd = FakePresence.instances[-1].updates[-1]
            self.assertEqual(upd["name"], "Elden Ring")
            self.assertEqual(upd["start"], 1234)
            self.assertIn(("other", "Elden Ring"), events)
            n = len(FakePresence.instances[-1].updates)
            state["procs"] = []                              # игра закрылась
            time.sleep(0.5)
            self.assertTrue(any(e[0] == "log" and "Elden Ring" in e[1] for e in events))
            self.assertGreaterEqual(n, 1)
        finally:
            w.stop_event.set()
            w.join(3)
            (worker.Presence, worker.find_game, worker.CHECK_INTERVAL, worker.MIN_UPDATE_GAP,
             games.psutil.process_iter, worker.OTHER_SCAN_EVERY) = saved


if __name__ == "__main__":
    unittest.main()
