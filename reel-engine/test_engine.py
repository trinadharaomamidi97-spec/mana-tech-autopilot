import unittest
from build_reel import TTS_MODEL_ID, TTS_VOICE, daily_story, clean, wrap_telugu
from config import DURATION_SECONDS, SCENE_COUNT, SCENE_SECONDS, WIDTH, HEIGHT, FPS

class ReelTests(unittest.TestCase):
    def test_timeline(self):
        self.assertEqual(SCENE_COUNT * SCENE_SECONDS, DURATION_SECONDS)
    def test_vertical_format(self):
        self.assertEqual((WIDTH, HEIGHT, FPS), (1080, 1920, 30))
    def test_local_telugu_male_voice(self):
        self.assertEqual(TTS_MODEL_ID, "sulabhkatiyar/indic-tiny-tts-telugu")
        self.assertEqual(TTS_VOICE, "male")
    def test_story_has_five_scenes_and_sources(self):
        story = daily_story("octopus")
        self.assertEqual(len(story["scenes"]), 5)
        self.assertTrue(story["source_urls"])
        self.assertTrue(all(len(scene) == 2 for scene in story["scenes"]))
    def test_unknown_topic_uses_daily_story(self):
        self.assertEqual(len(daily_story("not-a-story")["scenes"]), 5)
    def test_telugu_subtitles_are_wrapped(self):
        wrapped = wrap_telugu("ఇది ఒక చిన్న తెలుగు వాక్యం వీడియోలో సరిగ్గా కనిపించాలి")
        self.assertIn(chr(92) + "N", wrapped)
        self.assertLessEqual(len(wrapped.split(chr(92) + "N")), 2)
    def test_metadata_html_cleanup(self):
        self.assertEqual(clean({"value": "<a>CC BY-SA 4.0</a>"}), "CC BY-SA 4.0")

if __name__ == "__main__":
    unittest.main()
