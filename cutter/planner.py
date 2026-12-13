"""Deterministic matching, independent of model loading or rendering."""

import itertools
import math
import re

import numpy as np


def words(text):
    return {w for w in re.findall(r"\w+", text.casefold()) if len(w) > 3}


def plan(scenes, duration, candidates, images, queries, max_shot=7):
    """Balance visual similarity, nearby dialogue, coverage and repetition."""
    boundaries = [s["at"] for s in scenes] + [duration]
    if (
        not scenes
        or boundaries[0] != 0
        or any(not math.isfinite(a) or b - a < 1 / 30 for a, b in itertools.pairwise(boundaries))
    ):
        raise ValueError("Scene starts must increase from zero within the WAV")
    if not 1 <= max_shot <= 60:
        raise ValueError("max_shot must be between 1 and 60 seconds")
    if not candidates:
        raise ValueError("No usable footage")
    spans = np.array([c.duration if c.duration is not None else np.inf for c in candidates])
    centers = np.array([c.center for c in candidates])
    speech = [words(c.transcript) for c in candidates]
    penalty = np.zeros(len(candidates))
    shots = []
    for i, scene in enumerate(scenes):
        visual = images @ queries[i]
        terms = words(scene["cue"])
        overlap = np.array([len(terms & t) / max(1, len(terms)) for t in speech])
        length = boundaries[i + 1] - boundaries[i]
        count = math.ceil(length / max_shot)
        width = length / count
        offsets = np.maximum(0, np.minimum(centers - width / 2, spans - width))
        # Keep a full-length source whenever one exists. Otherwise flag the freeze.
        fits = spans >= width
        eligible = fits if fits.any() else spans == spans.max()
        for j in range(count):
            scores = np.where(eligible, visual + 0.08 * overlap - penalty, -np.inf)
            best = int(scores.argmax())
            item = candidates[best]
            start = float(offsets[best])
            shot = {
                "at": round(scene["at"] + j * width, 6),
                "file": str(item.path),
                "in": round(start, 6),
                "cue": scene["cue"],
                "scene": i + 1,
                "match": {
                    "clip": round(float(visual[best]), 5),
                    "speech_overlap": round(float(overlap[best]), 5),
                    "repeat_penalty": round(float(penalty[best]), 5),
                    "score": round(float(scores[best]), 5),
                    "sample_seconds": item.center,
                    "speech": item.transcript,
                    "freeze_seconds": round(max(0, width - float(spans[best])), 3),
                },
            }
            shots.append(shot)
            penalty *= 0.5
            same = np.array([c.path == item.path for c in candidates])
            penalty[same & (abs(offsets - start) < width)] += 0.055
    return shots
