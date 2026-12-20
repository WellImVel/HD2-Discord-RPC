import os
import tempfile
import time
import unittest

import _path  # noqa: F401
from hd2rpc import vrchat
from hd2rpc.vrchat import VRChatTracker, parse_instance, vrchat_args

W = "wrld_3448f7e4-79a7-4115-a44c-e6221174969f"
CFG = {"vrc_name_status": True, "vrc_instance": True, "vrc_platform": True, "vrc_private_details": False,
       "vrc_join_button": True, "vrc_timer": True, "vrc_large_image": ""}


def line(ts, text):
    return "%s Log        -  %s\n" % (ts, text)


class InstanceTests(unittest.TestCase):
    def test_types(self):
        cases = {
            "12345": "Public",
            "12345~region(eu)": "Public",
            "12345~hidden(usr_a)~region(us)": "Friends+",
            "12345~friends(usr_a)~region(jp)": "Friends",
            "12345~private(usr_a)~region(eu)": "Invite",
            "12345~private(usr_a)~canRequestInvite~region(eu)": "Invite+",
            "12345~group(grp_a)~groupAccessType(public)~region(eu)": "Group Public",
            "12345~group(grp_a)~groupAccessType(plus)~region(eu)": "Group+",
            "12345~group(grp_a)~groupAccessType(members)~region(eu)": "Group",
        }
        for inst, kind in cases.items():
            self.assertEqual(parse_instance(inst)["type"], kind, inst)
        p = parse_instance("36107~hidden(usr_x)~region(eu)")
        self.assertEqual((p["number"], p["region"], p["public"]), ("36107", "EU", False))
        self.assertEqual(parse_instance("1")["region"], "US")


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.log = os.path.join(self.d, "output_log_2026-12-20_10-00-00.txt")
        self.t = VRChatTracker(self.d)

    def write(self, text, mode="a"):
        with open(self.log, mode, encoding="utf-8") as f:
            f.write(text)

    def test_no_logs(self):
        self.t.poll()
        self.assertIsNone(self.t.snapshot())

    def test_world_players_and_leave(self):
        self.write(line("2026.12.20 10:00:01", "[Behaviour] Joining %s:36107~hidden(usr_x)~region(eu)" % W)
                   + line("2026.12.20 10:00:01", "[Behaviour] Joining or Creating Room: The Black Cat")
                   + line("2026.12.20 10:00:02", "[Behaviour] Entering Room: The Black Cat")
                   + line("2026.12.20 10:00:03", "[Behaviour] OnPlayerJoined Me (usr_aaaa-1)")
                   + line("2026.12.20 10:00:05", "[Behaviour] OnPlayerJoined Bob (Cool) (usr_bbbb-2)")
                   + line("2026.12.20 10:00:06", "[Behaviour] OnPlayerJoined Guest"))
        self.t.poll()
        s = self.t.snapshot()
        self.assertEqual((s["world_name"], s["type"], s["number"], s["players"], s["public"]),
                         ("The Black Cat", "Friends+", "36107", 3, False))
        self.assertEqual(s["since"], int(time.mktime(time.strptime("2026.12.20 10:00:01", "%Y.%m.%d %H:%M:%S"))))
        self.write(line("2026.12.20 10:01:00", "[Behaviour] OnPlayerLeft Bob (Cool) (usr_bbbb-2)"))
        self.t.poll()
        self.assertEqual(self.t.snapshot()["players"], 2)
        self.write(line("2026.12.20 10:02:00", "[Behaviour] OnPlayerLeftRoom"))
        self.t.poll()
        self.assertIsNone(self.t.snapshot())                       # вышли из мира: между мирами

    def test_name_before_joining_same_second(self):
        self.write(line("2026.12.20 10:00:01", "[Behaviour] Entering Room: Early Name")
                   + line("2026.12.20 10:00:01", "[Behaviour] Joining %s:1" % W))
        self.t.poll()
        self.assertEqual(self.t.snapshot()["world_name"], "Early Name")

    def test_incremental_and_partial_line(self):
        self.write(line("2026.12.20 10:00:01", "[Behaviour] Joining %s:1" % W)[:-10])   # строка оборвана
        self.t.poll()
        self.assertIsNone(self.t.snapshot())
        self.write(line("2026.12.20 10:00:01", "[Behaviour] Joining %s:1" % W)[-10:])
        self.t.poll()
        self.assertIsNotNone(self.t.snapshot())
        self.write(line("2026.12.20 10:00:02", "[Behaviour] Joining or Creating Room: Later"))
        self.t.poll()
        self.assertEqual(self.t.snapshot()["world_name"], "Later")

    def test_new_log_file_resets(self):
        self.write(line("2026.12.20 10:00:01", "[Behaviour] Joining %s:1" % W))
        self.t.poll()
        self.assertIsNotNone(self.t.snapshot())
        new = os.path.join(self.d, "output_log_2026-12-20_12-00-00.txt")
        open(new, "w").write("2026.12.20 12:00:00 Log        -  nothing yet\n")
        os.utime(new, (time.time() + 50, time.time() + 50))
        self.t.poll()
        self.assertIsNone(self.t.snapshot())                       # VRChat перезапустили

    def test_old_line_formats_and_junk(self):
        self.write("garbage without brackets\n\xff\xfe broken\n".encode("latin-1").decode("latin-1")
                   + line("2022.12.15 22:29:39", "[RoomManager] Joining %s:36107~hidden(usr_x)" % W)
                   + line("2022.12.15 22:29:50", "[NetworkManager] OnPlayerJoined yukatayu"))
        self.t.poll()
        self.assertEqual(self.t.snapshot()["players"], 1)


class ArgsTests(unittest.TestCase):
    def snap(self, kind_inst="12345~region(eu)", name="The Black Cat", players=5):
        i = parse_instance(kind_inst)
        return {"world_id": W, "instance_id": kind_inst, "world_name": name, "type": i["type"],
                "number": i["number"], "region": i["region"], "public": i["public"], "players": players,
                "since": 1700000000}

    def test_public(self):
        a = vrchat_args(CFG, self.snap(), 1, "https://cdn/x.jpg", "VR")
        self.assertEqual(a["name"], "The Black Cat")
        self.assertEqual(a["details"], "The Black Cat")
        self.assertTrue(a["state"].startswith("Public #12345 (EU) · "), a["state"])
        self.assertTrue(a["state"].endswith(" · VR"), a["state"])
        self.assertEqual(a["large_image"], "https://cdn/x.jpg")
        self.assertEqual(a["start"], 1700000000)
        self.assertEqual(a["buttons"][0]["url"],
                         "https://vrchat.com/home/launch?worldId=%s&instanceId=12345~region(eu)" % W)
        self.assertLessEqual(len(a["buttons"][0]["label"]), 32)

    def test_private_hidden_by_default(self):
        s = self.snap("12345~private(usr_a)~region(eu)")
        a = vrchat_args(CFG, s, 1)
        self.assertEqual(a["name"], "VRChat")
        self.assertNotIn("Black Cat", str(a))
        self.assertNotIn("12345", str(a))
        self.assertNotIn("buttons", a)
        shown = vrchat_args(dict(CFG, vrc_private_details=True), s, 1)
        self.assertEqual(shown["details"], "The Black Cat")

    def test_friends_world_visible_but_no_join(self):
        a = vrchat_args(CFG, self.snap("12345~friends(usr_a)~region(eu)"), 1)
        self.assertEqual(a["details"], "The Black Cat")
        self.assertNotIn("buttons", a)

    def test_switches(self):
        cfg = dict(CFG, vrc_name_status=False, vrc_instance=False, vrc_platform=False,
                   vrc_join_button=False, vrc_timer=False, vrc_large_image="mykey")
        a = vrchat_args(cfg, self.snap(), 1, "https://cdn/x.jpg", "VR")
        self.assertEqual(a["name"], "VRChat")
        self.assertNotIn("state", a)
        self.assertNotIn("buttons", a)
        self.assertNotIn("start", a)
        self.assertEqual(a["large_image"], "mykey")

    def test_between_worlds(self):
        a = vrchat_args(CFG, None, 123)
        self.assertEqual(a["name"], "VRChat")
        self.assertEqual(a["start"], 123)
        self.assertNotIn("buttons", a)


if __name__ == "__main__":
    unittest.main()
