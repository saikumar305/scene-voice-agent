#!/bin/sh
set -eu
cd "$(dirname "$0")"
root="$HOME/.local/share/scene-voice"
if [ ! -f "$root/config.json" ]; then
  echo "Run sh setup-kokoro.sh or sh setup-agent.sh first." >&2
  exit 1
fi
for tool in ffmpeg ffprobe; do
  command -v "$tool" >/dev/null || { echo "Missing $tool on PATH" >&2; exit 1; }
done
"$root/venv/bin/python" -m pip install -r requirements-video.txt
mkdir -p "$root/cutter" "$HOME/scene-voice-media"
cp cutter/*.py "$root/cutter/"
cp firstcut.py video.py serve.py voice.py "$root/"
