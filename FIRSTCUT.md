# Local first cuts

## Setup

Use Python 3.11 or 3.12 on Linux, macOS or WSL. Install FFmpeg 5.1+
with ffprobe and libx264 on PATH. From the extracted repository run

```sh
sh setup-kokoro.sh   # omit if your local voice engine is already installed
sh setup-video.sh
PY="$HOME/.local/share/scene-voice/venv/bin/python"
```

Install the Codex or Claude Code plugin per README and restart the client.
For an existing install refresh the local marketplace and reinstall the plugin
to pick up the new skill. The server loads its voice config on each call.
Only use trusted config files since adapters import Python modules.

Put local footage you are entitled to use under ~/scene-voice-media/my-film.
Use an input directory separate from the output directory. No YouTube URL
fetching is performed. See VIDEO.md for footage sources.

Ask your agent to use create_video with library "my-film" and a script.
For a small demo try examples/garden.txt with a flower and building photo.
A header such as [SCENE 1: a train crossing a bridge at sunset] on its own
line is used only for retrieval. The text below it is spoken. Without headers
each paragraph supplies both narration and query. A JSON list also works.

```json
[
  {"cue":"a train at sunset","text":"We left at dusk.","speaker":"reflective"},
  {"cue":"a station platform","text":"The station was empty."}
]
```

Only use speaker presets defined in your selected config. The MCP tool accepts
script, library, voice, interval, max_shot, plan_only, effects, music and
transcribe. Music is a path under the same media root. Outputs are written
under ~/scene-voice-output in unique folders. Agent clients may impose timeouts
on long tool calls. For hours of footage run the CLI and keep its log.

## CLI and existing audio

```sh
"$PY" firstcut.py examples/garden.txt ~/scene-voice-media/my-film cut-01 \
  --config "$HOME/.local/share/scene-voice/config.json" --voice bm_george \
  --interval 3 --max-shot 7 --whisper tiny.en --plan-only
"$PY" video.py cut-01/timeline.json review.mp4
```

Omit --plan-only to export first-cut.mp4 immediately. Add --music track.wav
for low-level, automatically ducked backing music. Omit --whisper to skip
source speech recognition. Use --no-effects for straight cuts and static
images. Omit --voice for Piper. For firstcut.py, Piper model paths are
relative to the configuration file.

Reuse existing narration without running or installing TTS by installing
requirements-video.txt in a separate Python environment. Provide an input
JSON object with audio, optional subtitles and shots. Each shot needs an at
start time in seconds and cue text. Paths are relative to the JSON file.
The first start is zero. Existing file and in fields are replaced. The
Metro edit kit timeline.json is compatible.

```sh
"$PY" firstcut.py metro-edit/timeline.json ~/scene-voice-media/metro metro-cut
```

## Debugging a cut

Each invocation takes a **new folder** so previous results remain available.
Paths in generated projects are absolute for reliable re-rendering on one
machine. Update paths when migrating. Use a fresh output name for each MP4.

| Artifact | Use |
|---|---|
| settings.json | Model IDs, media folder, sample interval, cache and shot settings |
| cues.json | Timed narration and visual queries, reusable as CLI input |
| narration.wav and narration.srt | Synthesized speech and chunk-level captions when starting from text |
| timeline.json | Edit file, in and at fields to override selections, then run video.py |
| error.json | Stage and failure message if a processing stage fails |

Run with stderr redirected to a log for full stack traces and per-shot timing.
The CLI returns a nonzero exit status on failure. A missing dependency, invalid
path or existing output directory may fail before artifact creation.

1. If the narration is wrong, check voice.py and cutter/script.py. Captions
   use synthesized PCM frame counts. They are not word timestamps.
2. If an asset fails, check cutter/library.py and inspect the source with
   ffprobe. A bad asset stops the job with the path. Move it out and retry
   with cues.json. Video frames are center-cropped for retrieval only.
3. If the match is weak, inspect timeline.json. The raw CLIP cosine score
   is a relative similarity, not confidence. The score adds 0.08 times the
   fraction of distinct cue words longer than three characters found in nearby
   speech, then subtracts a decaying penalty for overlapping reused footage.
   The selected speech excerpt and sample time are recorded. Use concrete
   cues, a smaller --interval for fast action, or replace the selection manually.
   Character identity and exact events are not guaranteed. The planner always
   selects a candidate. Long cues split into equal shots up to --max-shot.
   In-points center around samples and clamp to source duration. If nothing
   fits, the longest source is used and freeze_seconds reports the shortage.
4. If export fails, inspect video.py. Re-run video.py with the saved timeline
   after fixing the shot. It ignores the match metadata. Short fades go through
   black and preserve the narration timing. The source audio stays muted.
   Selectable captions can also be uploaded as a separate SRT.

## Models, privacy and performance

The first run needs network access for the model weights. Inference runs
locally. The agent host may send prompts and tool results to its LLM.
No visual assets are sent to an inference API by this pipeline. Keep projects
and .scene-index private as they may include paths, transcripts and embeddings.

Default CLIP is Xenova/clip-vit-base-patch32. For offline inference use --clip
with a folder containing tokenizer.json and onnx/{vision,text}_model_quantized.onnx
in that model's layout. Use --whisper with a local faster-whisper model folder
or an identifier. tiny.en is English. Whisper processes 60-second windows and
may split speech at boundaries. Use a multilingual model for other languages.
MCP reads optional clip_model and whisper_model from the trusted config.

The cache lives beside the run folder in .scene-index. Files are keyed by
absolute path, size, modification time, model identifiers and sample interval.
Use --cache with a new directory after replacing weights in place. Cached
source embeddings and transcripts avoid rescanning on a new edit. The initial
scan decodes video sequentially and can take substantial CPU time. Keep ample
temporary disk space for the individual shot encodes.

## Verification

Run python3 -m unittest after installing requirements.txt for offline tests.
To exercise the actual MCP connection after setup run

```sh
"$PY" smoke_video.py examples/garden.txt my-film --transcribe
```

This creates a real video from your local media. To verify the stream durations
run ffprobe -v error -show_entries stream=codec_name,duration -of csv FILE.mp4.
