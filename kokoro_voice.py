"""Kokoro ONNX adapter for local narration."""
import os
from pathlib import Path


def load(model, voices, threads=2):
    from kokoro_onnx import Kokoro
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    session = ort.InferenceSession(os.path.expanduser(model), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    engine = Kokoro.from_session(session, str(Path(voices).expanduser()))

    def speak(text, voice="am_fenrir", speed=1.0, **options):
        options.setdefault("lang", "en-gb" if voice.startswith("b") else "en-us")
        return engine.create(text, voice=voice, speed=speed, **options)
    return speak
