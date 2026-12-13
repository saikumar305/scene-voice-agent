"""Offline tests for selection, cache invalidation, and edit timing."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from cutter.library import Candidate, index_file
from cutter.planner import plan
from cutter.script import narrate, parse
from firstcut import create


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.media = [
            Candidate(Path("one.mp4"), 9, 10, ""),
            Candidate(Path("two.jpg"), 0, None, "lighthouse"),
        ]
        self.scenes = [{"at": 0, "cue": "lighthouse"}]

    def match(self, length=4, scores=(0.31, 0.20), **kwargs):
        return plan(
            self.scenes, length, self.media, np.array(scores)[:, None], np.ones((1, 1)), **kwargs
        )

    def test_trim_at_source_end(self):
        (shot,) = self.match()
        self.assertEqual(shot["in"], 6)
        self.assertEqual(shot["match"]["freeze_seconds"], 0)

    def test_dialogue_breaks_close_match(self):
        (shot,) = self.match(scores=(0.30, 0.29))
        self.assertEqual(shot["file"], "two.jpg")
        self.assertEqual(shot["match"]["speech_overlap"], 1)

    def test_repeated_shots_and_bounds(self):
        self.media[1].transcript = ""
        shots = self.match(12, (0.3, 0.29), max_shot=5)
        self.assertEqual([s["at"] for s in shots], [0, 4, 8])
        self.assertNotEqual(shots[0]["file"], shots[1]["file"])

    def test_short_sources(self):
        self.media[0].duration = 1
        self.assertEqual(self.match()[0]["file"], "two.jpg")
        self.media[1].duration = 2
        self.assertEqual(self.match()[0]["match"]["freeze_seconds"], 2)

    def test_bad_timing(self):
        self.scenes.append({"at": 4, "cue": "past end"})
        with self.assertRaises(ValueError):
            self.match()


class PipelineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    @patch("voice.load")
    def test_headers_and_precise_caption_times(self, factory):
        factory.return_value.return_value = (np.ones(2400), 24000)
        text = "[SCENE 1: Snow]\nHello. World!\n\n[SCENE 2: Train]\nGoodbye."
        data = narrate(text, {"tts": {}}, None, self.root)
        self.assertEqual(data["shots"], [{"at": 0, "cue": "Snow"}, {"at": 0.85, "cue": "Train"}])
        captions = Path(data["subtitles"]).read_text()
        self.assertIn("00:00:00,850 --> 00:00:00,950", captions)
        self.assertNotIn("Snow", captions)
        self.assertEqual(factory.return_value.call_count, 3)

    def test_malformed_header(self):
        with self.assertRaises(ValueError):
            parse("[SCENE 1: missing bracket\nHello.")

    @patch("cutter.library.frames", return_value=[object()])
    def test_cache_hit_and_refresh(self, decoder):
        model = Mock(model="test")
        model.images.return_value = np.ones((1, 3))
        image = self.root / "one.jpg"
        image.touch()
        for _ in range(2):
            index_file(image, self.root, 3, model, None)
        self.assertEqual(decoder.call_count, 1)
        image.write_bytes(b"new")
        index_file(image, self.root, 3, model, None)
        index_file(image, self.root, 2, model, None)
        self.assertEqual(decoder.call_count, 3)

    @patch("firstcut.shutil.which", return_value="ffmpeg")
    def test_failure_report(self, _):
        media = self.root / "media"
        media.mkdir()
        (media / "a.jpg").touch()
        folder = self.root / "cut"
        with self.assertLogs("firstcut", level="ERROR"), self.assertRaises(FileNotFoundError):
            create(media, folder, timed={"audio": str(self.root / "missing.wav")})
        self.assertEqual(json.loads((folder / "error.json").read_text())["stage"], "narration")
