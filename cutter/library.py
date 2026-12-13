"""Local media discovery, bounded frame decoding and incremental indexing."""

import hashlib
import json
import logging
import math
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

STILLS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEOS = {".mp4", ".mkv", ".webm", ".mov", ".m4v"}
LOG = logging.getLogger(__name__)


@dataclass
class Candidate:
    path: Path
    center: float
    duration: float | None
    transcript: str


def sources(folder):
    files = [
        p.resolve()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
        and p.suffix.lower() in STILLS | VIDEOS
        and p.resolve().is_relative_to(folder.resolve())
    ]
    if not files:
        raise ValueError(f"No supported images or videos under {folder}")
    return files


def probe(path):
    if path.suffix.lower() in STILLS:
        return None, False
    data = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,duration:format=duration",
                "-of",
                "json",
                path,
            ]
        )
    )
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if not video:
        raise ValueError("No video stream")
    duration = float(video.get("duration") or data["format"].get("duration", 0))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Missing video duration")
    return duration, any(s["codec_type"] == "audio" for s in data["streams"])


def frames(path, interval, still):
    scale = "scale=224:224:force_original_aspect_ratio=increase,crop=224:224"
    # Round a partial last window up so clips shorter than one interval survive.
    filters = scale if still else f"fps=1/{interval}:round=up,{scale}"
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-an",
        "-vf",
        filters,
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            size = 224 * 224 * 3
            while chunk := proc.stdout.read(size):
                if len(chunk) != size:
                    raise ValueError("Incomplete RGB frame")
                yield np.frombuffer(chunk, dtype=np.uint8).reshape(224, 224, 3)
            if proc.wait():
                raise RuntimeError("FFmpeg decoding failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def index_file(path, cache, interval, clip, speech):
    stat = path.stat()
    identity = (
        1,
        str(path),
        stat.st_size,
        stat.st_mtime_ns,
        interval,
        clip.model,
        speech.model if speech else None,
    )
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    dest = cache / f"{key}.npz"
    if dest.exists():
        try:
            with np.load(dest, allow_pickle=False) as saved:
                return saved["vectors"], json.loads(str(saved["info"]))
        except (OSError, ValueError, KeyError, BadZipFile):
            LOG.warning("Rebuilding damaged index %s", dest)
    LOG.info("Indexing %s", path)
    duration, has_audio = probe(path)
    batches, batch = [], []
    for image in frames(path, interval, duration is None):
        batch.append(image)
        if len(batch) == 8:
            batches.append(clip.images(batch))
            batch = []
    if batch:
        batches.append(clip.images(batch))
    if not batches:
        raise ValueError("No frames decoded")
    vectors = np.concatenate(batches)
    info = {"duration": duration, "speech": speech.segments(path) if speech and has_audio else []}
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        tmp = Path(folder) / "index.npz"
        np.savez(tmp, vectors=vectors, info=json.dumps(info))
        tmp.replace(dest)
    return vectors, info


def index(files, cache, interval, clip, speech=None):
    cache.mkdir(parents=True, exist_ok=True)
    candidates, vectors = [], []
    for path in files:
        try:
            matrix, info = index_file(path, cache, interval, clip, speech)
        except Exception as exc:
            raise RuntimeError(f"Failed to index {path}: {exc}") from exc
        vectors.append(matrix)
        duration = info["duration"]
        # Whisper segments are time ordered. Advance once through the speech
        # instead of rescanning every line for each frame of long recordings.
        segments = info["speech"]
        first = 0
        for i in range(len(matrix)):
            at = min(i * interval, duration or 0)
            while first < len(segments) and segments[first][1] <= at - interval / 2:
                first += 1
            last = first
            while last < len(segments) and segments[last][0] < at + interval / 2:
                last += 1
            text = " ".join(t for _, _, t in segments[first:last])
            candidates.append(Candidate(path, at, duration, text))
    return candidates, np.concatenate(vectors)
