"""CPU inference adapters. Models load only when a cache miss requires them."""

import subprocess
from functools import cached_property
from pathlib import Path

import numpy as np


def normalized(matrix):
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or np.any(norms == 0):
        raise ValueError("Invalid CLIP embeddings")
    return matrix / norms


class Clip:
    def __init__(self, model="Xenova/clip-vit-base-patch32"):
        self.model = model

    def _file(self, filename):
        if Path(self.model).is_dir():
            return str(Path(self.model) / filename)
        from huggingface_hub import hf_hub_download

        return hf_hub_download(self.model, filename)

    def _session(self, kind):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        return ort.InferenceSession(
            self._file(f"onnx/{kind}_model_quantized.onnx"),
            options,
            providers=["CPUExecutionProvider"],
        )

    @cached_property
    def vision(self):
        return self._session("vision")

    @cached_property
    def language(self):
        return self._session("text")

    def images(self, frames):
        # The decoder has already center-cropped RGB to 224 x 224.
        rgb = np.stack(frames).astype(np.float32) / 255
        rgb -= [0.48145466, 0.4578275, 0.40821073]
        rgb /= [0.26862954, 0.26130258, 0.27577711]
        inputs = {"pixel_values": rgb.transpose(0, 3, 1, 2)}
        return normalized(self.vision.run(["image_embeds"], inputs)[0])

    def texts(self, prompts):
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(self._file("tokenizer.json"))
        tokenizer.enable_truncation(max_length=77)
        tokenizer.enable_padding(pad_id=49407, pad_token="<|endoftext|>")
        tokens = tokenizer.encode_batch(prompts)
        data = {
            "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
            "attention_mask": np.array([t.attention_mask for t in tokens], dtype=np.int64),
        }
        inputs = {field.name: data[field.name] for field in self.language.get_inputs()}
        return normalized(self.language.run(["text_embeds"], inputs)[0])


class Whisper:
    def __init__(self, model="tiny.en"):
        self.model = model

    @cached_property
    def engine(self):
        from faster_whisper import WhisperModel

        return WhisperModel(self.model, device="cpu", compute_type="int8", cpu_threads=2)

    def segments(self, path):
        # Decode in bounded windows so long recordings never occupy RAM in full.
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "-",
        ]
        offset = 0
        transcript = []
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
            try:
                while buf := proc.stdout.read(60 * 16000 * 4):
                    audio = np.frombuffer(buf, dtype="<f4").copy()
                    parts, _ = self.engine.transcribe(audio, beam_size=1, vad_filter=True)
                    transcript.extend(
                        (offset + p.start, offset + p.end, p.text.strip()) for p in parts
                    )
                    offset += len(audio) / 16000
                if proc.wait():
                    raise RuntimeError("FFmpeg audio decode failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
        return transcript
