import argparse
import json
import math
import re
import tempfile
import textwrap
import wave
from pathlib import Path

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
        if (
            not isinstance(scene, dict)
            or not isinstance(scene.get("text"), str)
            or not scene["text"].strip()
        ):
            raise ValueError(f"Missing text in scene {i + 1}")
        pause = scene.get("pause_ms", 450 if i + 1 < len(script) else 0)
        if type(pause) is not int or not 0 <= pause <= 60000:
            raise ValueError("pause_ms must be an integer from 0 to 60000")
        yield scene, pause


def list_voices(config):
    spec = config["tts"]
    if spec.get("adapter") == "kokoro_voice:load":
        with np.load(Path(spec["load"]["voices"]).expanduser()) as bank:
            return sorted(bank.files)
    return spec.get("voices", [])


def render(script, output, config, voice=None, *, on_chunk=None):
    plan = list(scenes(script))
    target = Path(output)
    rate = 24000
    spec = config["tts"]
    selected = [scene.get("voice", voice) for scene, _ in plan]
    if any(v is not None for v in selected):
        available = list_voices(config)
        for name in selected:
            if name is not None and name not in available:
                raise ValueError(f"Unknown voice {name!r}. Available voices: {available}")
    speak = load("tts", spec)
    stt = config.get("stt")
    listen = load("stt", stt) if stt else None
    transcript = []
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        tmp = Path(folder) / "render.wav"
        with wave.open(str(tmp), "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", ""))
            for index, (scene, pause) in enumerate(plan):
                options = dict(spec.get("call", {}))
                if "speaker" in scene:
                    options.update(config["speakers"][scene["speaker"]])
                name = scene.get("voice", voice)
                if name is not None:
                    options["voice"] = name
                for text in textwrap.wrap(scene["text"], width=config.get("max_chars", 180)):
                    audio = resample(*speak(text, **options), rate)
                    pcm = (np.clip(audio, -1, 1) * 32767).round().astype("<i2")
                    wav.writeframesraw(pcm.tobytes())
                    if on_chunk:
                        end = wav.tell()
                        on_chunk(index, text, (end - len(pcm)) / rate, end / rate)
                    if listen:
                        transcript.append(
                            listen(pcm.astype("f") / 32768, rate, **stt.get("call", {}))
                        )
                wav.writeframesraw(bytes(2 * round(rate * pause / 1000)))
        tmp.replace(target)
    return " ".join(transcript).strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render a text or JSON script as one WAV")
    parser.add_argument("script", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--config", type=Path, default=Path("piper.json"))
    parser.add_argument("--voice", help="Voice ID, overridden by scene voice")
    parser.add_argument("--list-voices", action="store_true")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.list_voices:
        print("\n".join(list_voices(config)) or "No selectable voices for this configuration")
        parser.exit()
    if not args.script or not args.output:
        parser.error("Provide script and output")
    if args.output.suffix.lower() != ".wav" or args.output.resolve() in (
        args.script.resolve(),
        args.config.resolve(),
    ):
        parser.error("Choose a separate .wav output")
    script = args.script.read_text(encoding="utf-8")
    if args.script.suffix.lower() == ".json":
        script = json.loads(script)
    transcript = render(script, args.output, config, args.voice)
    if transcript:
        print(transcript)
