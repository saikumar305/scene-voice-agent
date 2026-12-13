import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import wave
import numpy as np
from voice import render, scenes


class RenderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "out.wav"

    @patch("voice.load")
    def test_script(self, load):
        speak = Mock(return_value=(np.ones((1, 1600)) * .25, 16000))
        listen = Mock(side_effect=["one", "two"])
        load.side_effect = [speak, listen]
        result = render("one\n\ntwo", self.path, {"tts": {}, "stt": {"model": "test"}})
        self.assertEqual(result, "one two")
        self.assertEqual([c.args[0] for c in speak.call_args_list], ["one", "two"])
        with wave.open(str(self.path)) as wav:
            self.assertEqual(wav.getframerate(), 24000)
            self.assertEqual(wav.getnframes(), 15600)
            wav.setpos(2400)
            self.assertEqual(wav.readframes(10800), bytes(21600))

    @patch("voice.load")
    def test_failure_preserves_output(self, load):
        self.path.write_bytes(b"previous")
        load.return_value.side_effect = [(np.ones(20), 24000), RuntimeError()]
        with self.assertRaises(RuntimeError):
            render([{"text": "one two", "speaker": "A"}], self.path,
                   {"tts": {}, "max_chars": 3, "speakers": {"A": {"speed": 2}}})
        load.return_value.assert_called_with("two", speed=2)
        self.assertEqual(self.path.read_bytes(), b"previous")

    def test_invalid(self):
        for script in (" ", [], [{"text": "ok", "pause_ms": -1}]):
            with self.assertRaises(ValueError):
                list(scenes(script))

    @patch("voice.load")
    def test_voice_override(self, load):
        speak = load.return_value
        speak.return_value = (np.ones(20), 24000)
        cfg = {"tts": {"voices": ["one", "two"]}, "speakers": {"slow": {"speed": .9}}}
        render([{"text": "Hi"}, {"text": "Bye", "voice": "two", "speaker": "slow"}],
               self.path, cfg, voice="one")
        self.assertEqual(speak.call_args_list[0].kwargs, {"voice": "one"})
        speak.assert_called_with("Bye", voice="two", speed=.9)
        with self.assertRaises(ValueError):
            render("Oops", self.path, cfg, voice="missing")
