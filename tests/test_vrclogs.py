import os
import tempfile
import unittest

import _path  # noqa: F401
from hd2rpc.vrchat import VRChatTracker

LINES = ("2026.12.25 19:00:00 Log        -  [Behaviour] Entering Room: Мир\n"
         "2026.12.25 19:00:00 Log        -  [Behaviour] Joining wrld_3448f7e4-79a7-4115-a44c-e6221174969f:1\n")


class LogFolderTests(unittest.TestCase):
    def setUp(self):
        self.default, self.chosen = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.old = os.environ.get("HD2_RPC_VRC_LOGS")
        os.environ["HD2_RPC_VRC_LOGS"] = self.default

    def tearDown(self):
        if self.old is None:
            os.environ.pop("HD2_RPC_VRC_LOGS", None)
        else:
            os.environ["HD2_RPC_VRC_LOGS"] = self.old

    def write(self, folder):
        with open(os.path.join(folder, "output_log_2026-12-25_19-00-00.txt"), "w", encoding="utf-8") as f:
            f.write(LINES)

    def poll(self):
        t = VRChatTracker(self.chosen)
        t.poll()
        return t

    def test_cache_folder_falls_back_to_default(self):
        self.write(self.default)
        t = self.poll()
        self.assertEqual(t.snapshot()["world_name"], "Мир")
        self.assertEqual(t.log_state(), "other")

    def test_chosen_folder_with_logs(self):
        self.write(self.chosen)
        self.assertEqual(self.poll().log_state(), "ok")

    def test_no_logs_anywhere(self):
        t = self.poll()
        self.assertIsNone(t.snapshot())
        self.assertEqual(t.log_state(), "none")
