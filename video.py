"""Assemble a local shot list against a WAV narration using FFmpeg."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile
import wave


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
    if any(b <= a for a, b in zip(marks, marks[1:])):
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
            frames = marks[i+1] - marks[i]
            offset = float(shot.get("in", 0))
            if not math.isfinite(offset) or offset < 0:
                raise ValueError("Clip in-point must be nonnegative")
            still = path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            source = ["-loop", "1", "-framerate", str(fps)] if still else ["-ss", str(offset)]
            part = temp / f"{i}.mp4"
            filters = (f"fps={fps},scale=1920:1080:force_original_aspect_ratio=decrease,"
                       "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,"
                       "tpad=stop_mode=clone:stop=-1")
            ffmpeg(*source, "-i", path, "-map", "0:v:0", "-an", "-vf", filters,
                   "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
                   "-crf", "19", part)
            count = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams",
                "v:0", "-show_entries", "stream=nb_frames", "-of", "csv=p=0", part])
            if count.strip() != str(frames).encode():
                raise ValueError(f"No usable frames at {offset} in {path}")
            entries.extend([f"file '{part.name}'", f"duration {frames/fps:.9f}"])
        playlist.write_text("\n".join(entries) + "\n")
        subs = []
        if plan.get("subtitles"):
            subs = ["-i", root / plan["subtitles"], "-map", "0:v", "-map", "1:a",
                    "-map", "2:s", "-c:s", "mov_text"]
        ffmpeg("-f", "concat", "-i", playlist, "-i", audio, *subs,
               "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-b:a", "160k",
               "-movflags", "+faststart", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.project, args.output)
