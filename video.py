"""Assemble a local shot list against a WAV narration using FFmpeg."""

import argparse
import itertools
import json
import logging
import math
import subprocess
import tempfile
import wave
from pathlib import Path


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", *args], check=True)


def build(project, output):
    root = project.resolve().parent
    plan = json.loads(project.read_text(encoding="utf8"))
    audio = root / plan["audio"]
    with wave.open(str(audio)) as wav:
        duration = wav.getnframes() / wav.getframerate()
    shots = plan["shots"]
    if not shots or shots[0]["at"] != 0:
        raise ValueError("Start the first shot at zero")
    fps = 30
    marks = [round(shot["at"] * fps) for shot in shots] + [math.ceil(duration * fps)]
    if any(b <= a for a, b in itertools.pairwise(marks)):
        raise ValueError("Shot starts must increase and fit the narration")
    paths = [(root / shot["file"]).resolve() for shot in shots]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError("Missing visuals\n" + "\n".join(missing))
    if output.suffix.lower() != ".mp4" or output.exists():
        raise ValueError("Choose a new MP4 output")
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        playlist = temp / "cuts.txt"
        entries = []
        for i, (shot, path) in enumerate(zip(shots, paths)):
            frames = marks[i + 1] - marks[i]
            offset = float(shot.get("in", 0))
            if not math.isfinite(offset) or offset < 0:
                raise ValueError("Clip in-point must be nonnegative")
            still = path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            source = ["-loop", "1", "-framerate", str(fps)] if still else ["-ss", str(offset)]
            part = temp / f"{i}.mp4"
            filters = (
                f"setpts=PTS-STARTPTS,fps={fps},scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,"
                "tpad=stop_mode=clone:stop=-1"
            )
            if still and plan.get("zoom"):
                # A slow center push. One source frame yields the whole shot.
                source = []
                filters = (
                    "scale=3840:2160:force_original_aspect_ratio=decrease,"
                    "pad=3840:2160:(ow-iw)/2:(oh-ih)/2,setsar=1,"
                    f"zoompan=z='1+0.06*on/{frames}':x='iw/2-iw/zoom/2':"
                    f"y='ih/2-ih/zoom/2':d={frames}:s=1920x1080:fps={fps},format=yuv420p"
                )
            if plan.get("fade") and frames >= 15:
                filters += f",fade=in:s=0:n=4,fade=out:s={frames - 4}:n=4"
            logging.getLogger(__name__).info(
                "Shot %d/%d %s at %.3fs (%d frames)", i + 1, len(shots), path, offset, frames
            )
            ffmpeg(
                *source,
                "-i",
                path,
                "-map",
                "0:v:0",
                "-an",
                "-vf",
                filters,
                "-fps_mode",
                "passthrough",
                "-frames:v",
                str(frames),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                part,
            )
            count = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=nb_frames",
                    "-of",
                    "json",
                    part,
                ]
            )
            streams = json.loads(count)["streams"]
            if not streams or streams[0].get("nb_frames") != str(frames):
                raise ValueError(f"Expected {frames} frames at {offset} in {path}, got {count!r}")
            entries.extend([f"file '{part.name}'", f"duration {frames / fps:.9f}"])
        playlist.write_text("\n".join(entries) + "\n")
        inputs = ["-f", "concat", "-i", playlist, "-i", audio]
        mapping = ["-map", "0:v:0"]
        if plan.get("music"):
            inputs += ["-stream_loop", "-1", "-i", root / plan["music"]]
            # Keep narration at unity and attenuate the bed while speech is present.
            mix = (
                f"[2:a]atrim=duration={duration},volume=0.18[bed];"
                "[1:a]asplit=2[speech][key];"
                "[bed][key]sidechaincompress=threshold=0.025:ratio=6:"
                "attack=15:release=400[ducked];"
                "[speech][ducked]amix=inputs=2:duration=first:normalize=0,"
                "alimiter=limit=0.95:level=false:latency=1[mix]"
            )
            mapping += ["-filter_complex", mix, "-map", "[mix]"]
        else:
            mapping += ["-map", "1:a:0"]
        if plan.get("subtitles"):
            inputs += ["-i", root / plan["subtitles"]]
            sub_index = 3 if plan.get("music") else 2
            mapping += ["-map", f"{sub_index}:s:0", "-c:s", "mov_text"]
        ffmpeg(
            *inputs,
            *mapping,
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            output,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.project, args.output)
