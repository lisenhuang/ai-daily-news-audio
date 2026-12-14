#!/usr/bin/env python3
"""Align script.txt to audio.mp3 with faster-whisper and write timings.json."""
import argparse
import json
import math
import os
import sys
from difflib import SequenceMatcher
from pathlib import Path

WORKSPACE = Path.home() / "workspace"
VENV = WORKSPACE / "whisper-venv"


def normalise(word):
    return "".join(c for c in word.casefold() if c.isalnum())


def align(tokens, spoken, duration):
    """Keep the original script tokens; use recognised words only as anchors."""
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid audio duration")
    script = [(i, normalise(token)) for i, token in enumerate(tokens)]
    script = [(i, key) for i, key in script if key]
    heard = [(word, normalise(word.word)) for word in spoken]
    heard = [(word, key) for word, key in heard if key]
    matcher = SequenceMatcher(None, [k for _, k in script], [k for _, k in heard],
                              autojunk=False)
    anchors = {}
    last_start = 0.0
    for a, b, size in matcher.get_matching_blocks():
        for offset in range(size):
            index = script[a + offset][0]
            word = heard[b + offset][0]
            start = min(duration, max(last_start, word.start))
            end = min(duration, max(start, word.end))
            anchors[index] = start, end
            last_start = start
    if not anchors:
        raise ValueError("No recognised words matched the script")

    result = []

    def append(i, s, e):
        result.append({"w": tokens[i], "s": s, "e": e})

    # The sentinel covers any trailing script words after the last match.
    left = 0.0
    anchors[len(tokens)] = (duration, duration)
    for index, (start, end) in anchors.items():
        first = len(result)
        if first < index:
            # Overlapping recogniser segments can leave no space for a gap.
            left = min(left, start)
            step = (start - left) / (index - first)
            for i in range(first, index):
                append(i, min(start, left + (i - first) * step),
                       min(start, left + (i - first + 1) * step))
        if index < len(tokens):
            append(index, start, end)
        left = end
    return result, len(anchors) - 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path, help="episodes/YYYY-MM-DD")
    folder = parser.parse_args().episode
    tokens = (folder / "script.txt").read_text(encoding="utf-8").split()
    if not tokens:
        parser.error("script.txt is empty")
    try:
        from faster_whisper import WhisperModel
    except ModuleNotFoundError as error:
        python = VENV / "bin/python"
        if python.exists() and Path(sys.prefix) != VENV:
            os.execv(python, [str(python), *sys.argv])
        raise SystemExit(f"{error}. Install faster-whisper in {VENV}.") from error

    cache = Path(os.getenv("WHISPER_MODELS_DIR") or WORKSPACE / "whisper-models").expanduser()
    cache.mkdir(parents=True, exist_ok=True)
    model = WhisperModel("small.en", device="cpu", compute_type="int8", download_root=str(cache))
    segments, info = model.transcribe(str(folder / "audio.mp3"), word_timestamps=True,
                                      vad_filter=True, language="en")
    spoken = [word for segment in segments for word in (segment.words or [])]
    words, matched = align(tokens, spoken, info.duration)
    output = folder / "timings.json"
    temp = output.with_suffix(".json.tmp")
    temp.write_text(json.dumps({"words": words}, ensure_ascii=False, allow_nan=False,
                               separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(output)
    print(f"{len(words)} words, {matched / len(words):.1%} coverage ({matched} matched)")


if __name__ == "__main__":
    main()
