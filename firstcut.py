"""Build an editable cut from a script or existing timed narration."""

import argparse
import json
import logging
import shutil
import wave
from importlib import metadata
from pathlib import Path

from cutter import library, planner, script
from cutter.inference import Clip, Whisper
from video import build

LOG = logging.getLogger(__name__)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf8")


def voice_config(path):
    config = read(path)
    tts = config["tts"]
    if tts.get("adapter") == "piper":
        tts["model"] = str(path.parent / Path(tts["model"]).expanduser())
    return config


def versions():
    installed = {}
    for name in ("numpy", "tokenizers", "onnxruntime", "faster-whisper", "huggingface-hub"):
        try:
            installed[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            installed[name] = None
    return installed


def timed_project(path):
    data = read(path)
    for key in ("audio", "subtitles"):
        if data.get(key):
            data[key] = str((path.parent / data[key]).resolve(strict=True))
    return data


def create(
    media,
    folder,
    *,
    config=None,
    narration=None,
    timed=None,
    voice=None,
    interval=3,
    max_shot=7,
    clip_model="Xenova/clip-vit-base-patch32",
    whisper_model=None,
    music=None,
    effects=True,
    dry_run=False,
    cache=None,
):
    media, folder = media.resolve(), folder.resolve()
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        raise RuntimeError("Install FFmpeg including ffprobe on PATH")
    if folder.is_relative_to(media):
        raise ValueError("Keep the output folder outside the media library")
    if not 1 <= interval <= 60:
        raise ValueError("Sampling interval must be between 1 and 60 seconds")
    if (timed is None) == (narration is None):
        raise ValueError("Supply one script or timed timeline")
    files = library.sources(media)
    folder.mkdir(parents=True, exist_ok=False)
    cache = cache or folder.parent / ".scene-index"
    manifest = {
        "clip": clip_model,
        "whisper": whisper_model,
        "interval": interval,
        "max_shot": max_shot,
        "media": str(media),
        "cache": str(cache),
        "voice": voice,
        "effects": effects,
        "sources": len(files),
        "versions": versions(),
    }
    write(folder / "settings.json", manifest)
    stage = "narration"
    try:
        if timed is None:
            timed = script.narrate(narration, config, voice, folder)
        write(folder / "cues.json", timed)
        with wave.open(str(timed["audio"])) as wav:
            duration = wav.getnframes() / wav.getframerate()
        cues = timed["shots"]
        if not cues or any(not s.get("cue", "").strip() for s in cues):
            raise ValueError("Provide a visual cue on every timed shot")
        stage = "media indexing"
        clip = Clip(clip_model)
        speech = Whisper(whisper_model) if whisper_model else None
        rows, vectors = library.index(files, cache, interval, clip, speech)
        LOG.info("Matching %d cues against %d samples", len(cues), len(rows))
        stage = "matching"
        prompts = [s["cue"] for s in cues]
        queries = clip.texts(prompts)
        shots = planner.plan(cues, duration, rows, vectors, queries, max_shot)
        timeline = folder / "timeline.json"
        project = {**timed, "shots": shots, "fade": effects, "zoom": effects}
        if music:
            project["music"] = str(music.resolve(strict=True))
        write(timeline, project)
        result = {
            "timeline": str(timeline),
            "shots": len(shots),
            "seconds": duration,
            "frozen_shots": sum(s["match"]["freeze_seconds"] > 0 for s in shots),
        }
        if not dry_run:
            stage = "export"
            output = folder / "first-cut.mp4"
            build(timeline, output)
            result["video"] = str(output)
        return result
    except Exception as exc:
        LOG.exception("Failed during %s", stage)
        write(folder / "error.json", {"stage": stage, "reason": str(exc)})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Scene text, JSON scene list, or timed project")
    parser.add_argument("media", type=Path)
    parser.add_argument("folder", type=Path, help="New output directory")
    parser.add_argument("--config", type=Path, default=Path("piper.json"))
    parser.add_argument("--voice")
    parser.add_argument("--interval", type=int, default=3)
    parser.add_argument("--max-shot", type=float, default=7)
    parser.add_argument(
        "--whisper", nargs="?", const="tiny.en", help="Optional speech model or local directory"
    )
    parser.add_argument("--clip", default="Xenova/clip-vit-base-patch32")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--music", type=Path)
    parser.add_argument("--no-effects", action="store_true")
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    data = (
        read(args.source)
        if args.source.suffix.lower() == ".json"
        else args.source.read_text(encoding="utf8")
    )
    if isinstance(data, dict):
        source = {"timed": timed_project(args.source)}
    else:
        source = {"narration": data, "config": voice_config(args.config)}
    result = create(
        args.media,
        args.folder,
        **source,
        voice=args.voice,
        interval=args.interval,
        max_shot=args.max_shot,
        cache=args.cache,
        clip_model=args.clip,
        whisper_model=args.whisper,
        music=args.music,
        effects=not args.no_effects,
        dry_run=args.plan_only,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
