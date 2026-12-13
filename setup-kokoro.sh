#!/bin/sh
set -eu
cd "$(dirname "$0")"
root="$HOME/.local/share/scene-voice"
mkdir -p "$root"
python3 -m venv "$root/venv"
python="$root/venv/bin/python"
"$python" -m pip install 'mcp>=1.12,<2' scipy 'kokoro-onnx==0.6.1'
cp serve.py voice.py models.py kokoro_voice.py kokoro.json "$root/"
cd "$root"
"$python" - <<'PY'
import hashlib
from pathlib import Path
from urllib.request import urlretrieve

base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
for remote, local, digest in [
    ("kokoro-v1.0.int8.onnx", "model.onnx", "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb"),
    ("voices-v1.0.bin", "voices.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
]:
    path = Path(local)
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
        continue
    tmp = Path(local + ".part")
    urlretrieve(base + remote, tmp)
    if hashlib.sha256(tmp.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Invalid download for {remote}")
    tmp.replace(path)
PY
if [ -f config.json ]; then
  cp config.json "config.backup-$(date +%s).json"
fi
cp kokoro.json config.json
