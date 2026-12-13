import argparse
import json
import math
from pathlib import Path
import re
import tempfile
import textwrap
import wave

import numpy as np
from scipy.signal import resample_poly

from models import load


def resample(samples, source, target):
    audio = np.asarray(samples, dtype=np.float32).squeeze()
    if audio.ndim != 1 or not audio.size or not np.isfinite(audio).all() or source <= 0:
        raise ValueError("Expected finite mono audio and a positive sample rate")
    if source == target:
        return audio
    divisor = math.gcd(source, target)
    return resample_poly(audio, target // divisor, source // divisor)


def scenes(script):
    if isinstance(script, str):
        script = [{"text": p.strip()} for p in re.split(r"\n\s*\n", script) if p.strip()]
    if not isinstance(script, list) or not script:
        raise ValueError("Provide at least one scene")
    for i, scene in enumerate(script):
        if not isinstance(scene, dict) or not isinstance(scene.get("text"), str) or not scene["text"].strip():
            raise ValueError(f"Missing text in scene {i+1}")
        pause = scene.get("pause_ms", 450 if i+1 < len(script) else 0)
        if type(pause) is not int or not 0 <= pause <= 60000:
            raise ValueError("pause_ms must be an integer from 0 to 60000")
        yield scene, pause


def render(script, output, config):
    plan = list(scenes(script))
    target = Path(output)
    rate = 24000
    spec = config["tts"]
    speak = load("tts", spec)
    stt = config.get("stt")
    listen = load("stt", stt) if stt else None
    transcript = []
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        tmp = Path(folder) / "render.wav"
        with wave.open(str(tmp), "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", ""))
            for scene, pause in plan:
                options = dict(spec.get("call", {}))
                if "speaker" in scene:
                    options.update(config["speakers"][scene["speaker"]])
                for text in textwrap.wrap(scene["text"], width=config.get("max_chars", 180)):
                    audio = resample(*speak(text, **options), rate)
                    pcm = (np.clip(audio, -1, 1) * 32767).round().astype("<i2")
                    wav.writeframesraw(pcm.tobytes())
                    if listen:
                        transcript.append(listen(pcm.astype("f") / 32768, rate, **stt.get("call", {})))
                wav.writeframesraw(bytes(2 * round(rate * pause / 1000)))
        tmp.replace(target)
    return " ".join(transcript).strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render a text or JSON script as one WAV")
    parser.add_argument("script", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path, default=Path("piper.json"))
    args = parser.parse_args()
    if args.output.suffix.lower() != ".wav" or args.output.resolve() in (
        args.script.resolve(), args.config.resolve()
    ):
        parser.error("Choose a separate .wav output")
    script = args.script.read_text(encoding="utf-8")
    if args.script.suffix.lower() == ".json":
        script = json.loads(script)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    transcript = render(script, args.output, config)
    if transcript:
        print(transcript)
