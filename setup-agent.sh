#!/bin/sh
set -eu
cd "$(dirname "$0")"
root="$HOME/.local/share/scene-voice"
mkdir -p "$root"
python3 -m venv "$root/venv"
python="$root/venv/bin/python"
"$python" -m pip install -r requirements.txt 'mcp>=1.12,<2'
cp serve.py voice.py models.py kokoro_voice.py piper.json huggingface.json "$root/"
if [ ! -f "$root/config.json" ]; then
  "$python" -m piper.download_voices --download-dir "$root" en_US-lessac-low
  cp piper.json "$root/config.json"
fi
