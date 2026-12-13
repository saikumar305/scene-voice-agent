"""Local stdio server shared by Codex and Claude Code."""

import json
import os
import wave
from pathlib import Path
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field

server = FastMCP("scene-voice")
ROOT = Path(__file__).resolve().parent


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1)
    cue: str | None = None
    voice: str | None = None
    speaker: str | None = None
    pause_ms: int | None = Field(default=None, ge=0, le=60000)


@server.tool()
def list_voices() -> dict:
    """List voice IDs supported by the installed configuration."""
    from voice import list_voices as names

    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    return {"voices": names(config), "presets": list(config.get("speakers", {}))}


@server.tool()
def render_audio(script: str | list[Scene], voice: str | None = None) -> dict:
    """Render blank-line-separated text or ordered scenes into one local WAV."""
    from voice import render

    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    if isinstance(script, list):
        script = [s.model_dump(exclude_none=True) for s in script]
        for scene in script:
            if "speaker" in scene and scene["speaker"] not in config.get("speakers", {}):
                raise ValueError(f"Available speakers: {list(config.get('speakers', {}))}")
    output = Path.home() / "scene-voice-output" / f"{uuid4().hex}.wav"
    transcript = render(script, output, config, voice)
    with wave.open(str(output)) as wav:
        duration = wav.getnframes() / wav.getframerate()
    return {"path": str(output), "seconds": round(duration, 3), "transcript": transcript}


@server.tool()
def create_video(
    script: str | list[Scene],
    library: str,
    voice: str | None = None,
    transcribe: bool = False,
    music: str | None = None,
    plan_only: bool = False,
    max_shot: float = 7,
    effects: bool = True,
    interval: int = 3,
) -> dict:
    """Match a script to local footage and produce a timeline and optional MP4.

    Use a local folder and optional music file under ~/scene-voice-media.
    Script supports [SCENE 1: visual cue] headers or scenes with cue and text.
    """
    if not (ROOT / "firstcut.py").exists():
        raise RuntimeError("Run sh setup-video.sh and restart the agent")
    from firstcut import create

    root = (Path.home() / "scene-voice-media").resolve()

    def local(name):
        path = (root / Path(name).expanduser()).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError(f"Choose media under {root}")
        return path

    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    if isinstance(script, list):
        script = [s.model_dump(exclude_none=True) for s in script]
    folder = Path.home() / "scene-voice-output" / uuid4().hex
    return create(
        local(library),
        folder,
        config=config,
        narration=script,
        voice=voice,
        clip_model=config.get("clip_model", "Xenova/clip-vit-base-patch32"),
        whisper_model=config.get("whisper_model", "tiny.en") if transcribe else None,
        music=local(music) if music else None,
        dry_run=plan_only,
        interval=interval,
        max_shot=max_shot,
        effects=effects,
    )


if __name__ == "__main__":
    os.chdir(ROOT)
    server.run(transport="stdio")
