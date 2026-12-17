import unittest

import _path  # noqa: F401
from hd2rpc.config import DEFAULTS
from hd2rpc.presence import presence_args, render_template


def cfg(**kw):
    c = dict(DEFAULTS)
    c.update(place_auto=True, state_ship="Aboard", state_mission="On a mission",
             show_buttons=True, b1_label="Server", b1_url="https://example.com/s",
             b2_label="Site", b2_url="https://example.com", mission_counter=False,
             show_timer=False, party_enabled=False)
    c.update(kw)
    return c


class PresenceTests(unittest.TestCase):
    def test_place_text(self):
        self.assertEqual(presence_args(cfg(), "", 0, {"place": "ship"})["state"], "Aboard")
        self.assertEqual(presence_args(cfg(), "", 0, {"place": "mission"})["state"], "On a mission")

    def test_place_off(self):
        a = presence_args(cfg(place_auto=False, state="Plain"), "", 0, {"place": "ship"})
        self.assertEqual(a["state"], "Plain")

    def test_small_icon_per_place(self):
        c = cfg(small_image="base", small_image_mission="skull")
        self.assertEqual(presence_args(c, "", 0, {"place": "mission"})["small_image"], "skull")
        self.assertEqual(presence_args(c, "", 0, {"place": "ship"})["small_image"], "base")

    def test_buttons_per_place(self):
        c = cfg(b1_on_mission=False)
        self.assertEqual(len(presence_args(c, "", 0, {"place": "ship"})["buttons"]), 2)
        self.assertEqual([b["label"] for b in presence_args(c, "", 0, {"place": "mission"})["buttons"]], ["Site"])
        c = cfg(b1_on_mission=False, b2_on_mission=False)
        self.assertNotIn("buttons", presence_args(c, "", 0, {"place": "mission"}))

    def test_mission_counter(self):
        c = cfg(mission_counter=True, mission_counter_text="Missions: {n}")
        self.assertEqual(presence_args(c, "", 0, {"place": "ship", "missions": 3})["state"], "Aboard \u00b7 Missions: 3")
        self.assertEqual(presence_args(c, "", 0, {"place": "ship", "missions": 0})["state"], "Aboard")

    def test_timer_and_party(self):
        a = presence_args(cfg(show_timer=True, party_enabled=True, party_current=2, party_max=4), "", 123)
        self.assertEqual(a["start"], 123)
        self.assertEqual(a["party_size"], [2, 4])

    def test_button_label_limit(self):
        a = presence_args(cfg(b1_label="x" * 50), "", 0)
        self.assertEqual(len(a["buttons"][0]["label"]), 32)

    def test_old_placeholders_vanish(self):
        self.assertEqual(render_template("On a mission[ \u00b7 {planet}]", {}), "On a mission")


if __name__ == "__main__":
    unittest.main()
