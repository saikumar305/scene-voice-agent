# Scene Voice Agent

## Automatic video editing

Scene Voice 1.2 adds a local first-cut workflow with CLIP, optional Whisper,
editable shot selection, subtitles, short fades, still-image zoom and optional
music ducking. Start with [FIRSTCUT.md](FIRSTCUT.md) for setup, commands,
diagnostics and how to reproduce a failed edit.


## Audio rendering

Render a UTF-8 script into one mono 24 kHz PCM WAV in a single command. Inference runs locally. Long scenes are split internally so the model can process them in order. Only the current chunk needs to fit in memory.

## Quick start

Use Python 3.11 or 3.12 from this directory.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m piper.download_voices en_US-lessac-low
python voice.py story.txt story.wav
python voice.py dialogue.json dialogue.wav
```

Blank lines separate scenes. Everything else in plain text is spoken. For dialogue use an array of objects as in dialogue.json. Each accepts text, optional speaker and optional pause_ms (0–60000). The default gap is 450 ms with no trailing pause. An existing output is replaced only after successful rendering.

Speaker names select call options from the config. The Lessac example varies pace using one voice. For different voices use a multi-speaker Piper model with speaker_id values in the speakers map, or a custom adapter.

## Hugging Face Transformers

```sh
python -m pip install 'torch>=2.6' 'transformers>=4.50,<5' sentencepiece
python voice.py story.txt story.wav --config huggingface.json
```

The example uses MMS English and Whisper tiny English. MMS English has a noncommercial license. Review each model card before deployment. Models download on first use. Remove the stt entry to skip transcription. STT transcribes each rendered speech chunk and prints the combined transcript to stdout. It does not correct the recording.

Change either model ID independently. The default adapter uses the Transformers text-to-speech and automatic-speech-recognition pipelines. Use load for pipeline construction options such as device or revision, and call for inference options. Speaker options override matching call keys. Adjust max_chars to the model's context limit. Character counts approximate token limits.

## Custom inference

Use only trusted configuration files. Adapters import local Python code. For a model with a special tokenizer, speaker embeddings or a separate runtime, place a module alongside voice.py and configure e.g. `{"tts":{"adapter":"custom:make_voice","model":"org/checkpoint"}}`.

The factory receives the model ID and expanded load options once. Its return value must follow one of these signatures.

- TTS accepts `(text, **options)` and returns `(mono_float_samples, sample_rate_hz)` with samples in [-1, 1].
- STT accepts `(mono_float_samples, sample_rate_hz, **options)` and returns a string.

See models.py for complete implementations. Call `voice.render(script, output_path, config_dict)` from Python. Run `python -m unittest` for offline tests.

## Codex and Claude Code plugins

Use Python 3.11 or 3.12 on macOS, Linux or WSL. Keep the extracted repository
in a stable location. From its root, run the shared setup once (downloads
Python dependencies and the Lessac model from Hugging Face).

```sh
sh setup-agent.sh
```

For Codex CLI run

```sh
codex plugin marketplace add "$PWD"
codex plugin add scene-voice@scene-tools
```

For Claude Code run

```sh
claude plugin marketplace add "$PWD"
claude plugin install scene-voice@scene-tools
```

Start a new session. Try “Use Scene Voice to narrate story.txt as one WAV.”
In Claude Code you can also use `/scene-voice:render` followed by your text.
In Codex select the render skill from the skills menu. Both use the same
local MCP tool, render_audio. Example tool arguments follow.

```json
{"script":[{"text":"Are you there?","pause_ms":800},{"text":"Always."}]}
```

Each invocation creates a unique file under ~/scene-voice-output and returns
its path, duration and optional transcript. Host agents must have access to
that folder to read the audio. The host may send script text to its LLM.
Speech inference runs locally.

The server reads ~/.local/share/scene-voice/config.json on every call.
Edit this trusted file to change voices or models. Install any additional
dependencies with ~/.local/share/scene-voice/venv/bin/python -m pip.
For Transformers, install the packages listed above and copy huggingface.json
over config.json after backing up your settings. Keep custom adapter modules
beside serve.py. Rerun setup after renderer updates to refresh the installed
scripts. Existing config.json is preserved.

Test the default setup from the repository root with
`~/.local/share/scene-voice/venv/bin/python smoke.py`.
Other MCP clients can use plugins/scene-voice/.mcp.json directly.

## Expressive English narration with Kokoro

For a single narrator with varied pacing, run `sh setup-kokoro.sh` instead
of setup-agent.sh, then install the plugins as above or restart your existing
clients. This downloads the quantized Kokoro v1.0 model and voice bank and
backs up an existing config before activating kokoro.json. To revert, copy
the backup to config.json under ~/.local/share/scene-voice. Use a fresh
environment for incompatible adapter dependencies.

Tell the agent “Kokoro is enabled. Use a conversational voice, build energy
in the opening, then slow down for the reveal.” Or pass this script to render_audio.

```json
[
  {"text":"The train was already pulling away.", "speaker":"energetic", "pause_ms":320},
  {"text":"Then I saw who was standing on the platform.", "speaker":"reflective", "pause_ms":620},
  {"text":"My brother.", "speaker":"emphasis"}
]
```

These presets set speech rate for the same am_fenrir voice. They are not
emotion conditioning. Edit tts.call.voice to change the narrator. For the
CLI, use the installed environment and run the following from the project root.

```sh
~/.local/share/scene-voice/venv/bin/python voice.py story.txt story.wav --config kokoro.json
```

The original smoke.py uses Piper-specific speaker names. Test Kokoro with
the example above or story.txt. Allow longer agent tool timeouts for long
scripts on CPU.

## Select a voice

After setup-kokoro.sh use the installed interpreter.

```sh
PY="$HOME/.local/share/scene-voice/venv/bin/python"
"$PY" voice.py --config kokoro.json --list-voices
"$PY" voice.py story.txt story.wav --config kokoro.json --voice bm_george
```

Agents can call list_voices, then render_audio with these arguments.

```json
{"voice":"bm_george","script":[{"text":"The train stopped.","speaker":"reflective"},{"text":"Wait!","voice":"af_heart"}]}
```

The scene voice overrides the request voice, which overrides the preset
and default. US and British English voices select the corresponding
phonemizer automatically. Other bank entries may need language-specific
preprocessing and an explicit tts.call.lang. Custom adapters supporting a
voice keyword can declare tts.voices as an array of valid IDs. Piper's
single-voice configuration uses the model itself for voice selection.

See VIDEO.md for the local editing workflow.
