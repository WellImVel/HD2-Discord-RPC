import unittest

import _path  # noqa: F401
from hd2rpc import ipc, worker


class IpcTests(unittest.TestCase):
    NAMES = ["chrome.123", "discord-ipc-1", "discord-ipc-0", "discord-ipc-10", "discord-ipc-x"]

    def test_numbers(self):
        self.assertEqual(ipc.pipe_numbers(self.NAMES), [0, 1, 10])
        self.assertEqual(ipc.pipe_numbers([]), [])

    def test_fallback_path(self):
        self.assertEqual(ipc.fallback_path(None, self.NAMES), "\\\\.\\pipe\\discord-ipc-0")
        self.assertEqual(ipc.fallback_path(1, self.NAMES), "\\\\.\\pipe\\discord-ipc-1")
        self.assertIsNone(ipc.fallback_path(5, self.NAMES))
        self.assertIsNone(ipc.fallback_path(None, ["x"]))


class ConnectTests(unittest.TestCase):
    def test_tries_other_pipes(self):
        tried = []

        class P:
            def __init__(self, cid, pipe=None):
                self.pipe = pipe

            def connect(self):
                tried.append(self.pipe)
                if self.pipe != 1:
                    raise RuntimeError("no")

            def close(self):
                pass

        saved = (worker.Presence, worker.pipe_numbers)
        worker.Presence, worker.pipe_numbers = P, lambda: [0, 1]
        try:
            self.assertEqual(worker.connect_discord("1").pipe, 1)
            self.assertEqual(tried, [None, 0, 1])
            worker.pipe_numbers = lambda: []
            with self.assertRaises(RuntimeError):
                worker.connect_discord("1")
        finally:
            worker.Presence, worker.pipe_numbers = saved


if __name__ == "__main__":
    unittest.main()
