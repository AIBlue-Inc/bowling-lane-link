import json
import unittest
from pathlib import Path

from edge.clip import Clip, clip_windows


class ClipTests(unittest.TestCase):
    def setUp(self):
        settings = Path(__file__).resolve().parents[1] / "edge" / "config.example.json"
        self.config = json.loads(settings.read_text(encoding="utf-8"))

    def test_windows_for_both_lanes(self):
        for lane, name in [(1, "A"), (2, "B")]:
            with self.subTest(lane=lane):
                clips = clip_windows(self.config, lane, detected_at=10.5)
                self.assertEqual(clips, [
                    Clip(f"전방 {name}", 8.5, 13.5),
                    Clip(f"후방 {name}", 6.5, 12.5),
                ])

    def test_unknown_lane(self):
        with self.assertRaises(ValueError):
            clip_windows(self.config, 3, detected_at=10)
