"""Local stdio server shared by Codex and Claude Code."""
import json
import os
from pathlib import Path
from uuid import uuid4
import wave

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field


server = FastMCP("scene-voice")
ROOT = Path(__file__).resolve().parent


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1)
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


if __name__ == "__main__":
    os.chdir(ROOT)
    server.run(transport="stdio")
