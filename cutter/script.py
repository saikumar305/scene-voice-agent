"""Parse visual directions and create captions from measured synthesis times."""

import re

HEADER = re.compile(r"^\s*\[SCENE\s+\d+\s*:\s*([^\]\n]+)\]\s*$", re.IGNORECASE | re.MULTILINE)


def parse(text):
    parts = HEADER.split(text.strip())
    if len(parts) == 1:
        if re.search(r"\[SCENE\b", text, re.IGNORECASE):
            raise ValueError("Use a separate [SCENE 1: visual description] line")
        return [
            {"cue": p.strip(), "text": p.strip()} for p in re.split(r"\n\s*\n", text) if p.strip()
        ]
    if parts[0].strip():
        raise ValueError("Place narration after the first scene header")
    scenes = []
    for cue, body in zip(parts[1::2], parts[2::2]):
        if not cue.strip() or not body.strip() or re.search(r"\[SCENE\b", body, re.IGNORECASE):
            raise ValueError(f"Check scene {len(scenes) + 1} header and narration")
        scenes.append({"cue": cue.strip(), "text": body.strip()})
    return scenes


def timestamp(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    return f"{minutes // 60:02}:{minutes % 60:02}:{ms // 1000:02},{ms % 1000:03}"


def narrate(script, config, voice, folder):
    from voice import render

    if isinstance(script, str):
        script = parse(script)
    chunks, starts = [], {}
    for scene in script:
        starts[len(chunks)] = scene.get("cue") or scene["text"]
        sentences = re.split(r"(?<=[.!?])\s+", scene["text"].strip())
        for sentence in sentences:
            chunks.append({**scene, "text": sentence, "pause_ms": 150})
        chunks[-1]["pause_ms"] = scene.get("pause_ms", 500)
    audio = folder / "narration.wav"
    captions, cues = [], []

    def record(index, text, start, end):
        if index in starts:
            cues.append({"at": start, "cue": starts.pop(index)})
        captions.append(f"{len(captions) + 1}\n{timestamp(start)} --> {timestamp(end)}\n{text}\n\n")

    render(chunks, audio, config, voice, on_chunk=record)
    subs = folder / "narration.srt"
    subs.write_text("".join(captions), encoding="utf8")
    return {"audio": str(audio), "subtitles": str(subs), "shots": cues}
