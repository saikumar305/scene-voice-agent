"""Each factory loads one model and returns a callable."""
from importlib import import_module
import numpy as np


def load(kind, spec):
    adapter = spec.get("adapter", "transformers")
    model = spec["model"]
    options = spec.get("load", {})
    if adapter == "piper" and kind == "tts":
        from piper import PiperVoice, SynthesisConfig
        voice = PiperVoice.load(model, **options)

        def speak(text, **kwargs):
            chunks = voice.synthesize(text, syn_config=SynthesisConfig(**kwargs))
            return np.concatenate([c.audio_float_array for c in chunks]), voice.config.sample_rate
        return speak

    if adapter == "transformers":
        from transformers import pipeline
        task = {"tts": "text-to-speech", "stt": "automatic-speech-recognition"}[kind]
        pipe = pipeline(task, model=model, **options)
        if kind == "tts":
            def speak(text, **kwargs):
                result = pipe(text, **kwargs)
                return result["audio"], result["sampling_rate"]
            return speak

        def listen(samples, rate, **kwargs):
            from voice import resample
            audio = resample(samples, rate, pipe.feature_extractor.sampling_rate)
            return pipe(audio, **kwargs)["text"]
        return listen

    module, factory = adapter.split(":")
    return getattr(import_module(module), factory)(model, **options)
