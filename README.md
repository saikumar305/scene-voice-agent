# Scene Voice Agent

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
