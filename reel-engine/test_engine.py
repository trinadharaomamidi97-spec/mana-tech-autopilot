import unittest
from config import DURATION_SECONDS, SCENE_COUNT, SCENE_SECONDS, WIDTH, HEIGHT, FPS
from build_reel import TTS_MODEL_ID, TTS_VOICE, timestamp


class ReelConfigTests(unittest.TestCase):
    def test_exact_40_second_timeline(self):
        self.assertEqual(SCENE_COUNT * SCENE_SECONDS, DURATION_SECONDS)

    def test_vertical_full_hd_output(self):
        self.assertEqual((WIDTH, HEIGHT, FPS), (1080, 1920, 30))

    def test_telugu_male_local_model_is_default(self):
        self.assertEqual(TTS_MODEL_ID, "sulabhkatiyar/indic-tiny-tts-telugu")
        self.assertEqual(TTS_VOICE, "male")

    def test_scene_subtitle_timestamps(self):
        self.assertEqual(timestamp(0), "00:00:00,000")
        self.assertEqual(timestamp(32), "00:00:32,000")
        self.assertEqual(timestamp(40), "00:00:40,000")


if __name__ == "__main__":
    unittest.main()
