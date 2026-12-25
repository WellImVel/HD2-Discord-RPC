import time
import unittest

import _path  # noqa: F401
from hd2rpc import media
from hd2rpc.presence import rpc_kwargs
from hd2rpc.vrchat import VRChatTracker, vrchat_args

SNAP = {"world_id": "wrld_1", "instance_id": "1~region(eu)", "world_name": "The Black Cat", "type": "Public",
        "number": "1", "region": "EU", "public": True, "players": 3, "since": 1000}
CFG = {"vrc_media": True, "vrc_instance": True, "vrc_platform": False, "vrc_name_status": False, "vrc_timer": True}


class MediaTests(unittest.TestCase):
    def test_usable(self):
        self.assertTrue(media.usable_url("https://www.youtube.com/watch?v=abc"))
        self.assertFalse(media.usable_url("rtspt://x/y"))
        self.assertFalse(media.usable_url("https://rr1---sn.googlevideo.com/videoplayback?x=1"))
        self.assertFalse(media.usable_url(""))

    def test_kind_and_basic(self):
        self.assertEqual(media.kind_of("https://music.youtube.com/watch?v=1"), "listen")
        self.assertEqual(media.kind_of("https://radio.example.org/live.mp3"), "listen")
        self.assertEqual(media.kind_of("https://www.youtube.com/watch?v=1"), "watch")
        self.assertEqual(media.basic_info("https://www.twitch.tv/somebody")["title"], "Twitch: somebody")
        self.assertEqual(media.basic_info("https://cdn.example.com/a/My%20Clip.mp4?token=SECRET")["title"], "My Clip.mp4")
        self.assertEqual(media.basic_info("https://vimeo.com/123")["title"], "vimeo.com")
        self.assertNotIn("SECRET", str(media.basic_info("https://cdn.example.com/a/b.mp4?token=SECRET")))

    def test_oembed_hosts(self):
        self.assertIn("youtube.com/oembed", media.oembed_url("https://youtu.be/abc"))
        self.assertIn("soundcloud.com/oembed", media.oembed_url("https://soundcloud.com/a/b"))
        self.assertIsNone(media.oembed_url("https://vimeo.com/1"))

    def test_resolver_async_and_cache(self):
        calls = []

        def fake(endpoint):
            calls.append(endpoint)
            return {"title": "Песня", "author_name": "Автор", "thumbnail_url": "https://i.ytimg.com/x.jpg"}

        r = media.MediaResolver(fetch=fake, fetch_page=lambda u: "")
        url = "https://www.youtube.com/watch?v=abc"
        first = r.get(url)
        self.assertEqual(first["title"], "youtube.com")             # пока ответа нет: имя сайта
        for _ in range(50):
            time.sleep(0.02)
            if r.get(url)["title"] == "Песня":
                break
        got = r.get(url)
        self.assertEqual((got["title"], got["author"], got["thumb"]), ("Песня", "Автор", "https://i.ytimg.com/x.jpg"))
        self.assertEqual(len(calls), 1)                             # один запрос на ссылку

    def test_resolver_failure_and_bad_thumb(self):
        def boom(_):
            raise OSError("нет сети")
        r = media.MediaResolver(fetch=boom, fetch_page=lambda u: "")
        url = "https://youtu.be/q"
        r.get(url)
        time.sleep(0.1)
        self.assertEqual(r.get(url)["title"], "youtu.be")
        r2 = media.MediaResolver(fetch=lambda e: {"title": "T", "thumbnail_url": "http://insecure/x.jpg"}, fetch_page=lambda u: "")
        r2.get(url)
        time.sleep(0.1)
        self.assertEqual(r2.get(url)["thumb"], "")

    def test_media_for_expires(self):
        r = media.MediaResolver(fetch=lambda e: {}, fetch_page=lambda u: "")
        snap = {"media_url": "https://vimeo.com/1", "media_ts": 1000}
        self.assertEqual(media.media_for(snap, now=1000 + 60, res=r)["title"], "vimeo.com")
        self.assertIsNone(media.media_for(snap, now=1000 + media.MAX_AGE + 1, res=r))
        self.assertIsNone(media.media_for({"media_url": ""}, res=r))
        self.assertIsNone(media.media_for(None, res=r))


class TrackerAndArgsTests(unittest.TestCase):
    def feed(self, lines):
        t = VRChatTracker(log_dir="/nonexistent")
        for ln in lines:
            t.feed(ln)
        return t

    JOIN = ["2026.12.20 20:00:00 Log        -  [Behaviour] Joining wrld_aaaa1111-2222-3333-4444-555566667777:12345~region(eu)",
            "2026.12.20 20:00:01 Log        -  [Behaviour] Joining or Creating Room: The Black Cat"]

    def test_video_lines(self):
        t = self.feed(self.JOIN + [
            "2026.12.20 20:05:00 Log        -  [Video Playback] Attempting to resolve URL 'https://www.youtube.com/watch?v=abc'"])
        snap = t.snapshot()
        self.assertEqual(snap["media_url"], "https://www.youtube.com/watch?v=abc")
        self.assertTrue(snap["media_ts"])
        t.feed("2026.12.20 20:06:00 Log        -  [Video Playback] Resolving URL 'https://rr3.googlevideo.com/videoplayback?x'")
        self.assertEqual(t.snapshot()["media_url"], "https://www.youtube.com/watch?v=abc")   # готовый поток пропускаем
        t.feed("2026.12.20 20:07:00 Log        -  [Video Playback] Resolving URL 'https://vimeo.com/5'")
        self.assertEqual(t.snapshot()["media_url"], "https://vimeo.com/5")

    def test_new_world_clears_video(self):
        t = self.feed(self.JOIN + ["2026.12.20 20:05:00 Log        -  [Video Playback] Resolving URL 'https://vimeo.com/5'"])
        t.feed("2026.12.20 20:30:00 Log        -  [Behaviour] Joining wrld_bbbb1111-2222-3333-4444-555566667777:1")
        self.assertEqual(t.snapshot()["media_url"], "")

    def test_video_before_world_ignored(self):
        t = self.feed(["2026.12.20 19:00:00 Log        -  [Video Playback] Resolving URL 'https://vimeo.com/5'"])
        self.assertIsNone(t.snapshot())

    def test_args_watching(self):
        snap = dict(SNAP, media={"kind": "watch", "title": "Видео", "author": "Канал",
                                 "thumb": "https://i.ytimg.com/x.jpg", "host": "youtube.com"})
        a = vrchat_args(CFG, snap, 5, "https://steam/cover.jpg")
        self.assertEqual(a["activity_type"], "watching")
        self.assertEqual(a["details"], "Видео")
        self.assertTrue(a["state"].startswith("The Black Cat · Public #1"))
        self.assertEqual(a["large_image"], "https://i.ytimg.com/x.jpg")
        self.assertEqual(a["small_image"], "https://steam/cover.jpg")
        self.assertEqual(a["large_text"], "Видео — Канал")

    def test_args_listening_and_off(self):
        snap = dict(SNAP, media={"kind": "listen", "title": "radio.example.org", "author": "", "thumb": "", "host": "radio.example.org"})
        self.assertEqual(vrchat_args(CFG, snap, 5)["activity_type"], "listening")
        self.assertNotIn("activity_type", vrchat_args(dict(CFG, vrc_media=False), snap, 5))
        self.assertEqual(vrchat_args(CFG, SNAP, 5)["details"], "The Black Cat")

    def test_private_never_shows_media(self):
        snap = dict(SNAP, type="Invite", media={"kind": "watch", "title": "Секрет", "author": "", "thumb": "", "host": "x"})
        a = vrchat_args(CFG, snap, 5)
        self.assertNotIn("activity_type", a)
        self.assertNotIn("Секрет", str(a))
        self.assertIn("Секрет", str(vrchat_args(dict(CFG, vrc_private_details=True), snap, 5)))

    def test_rpc_kwargs(self):
        kw = rpc_kwargs({"details": "x", "activity_type": "watching"})
        try:
            from pypresence import ActivityType
        except ImportError:
            self.skipTest("нет pypresence")
        self.assertEqual(kw["activity_type"], ActivityType.WATCHING)
        self.assertNotIn("activity_type", rpc_kwargs({"details": "x"}))


if __name__ == "__main__":
    unittest.main()
