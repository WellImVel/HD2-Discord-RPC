"""Тесты возможностей версии 2.5: дни недели и скрытие в правилах, открытие профиля из файла, DPI,
выбор окна одной и той же программы, длительность ролика и полоса прогресса."""
import os
import tempfile
import time
import types
import unittest
from datetime import datetime

import _path  # noqa: F401
from hd2rpc import autoswitch as a
from hd2rpc import dpi, games, media, openfile
from hd2rpc.vrchat import VRChatTracker, vrchat_args

MON, FRI, SAT, SUN = (datetime(2026, 12, d, 12, 0) for d in (21, 25, 26, 27))   # 21 декабря 2026: понедельник


class DaysTests(unittest.TestCase):
    def test_parse_forms(self):
        self.assertEqual(a.parse_days("пн-пт"), {0, 1, 2, 3, 4})
        self.assertEqual(a.parse_days("сб,вс"), {5, 6})
        self.assertEqual(a.parse_days("1-5"), {0, 1, 2, 3, 4})
        self.assertEqual(a.parse_days("mon-fri"), {0, 1, 2, 3, 4})
        self.assertEqual(a.parse_days("сб,нд"), {5, 6})                     # украинское «нд» = воскресенье
        self.assertEqual(a.parse_days("ПН; Ср  пт"), {0, 2, 4})
        self.assertEqual(a.parse_days("сб-пн"), {5, 6, 0})                  # диапазон через воскресенье
        self.assertEqual(a.parse_days(""), set(range(7)))
        self.assertEqual(a.parse_days(None), set(range(7)))

    def test_parse_invalid(self):
        for bad in ("xyz", "8", "0", "пн-пт-сб", "пн-", "1-9"):
            self.assertIsNone(a.parse_days(bad), bad)

    def test_canonical(self):
        self.assertEqual(a.canonical_days("пн-пт"), "1-5")
        self.assertEqual(a.canonical_days("сб,вс"), "6,7")
        self.assertEqual(a.canonical_days("пн,ср,пт"), "1,3,5")
        self.assertEqual(a.canonical_days("пн-вс"), "")                     # все дни = без ограничения
        self.assertEqual(a.canonical_days(""), "")
        self.assertIsNone(a.canonical_days("совсем не дни"))
        self.assertEqual(a.canonical_days(a.canonical_days("сб-пн")), a.canonical_days("сб-пн"))   # устойчиво к повтору

    def test_label(self):
        names = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
        self.assertEqual(a.days_label("1-5", names, "каждый день"), "Пн–Пт")
        self.assertEqual(a.days_label("6,7", names, "каждый день"), "Сб, Вс")
        self.assertEqual(a.days_label("", names, "каждый день"), "каждый день")

    def test_night_range_belongs_to_the_evening_day(self):
        night = a.parse_range("22:00-06:00")
        fri_only = {4}
        self.assertTrue(a.day_allowed(fri_only, 4, 23 * 60, night))         # пятница, 23:00
        self.assertTrue(a.day_allowed(fri_only, 5, 2 * 60, night))          # суббота, 02:00: ещё «пятничная» ночь
        self.assertFalse(a.day_allowed(fri_only, 5, 23 * 60, night))        # суббота, 23:00: уже другая ночь
        self.assertFalse(a.day_allowed(fri_only, 4, 2 * 60, night))         # пятница, 02:00: это ночь четверга
        self.assertTrue(a.day_allowed(fri_only, 4, 12 * 60))                # обычный промежуток: день как есть

    def test_clean_rules_normalizes_days_and_drops_bad(self):
        rules = [{"kind": "exe", "value": "obs64", "profile": "P", "days": "пн-пт"},
                 {"kind": "exe", "value": "x.exe", "profile": "P", "days": "абракадабра"},
                 {"kind": "exe", "value": "y.exe", "profile": "P"}]
        cleaned = a.clean_rules(rules)
        self.assertEqual([(r["value"], r["days"]) for r in cleaned], [("obs64.exe", "1-5"), ("y.exe", "")])

    def test_match_respects_days(self):
        rules = [{"kind": "exe", "value": "game.exe", "profile": "Работа", "days": "1-5"}]
        profiles = {"Работа": {}}
        self.assertEqual(a.match_rule(rules, MON, {"game.exe"}, profiles), "Работа")
        self.assertIsNone(a.match_rule(rules, SAT, {"game.exe"}, profiles))
        self.assertIsNone(a.match_rule(rules, MON, set(), profiles))

    def test_time_rule_with_days(self):
        rules = [{"kind": "time", "value": "09:00-18:00", "profile": "Работа", "days": "пн-пт"}]
        self.assertEqual(a.match_rule(rules, FRI, set(), {"Работа": {}}), "Работа")
        self.assertIsNone(a.match_rule(rules, SUN, set(), {"Работа": {}}))


class HideRuleTests(unittest.TestCase):
    def test_hide_needs_no_profile(self):
        rules = [{"kind": "exe", "value": "obs64.exe", "profile": a.HIDE, "days": ""}]
        self.assertEqual(a.match_rule(rules, MON, {"obs64.exe"}, {}), a.HIDE)
        self.assertIsNone(a.match_rule(rules, MON, set(), {}))

    def test_hide_survives_cleaning_and_order_matters(self):
        rules = [{"kind": "exe", "value": "obs64.exe", "profile": a.HIDE},
                 {"kind": "exe", "value": "obs64.exe", "profile": "Стрим"}]
        self.assertEqual(a.clean_rules(rules)[0]["profile"], a.HIDE)
        self.assertEqual(a.match_rule(rules, MON, {"obs64.exe"}, {"Стрим": {}}), a.HIDE)       # первое правило главнее

    def test_hide_with_days(self):
        rules = [{"kind": "time", "value": "09:00-18:00", "profile": a.HIDE, "days": "пн-пт"}]
        self.assertEqual(a.match_rule(rules, MON, set(), {}), a.HIDE)
        self.assertIsNone(a.match_rule(rules, SAT, set(), {}))

    def test_old_rules_without_days_still_work(self):
        rules = [{"kind": "exe", "value": "game.exe", "profile": "P"}]            # формат до 2.5
        self.assertEqual(a.match_rule(rules, SUN, {"game.exe"}, {"P": {}}), "P")


class OpenFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.tmp

    def tearDown(self):
        if self.old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old_appdata

    def make(self, name):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("{}")
        return path

    def test_is_profile_path(self):
        self.assertTrue(openfile.is_profile_path(self.make("Друг.hd2profile")))
        self.assertTrue(openfile.is_profile_path(self.make("old.JSON")))
        self.assertFalse(openfile.is_profile_path(self.make("note.txt")))
        self.assertFalse(openfile.is_profile_path(os.path.join(self.tmp, "нет.hd2profile")))
        self.assertFalse(openfile.is_profile_path(""))

    def test_find_arg_skips_flags_and_missing(self):
        good = self.make("p.hd2profile")
        self.assertEqual(openfile.find_profile_arg(["--minimized", "нет.hd2profile", good]), os.path.abspath(good))
        self.assertEqual(openfile.find_profile_arg(["--hidden"]), "")
        self.assertEqual(openfile.find_profile_arg(None), "")

    def test_inbox_roundtrip(self):
        path = self.make("p.hd2profile")
        self.assertEqual(openfile.take_request(), "")
        self.assertTrue(openfile.send_to_running(path))
        self.assertEqual(openfile.take_request(), os.path.abspath(path))
        self.assertEqual(openfile.take_request(), "")                           # ящик очищен

    def test_inbox_ignores_files_that_disappeared_or_are_not_profiles(self):
        openfile.send_to_running(os.path.join(self.tmp, "gone.hd2profile"))
        self.assertEqual(openfile.take_request(), "")
        openfile.send_to_running(self.make("evil.exe"))
        self.assertEqual(openfile.take_request(), "")

    def test_dropped_path_accepts_bytes_and_picks_first_profile(self):
        good = self.make("Друг.hd2profile")
        self.assertEqual(openfile.dropped_path([b"nothing.txt", good.encode("utf-8")]), os.path.abspath(good))
        self.assertEqual(openfile.dropped_path([good]), os.path.abspath(good))
        self.assertEqual(openfile.dropped_path([self.make("a.png")]), "")
        self.assertEqual(openfile.dropped_path(None), "")
        self.assertEqual(openfile.dropped_path([b"\xff\xfe\xfd"]), "")          # мусорные байты не роняют


class DpiTests(unittest.TestCase):
    @staticmethod
    def windll(ctx=None, per_monitor=None, system=None):
        def boom(*_a):
            raise OSError("нет такой функции")
        return types.SimpleNamespace(
            user32=types.SimpleNamespace(SetProcessDpiAwarenessContext=ctx or boom, SetProcessDPIAware=system or boom),
            shcore=types.SimpleNamespace(SetProcessDpiAwareness=per_monitor or boom))

    def test_prefers_newest_method(self):
        self.assertEqual(dpi.enable_dpi_awareness(self.windll(ctx=lambda c: 1, per_monitor=lambda m: 0)), "per-monitor-v2")

    def test_falls_back(self):
        self.assertEqual(dpi.enable_dpi_awareness(self.windll(per_monitor=lambda m: 0)), "per-monitor")
        self.assertEqual(dpi.enable_dpi_awareness(self.windll(per_monitor=lambda m: 5, system=lambda: 1)), "system")
        self.assertEqual(dpi.enable_dpi_awareness(self.windll()), "none")

    def test_not_windows(self):
        class NoWindll:
            pass
        old = getattr(dpi.ctypes, "windll", None)
        try:
            if old is not None:
                del dpi.ctypes.windll
            self.assertEqual(dpi.enable_dpi_awareness(), "none")
        finally:
            if old is not None:
                dpi.ctypes.windll = old

    def test_screen_limits_have_floor(self):
        tiny = types.SimpleNamespace(winfo_screenwidth=lambda: 200, winfo_screenheight=lambda: 100)
        self.assertEqual(dpi.screen_limits(tiny), (320, 240))
        hd = types.SimpleNamespace(winfo_screenwidth=lambda: 1366, winfo_screenheight=lambda: 768)
        self.assertEqual(dpi.screen_limits(hd), (1366 - dpi.SCREEN_MARGIN_W, 768 - dpi.SCREEN_MARGIN_H))


class FakeProc:
    def __init__(self, name, pid, exe="", created=1000.0):
        self.info = {"name": name, "exe": exe}
        self.pid, self._exe, self._created = pid, exe, created

    def exe(self):
        return self._exe

    def create_time(self):
        return self._created


class FocusedWindowTests(unittest.TestCase):
    def find(self, procs, **kw):
        real = games.psutil.process_iter
        games.psutil.process_iter = lambda attrs=None: iter(procs)
        try:
            hit = games.find_other_game({"unity.exe": "Unity"}, {}, False, False, **kw)
            return hit[0].pid if hit else None
        finally:
            games.psutil.process_iter = real

    def procs(self):
        return [FakeProc("Unity.exe", 10), FakeProc("Unity.exe", 11), FakeProc("Unity.exe", 12), FakeProc("other.exe", 99)]

    def test_focused_window_wins(self):
        self.assertEqual(self.find(self.procs(), front_pid=11, prefer_pid=12), 11)

    def test_previous_choice_stays_when_focus_is_elsewhere(self):
        self.assertEqual(self.find(self.procs(), front_pid=99, prefer_pid=12), 12)

    def test_first_when_nothing_known(self):
        self.assertEqual(self.find(self.procs()), 10)
        self.assertEqual(self.find(self.procs(), front_pid=None, prefer_pid=555), 10)

    def test_guessed_games_use_same_rule(self):
        procs = [FakeProc("tool.exe", 1, r"C:\Games\steamapps\common\Tool\tool.exe", created=500.0),
                 FakeProc("tool.exe", 2, r"C:\Games\steamapps\common\Tool\tool.exe", created=900.0)]
        real = games.psutil.process_iter
        games.psutil.process_iter = lambda attrs=None: iter(procs)
        try:
            hit = games.find_other_game({}, {}, False, True, front_pid=2)
            self.assertEqual(hit[0].pid, 2)
            self.assertEqual(games.find_other_game({}, {}, False, True)[0].pid, 1)      # без фокуса: самый ранний
        finally:
            games.psutil.process_iter = real


class DurationTests(unittest.TestCase):
    def test_start_offset(self):
        yt = "https://www.youtube.com/watch?v=abc&t="
        self.assertEqual(media.start_offset(yt + "90"), 90)
        self.assertEqual(media.start_offset(yt + "1m30s"), 90)
        self.assertEqual(media.start_offset(yt + "1h2m3s"), 3723)
        self.assertEqual(media.start_offset("https://youtu.be/abc?start=120"), 120)
        self.assertEqual(media.start_offset("https://vimeo.com/1?t=90"), 0)              # только YouTube
        self.assertEqual(media.start_offset("https://www.youtube.com/watch?v=abc&t=xyz"), 0)
        self.assertEqual(media.start_offset("https://www.youtube.com/watch?v=abc"), 0)

    def test_duration_from_page(self):
        self.assertEqual(media.duration_from_page('..."lengthSeconds":"212","x":1'), 212)
        self.assertEqual(media.duration_from_page("<html>без длительности</html>"), 0)
        self.assertEqual(media.duration_from_page(None), 0)

    def resolver(self, seconds):
        r = media.MediaResolver(fetch=lambda e: {"title": "Клип"},
                                fetch_page=lambda u: '{"lengthSeconds":"%d"}' % seconds)
        return r

    def wait_for(self, r, url):
        for _ in range(50):
            if r.get(url).get("duration"):
                return
            time.sleep(0.05)

    def test_ends_with_the_video(self):
        url = "https://www.youtube.com/watch?v=abc"
        r = self.resolver(100)
        r.get(url)
        self.wait_for(r, url)
        snap = {"media_url": url, "media_ts": 1000}
        shown = media.media_for(snap, now=1050, res=r)
        self.assertEqual((shown["duration"], shown["started"], shown["title"]), (100, 1000, "Клип"))
        self.assertIsNotNone(media.media_for(snap, now=1000 + 100 + media.END_GRACE - 1, res=r))
        self.assertIsNone(media.media_for(snap, now=1000 + 100 + media.END_GRACE + 1, res=r))     # ролик закончился

    def test_start_offset_shortens_playback(self):
        url = "https://www.youtube.com/watch?v=abc&t=60"
        r = self.resolver(100)
        r.get(url)
        self.wait_for(r, url)
        snap = {"media_url": url, "media_ts": 1000}
        self.assertEqual(media.media_for(snap, now=1010, res=r)["started"], 940)        # прогресс с 60-й секунды
        self.assertIsNone(media.media_for(snap, now=1000 + 40 + media.END_GRACE + 1, res=r))

    def test_unknown_duration_uses_timer(self):
        r = media.MediaResolver(fetch=lambda e: {}, fetch_page=lambda u: "")
        snap = {"media_url": "https://vimeo.com/1", "media_ts": 1000}
        self.assertIsNotNone(media.media_for(snap, now=1000 + media.MAX_AGE - 1, res=r))
        self.assertIsNone(media.media_for(snap, now=1000 + media.MAX_AGE + 1, res=r))

    def test_livestream_zero_length_is_unknown(self):
        url = "https://www.youtube.com/watch?v=live"
        r = self.resolver(0)
        r.get(url)
        time.sleep(0.3)
        self.assertNotIn("duration", r.get(url))
        self.assertIsNotNone(media.media_for({"media_url": url, "media_ts": 1000}, now=1000 + 4000 - 3000, res=r))

    def test_page_failure_is_not_fatal(self):
        def boom(_):
            raise OSError("нет сети")
        r = media.MediaResolver(fetch=lambda e: {"title": "Т"}, fetch_page=boom)
        url = "https://youtu.be/abc"
        r.get(url)
        time.sleep(0.3)
        self.assertEqual(r.get(url)["title"], "Т")


W = "wrld_3448f7e4-79a7-4115-a44c-e6221174969f"


def vline(ts, text):
    return "%s Log        -  %s\n" % (ts, text)


class VideoLogTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.log = os.path.join(self.d, "output_log_2026-12-20_10-00-00.txt")
        self.t = VRChatTracker(self.d)

    def write(self, text):
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(text)

    def start(self):
        self.write(vline("2026.12.20 10:00:01", "[Behaviour] Joining %s:1" % W)
                   + vline("2026.12.20 10:00:02", "[Video Playback] Resolving URL 'https://youtu.be/abc'"))
        self.t.poll()

    def test_video_is_remembered_then_error_clears_it(self):
        self.start()
        self.assertEqual(self.t.snapshot()["media_url"], "https://youtu.be/abc")
        self.write(vline("2026.12.20 10:00:04", "[Video Playback] ERROR: Video failed to load"))
        self.t.poll()
        self.assertEqual(self.t.snapshot()["media_url"], "")

    def test_next_video_replaces_previous(self):
        self.start()
        self.write(vline("2026.12.20 10:05:00", "[Video Playback] Resolving URL 'https://youtu.be/second'"))
        self.t.poll()
        self.assertEqual(self.t.snapshot()["media_url"], "https://youtu.be/second")

    def test_unrelated_error_does_not_clear(self):
        self.start()
        self.write(vline("2026.12.20 10:00:04", "[Network] error: something else"))
        self.t.poll()
        self.assertEqual(self.t.snapshot()["media_url"], "https://youtu.be/abc")


class ProgressArgsTests(unittest.TestCase):
    CFG = {"vrc_name_status": True, "vrc_instance": True, "vrc_platform": False, "vrc_timer": True,
           "vrc_media": True, "vrc_media_progress": True, "vrc_large_image": ""}

    def snap(self, **extra):
        s = {"world_id": W, "instance_id": "1", "world_name": "Кинозал", "type": "Public", "number": "1",
             "region": "EU", "public": True, "players": 3, "since": 1700000000}
        s.update(extra)
        return s

    MEDIA = {"kind": "watch", "title": "Клип", "host": "youtube.com", "thumb": "", "author": "",
             "duration": 200, "started": 1700000500}

    def test_progress_bar_replaces_world_timer(self):
        args = vrchat_args(self.CFG, self.snap(media=self.MEDIA), 1)
        self.assertEqual((args["start"], args["end"]), (1700000500, 1700000700))
        self.assertEqual(args["activity_type"], "watching")

    def test_progress_off_keeps_world_time(self):
        args = vrchat_args(dict(self.CFG, vrc_media_progress=False), self.snap(media=self.MEDIA), 1)
        self.assertEqual(args["start"], 1700000000)
        self.assertNotIn("end", args)

    def test_no_progress_without_duration_or_media_toggle(self):
        no_dur = dict(self.MEDIA, duration=0)
        self.assertNotIn("end", vrchat_args(self.CFG, self.snap(media=no_dur), 1))
        self.assertNotIn("end", vrchat_args(dict(self.CFG, vrc_media=False), self.snap(media=self.MEDIA), 1))

    def test_private_world_never_shows_progress(self):
        s = self.snap(media=self.MEDIA, type="Invite", public=False, instance_id="1~private(usr_a)")
        self.assertNotIn("end", vrchat_args(self.CFG, s, 1))


if __name__ == "__main__":
    unittest.main()


class InboxTests(unittest.TestCase):
    """Почтовый ящик между двумя запусками программы (после замечаний рецензента: гонки, старьё, порядок)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.tmp

    def tearDown(self):
        if self.old is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old

    def profile(self, name):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("{}")
        return path

    def test_requests_are_separate_files_taken_in_order(self):
        first, second = self.profile("a.hd2profile"), self.profile("b.hd2profile")
        openfile.send_to_running(first)
        openfile.send_to_running(second)
        self.assertEqual(len(os.listdir(openfile.inbox_dir())), 2)           # второй запуск не затёр первый
        self.assertEqual(openfile.take_request(), os.path.abspath(first))
        self.assertEqual(openfile.take_request(), os.path.abspath(second))
        self.assertEqual(openfile.take_request(), "")

    def test_stale_requests_are_dropped(self):
        openfile.send_to_running(self.profile("old.hd2profile"))
        for name in os.listdir(openfile.inbox_dir()):
            full = os.path.join(openfile.inbox_dir(), name)
            old = time.time() - openfile.REQUEST_MAX_AGE - 5
            os.utime(full, (old, old))
        self.assertEqual(openfile.take_request(), "")
        self.assertEqual(os.listdir(openfile.inbox_dir()), [])               # забытый запрос убран

    def test_clear_inbox_at_startup(self):
        openfile.send_to_running(self.profile("x.hd2profile"))
        openfile.send_show_request()
        openfile.clear_inbox()
        self.assertEqual(os.listdir(openfile.inbox_dir()), [])
        self.assertEqual(openfile.take_request(), "")
        self.assertFalse(openfile.take_show_request())

    def test_show_request(self):
        self.assertFalse(openfile.take_show_request())
        openfile.send_show_request()
        openfile.send_show_request()
        self.assertTrue(openfile.take_show_request())
        self.assertFalse(openfile.take_show_request())

    def test_unreadable_config_folder_does_not_raise(self):
        blocker = os.path.join(self.tmp, "blocker")
        with open(blocker, "w") as f:
            f.write("файл вместо папки")
        os.environ["APPDATA"] = blocker                                      # makedirs внутри файла невозможен
        self.assertEqual(openfile.take_request(), "")
        self.assertFalse(openfile.take_show_request())
        self.assertFalse(openfile.send_show_request())
        openfile.clear_inbox()


class FakeWinreg:
    """Крошечная замена winreg: словарь «ключ -> значение по умолчанию», достаточно для связи с файлами."""
    HKEY_CURRENT_USER = "HKCU"
    REG_SZ = 1
    KEY_SET_VALUE = 2

    def __init__(self):
        self.keys = {}
        self.extra_subkeys = set()          # то, что дописал проводник и что мешает удалить ключ

    class _Key:
        def __init__(self, reg, path):
            self.reg, self.path = reg, path

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def CreateKey(self, root, path):
        self.keys.setdefault(path, "")
        return self._Key(self, path)

    def OpenKey(self, root, path, reserved=0, access=0):
        if path not in self.keys:
            raise FileNotFoundError(path)
        return self._Key(self, path)

    def SetValue(self, key, sub, typ, value):
        self.keys[key.path] = value

    def QueryValue(self, key, sub):
        return self.keys[key.path]

    def DeleteValue(self, key, name):
        if self.keys.get(key.path, "") == "":
            raise FileNotFoundError(name)
        self.keys[key.path] = ""

    def DeleteKey(self, root, path):
        if path not in self.keys:
            raise FileNotFoundError(path)
        if any(p.startswith(path + "\\") for p in list(self.keys) + list(self.extra_subkeys) if p != path):
            raise PermissionError(path)                                    # у ключа есть подключи
        del self.keys[path]


class AssociationTests(unittest.TestCase):
    def setUp(self):
        self.reg = FakeWinreg()
        self.real_classes_key = openfile._classes_key
        openfile._classes_key = lambda: (self.reg, r"Software\Classes")
        self.real_notify = openfile._notify_shell
        openfile._notify_shell = lambda: None
        self.real_cmd = openfile.association_command
        self.cmd = ['"C:\\Apps\\hd2_rpc.exe" "%1"']
        openfile.association_command = lambda: self.cmd[0]
        self.real_frozen = getattr(openfile.sys, "frozen", None)
        openfile.sys.frozen = True

    def tearDown(self):
        openfile._classes_key, openfile._notify_shell, openfile.association_command = \
            self.real_classes_key, self.real_notify, self.real_cmd
        if self.real_frozen is None:
            del openfile.sys.frozen
        else:
            openfile.sys.frozen = self.real_frozen

    def test_register_and_unregister(self):
        self.assertFalse(openfile.is_associated())
        openfile.register_association()
        self.assertTrue(openfile.is_associated())
        openfile.unregister_association()
        self.assertFalse(openfile.is_associated())

    def test_unregister_works_even_if_explorer_added_subkeys(self):
        openfile.register_association()
        self.reg.extra_subkeys.add(r"Software\Classes" + "\\" + openfile.PROFILE_EXT + r"\OpenWithProgids")
        openfile.unregister_association()
        self.assertFalse(openfile.is_associated())                        # кнопка не должна остаться «включённой»

    def test_refresh_follows_a_moved_program(self):
        openfile.register_association()
        self.assertFalse(openfile.refresh_association())                  # ничего не изменилось
        self.cmd[0] = '"D:\\Moved\\hd2_rpc.exe" "%1"'
        self.assertTrue(openfile.refresh_association())
        key = r"Software\Classes" + "\\" + openfile.PROG_ID + r"\shell\open\command"
        self.assertEqual(self.reg.keys[key], self.cmd[0])

    def test_refresh_does_nothing_when_not_enabled_or_not_frozen(self):
        self.assertFalse(openfile.refresh_association())
        self.assertFalse(openfile.is_associated())
        openfile.register_association()
        self.cmd[0] = "другая команда"
        openfile.sys.frozen = False
        self.assertFalse(openfile.refresh_association())                  # запуск из исходников связь не трогает


class ConfigRobustnessTests(unittest.TestCase):
    def setUp(self):
        from hd2rpc import config
        self.C = config
        self.tmp = tempfile.mkdtemp()
        self.old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.tmp

    def tearDown(self):
        if self.old is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old

    def write_raw(self, data: bytes):
        with open(self.C.config_path(), "wb") as f:
            f.write(data)

    def test_bom_file_is_read(self):
        self.write_raw(b"\xef\xbb\xbf" + '{"details": "из блокнота", "schema": 2}'.encode("utf-8"))
        self.assertEqual(self.C.load_config()["details"], "из блокнота")

    def test_corrupt_file_is_set_aside_not_overwritten(self):
        self.write_raw("{ это не json".encode("utf-8"))
        cfg = self.C.load_config()
        self.assertEqual(cfg["details"], self.C.DEFAULTS["details"])
        self.assertTrue(os.path.exists(self.C.config_path() + ".bad"))
        self.assertFalse(os.path.exists(self.C.config_path()))
        self.C.save_config(cfg)                                            # новое сохранение не стирает спасённое
        self.assertTrue(os.path.exists(self.C.config_path() + ".bad"))

    def test_not_an_object_is_set_aside(self):
        self.write_raw(b"[1, 2, 3]")
        self.C.load_config()
        self.assertTrue(os.path.exists(self.C.config_path() + ".bad"))

    def test_infinite_schema_does_not_crash_startup(self):
        self.write_raw('{"schema": Infinity, "details": "жив"}'.encode("utf-8"))
        self.assertEqual(self.C.load_config()["details"], "жив")

    def test_newer_schema_is_not_downgraded(self):
        self.write_raw('{"schema": 99, "details": "от будущей версии"}'.encode("utf-8"))
        cfg = self.C.load_config()
        self.assertEqual(cfg["schema"], 99)
        self.C.save_config(cfg)
        self.assertEqual(self.C.load_config()["schema"], 99)

    def test_missing_file_gives_defaults(self):
        cfg = self.C.load_config()
        self.assertEqual(cfg["schema"], self.C.SCHEMA_VERSION)
        self.assertFalse(os.path.exists(self.C.config_path() + ".bad"))


class CrashWriteTests(unittest.TestCase):
    def test_lone_surrogates_do_not_lose_the_record(self):
        from hd2rpc import crash
        tmp = tempfile.mkdtemp()
        old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            self.assertTrue(crash.write_crash("ошибка с файлом \udcff.txt"))
            self.assertIn("ошибка с файлом", crash.read_crash())
        finally:
            if old is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old


class WorkerSupervisorTests(unittest.TestCase):
    def make(self, behaviours):
        from hd2rpc import crash, worker
        crash.reset_for_tests()
        events = []
        w = worker.Worker(lambda: {}, events.append)
        calls = []

        def fake_run_once():
            calls.append(1)
            action = behaviours[min(len(calls) - 1, len(behaviours) - 1)]
            if action == "boom":
                raise RuntimeError("сбой в рабочем потоке")
        w._run_once = fake_run_once
        w.stop_event.wait = lambda timeout=None: False          # не ждём реальные секунды
        return w, calls, events

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.tmp

    def tearDown(self):
        if self.old is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old

    def test_restarts_after_a_crash_and_stops_when_it_finishes(self):
        w, calls, events = self.make(["boom", "boom", "ok"])
        w.run()
        self.assertEqual(len(calls), 3)
        from hd2rpc import crash
        self.assertIn("сбой в рабочем потоке", crash.read_crash())

    def test_gives_up_after_repeated_crashes(self):
        from hd2rpc import worker
        w, calls, events = self.make(["boom"])
        w.run()
        self.assertEqual(len(calls), worker.MAX_RESTARTS + 1)
        self.assertTrue(any(e[0] == "status" for e in events))

    def test_normal_stop_does_not_restart(self):
        w, calls, events = self.make(["ok"])
        w.run()
        self.assertEqual(len(calls), 1)
