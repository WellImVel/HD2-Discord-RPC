import unittest

import _path  # noqa: F401
import numpy as np
from frames import ship_frame, mission_frame, blank
from hd2rpc.detect import count_party_place, crop_hud


def run(img):
    h, w = img.shape[:2]
    return count_party_place(crop_hud(img), h, w)


class DetectTests(unittest.TestCase):
    SIZES = ((1917, 1078), (1280, 720), (2560, 1440))

    def test_ship_counts(self):
        for w, h in self.SIZES:
            for n in range(1, 5):
                r = run(ship_frame(n, w, h))
                self.assertEqual((r[0], r[3]), (n, "ship"), (w, h, n))

    def test_mission_counts(self):
        for w, h in self.SIZES:
            for n in range(1, 5):
                r = run(mission_frame(n, w, h))
                self.assertEqual((r[0], r[3]), (n, "mission"), (w, h, n))

    def test_empty_frame(self):
        r = run(blank())
        self.assertEqual((r[0], r[3]), (0, None))

    def test_yellow_button_border_is_not_a_player(self):
        img = blank()
        img[800:860, 60:63] = (240, 220, 40)       # жёлтая рамка кнопки итогов миссии
        self.assertEqual(run(img)[0], 0)

    def test_noise_does_not_crash(self):
        rng = np.random.default_rng(1)
        img = rng.integers(0, 255, (1078, 1917, 3), dtype=np.uint8)
        run(img)


if __name__ == "__main__":
    unittest.main()
