"""Защита от возвращения тормозов."""
import sys
import unittest
from unittest import mock

from hd2rpc import vrchat
from hd2rpc.ui_lifecycle import LifecycleMixin


class SpeedTest(unittest.TestCase):
    def test_dates_are_parsed_only_for_useful_log_lines(self):
        tracker = vrchat.VRChatTracker("nowhere")
        with mock.patch.object(vrchat.time, "strptime", side_effect=AssertionError("лишний разбор даты")):
            tracker.feed("2026.12.26 12:00:00 Log        -  [API] something")
            tracker.feed("2026.12.26 12:00:00 Log        -  [Behaviour] OnPlayerJoined Bob (usr_1)")
        self.assertEqual(tracker.players, {"usr_1"})

    def test_window_is_never_left_transparent(self):
        app = LifecycleMixin()
        app.root = mock.Mock()
        app.root.state.return_value = "withdrawn"
        app.root.update.side_effect = RuntimeError("отрисовка не удалась")
        with mock.patch.object(sys, "platform", "win32"), self.assertRaises(RuntimeError):
            app.show()
        self.assertEqual(app.root.attributes.call_args_list[-1].args, ("-alpha", 1.0))


if __name__ == "__main__":
    unittest.main()
