import unittest
from config import DURATION_SECONDS, SCENE_COUNT, SCENE_SECONDS, WIDTH, HEIGHT, FPS


class ReelConfigTests(unittest.TestCase):
    def test_exact_40_second_timeline(self):
        self.assertEqual(SCENE_COUNT * SCENE_SECONDS, DURATION_SECONDS)

    def test_vertical_full_hd_output(self):
        self.assertEqual((WIDTH, HEIGHT, FPS), (1080, 1920, 30))


if __name__ == "__main__":
    unittest.main()
