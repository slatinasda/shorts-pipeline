#!/usr/bin/env python3
"""Measure a Short's pacing against the reference profile.

The reference reels keep natural breaths of about 0.2-0.3 s. They cut long
dead air; they do not leave 0.5-2.0 s gaps. This script reports the word-gap
profile and optionally inspects the audio inside each gap so you can see
whether it is a real breath, room tone, or near silence.

Examples:
    # A rendered Short with its clip-relative word SRT
    python3 scripts/analyze_pacing.py \
        --video renders/my-short/my-short_vertical.mp4 \
        --words renders/my-short/my-short.words.srt

    # A reference reel analysed from a Whisper JSON
    python3 scripts/analyze_pacing.py \
        --video reference/reel1.mp4 \
        --whisper-json /tmp/reel1.json

Exit code is 1 when a hard target fails, so it can gate a release.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

EPS = 1e-6


def parse_time(value: Any, field: str = "time") -> float:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", ".")
    parts = text.split(":")
    try:
        if len(parts) == 1:
            return float(parts[0])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError as exc:
        raise SystemExit(f"Invalid {field}: {value!r}") from exc
    raise SystemExit(f"Invalid {field}: {value!r}")


def parse_srt(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"SRT not found: {path}")
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[dict[str, Any]] = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = [line for line in block.split("\n") if line.strip()]
        if len(lines) < 2:
            continue
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue
        match = re.search(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*"
            r"(\d+):(\d+):(\d+)[,.](\d+)",
            lines[timing_index],
        )
        if not match:
            continue
        values = [int(value) for value in match.groups()]
        start = values[0] * 3600 + values[1] * 60 + values[2] + values[3] / 1000
        end = values[4] * 3600 + values[5] * 60 + values[6] + values[7] / 1000
        text = " ".join(lines[timing_index + 1 :]).strip()
        if text and end > start:
            cues.append({"start": start, "end": end, "text": text})
    if not cues:
        raise SystemExit(f"No cues found in {path}")
    cues.sort(key=lambda cue: (cue["start"], cue["end"]))
    return cues


def parse_whisper_json(path: Path) -> tuple[list[dict[str, Any]], float | None]:
    if not path.exists():
        raise SystemExit(f"JSON not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    duration = data.get("duration")
    words: list[dict[str, Any]] = []
    for segment in data.get("segments") or []:
        for word in segment.get("words") or []:
            if word.get("start") is None or word.get("end") is None:
                continue
            text = str(word.get("word", "")).strip()
            if text:
                words.append(
                    {
                        "start": float(word["start"]),
                        "end": float(word["end"]),
                        "text": text,
                    }
                )
    if not words:
        # Fall back to segment text when timestamps are still available.
        for segment in data.get("segments") or []:
            words.append(
                {
                    "start": float(segment["start"]),
                    "end": float(segment["end"]),
                    "text": str(segment.get("text", "")).strip(),
                }
            )
    if not words:
        raise SystemExit(f"No word or segment timings in {path}")
    words.sort(key=lambda word: (word["start"], word["end"]))
    return words, (float(duration) if duration is not None else None)


def probe_duration(path: Path) -> float:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or f"ffprobe failed for {path}")
    return float(result.stdout.strip())


def load_audio(path: Path, sample_rate: int = 16000) -> np.ndarray:
    """Decode the first audio stream to mono float32 PCM."""
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "f32le",
        "-",
    ]
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr.decode("utf-8", "replace").strip())
    return np.frombuffer(result.stdout, dtype=np.float32)


def gap_features(
    audio: np.ndarray, sample_rate: int, start: float, end: float
) -> dict[str, float] | None:
    """Measure level and spectral shape in the middle of a word gap."""
    edge = 0.04
    left = max(0.0, start + edge)
    right = min(len(audio) / sample_rate, end - edge)
    if right - left < 0.05:
        left = max(0.0, start)
        right = min(len(audio) / sample_rate, end)
    segment = audio[int(left * sample_rate) : int(right * sample_rate)]
    if len(segment) < int(0.05 * sample_rate):
        return None
    rms = float(np.sqrt(np.mean(segment**2)) + 1e-12)
    level_db = 20 * np.log10(rms)
    window = np.hanning(len(segment))
    spectrum = np.abs(np.fft.rfft(segment * window)) ** 2 + 1e-18
    freqs = np.fft.rfftfreq(len(segment), 1 / sample_rate)
    total = float(spectrum.sum())
    centroid = float((freqs * spectrum).sum() / total)
    flatness = float(np.exp(np.mean(np.log(spectrum))) / np.mean(spectrum))
    bands = {}
    for name, (low, high) in {
        "low": (0, 300),
        "mid": (300, 2000),
        "high": (2000, 8000),
    }.items():
        mask = (freqs >= low) & (freqs < high)
        bands[name] = float(10 * np.log10(spectrum[mask].sum() / total + 1e-12))
    return {
        "rms_db": level_db,
        "centroid_hz": centroid,
        "flatness": flatness,
        "low_ratio_db": bands["low"],
        "mid_ratio_db": bands["mid"],
        "high_ratio_db": bands["high"],
    }


def describe_gap(features: dict[str, float] | None) -> str:
    if features is None:
        return "no audio sample"
    if features["rms_db"] > -45 and features["flatness"] > 0.05:
        return "audible breath/room tone"
    if features["rms_db"] > -55:
        return "quiet room tone"
    return "near silence"


def percentile(values: list[float], q: float) -> float:
    return float(np.percentile(values, q)) if values else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Measure word-gap pacing against the reference Shorts profile."
    )
    parser.add_argument("--video", type=Path, help="Rendered video or reference reel.")
    parser.add_argument("--words", type=Path, help="Clip-relative word SRT.")
    parser.add_argument("--whisper-json", type=Path, help="Whisper JSON with word timings.")
    parser.add_argument("--duration", type=float, help="Override the clip duration.")
    parser.add_argument(
        "--max-gap",
        type=float,
        default=0.45,
        help="Fail when any word gap is longer than this (default: 0.45s).",
    )
    parser.add_argument(
        "--max-p90",
        type=float,
        default=0.50,
        help="Fail when the 90th-percentile gap is longer (default: 0.50s).",
    )
    parser.add_argument(
        "--max-lead",
        type=float,
        default=0.15,
        help="Fail when speech starts later than this (default: 0.15s).",
    )
    parser.add_argument(
        "--max-tail",
        type=float,
        default=0.20,
        help="Fail when the tail after the last word is longer (default: 0.20s).",
    )
    parser.add_argument(
        "--max-pause-ratio",
        type=float,
        default=15.0,
        help="Fail when word gaps exceed this percent of the clip (default: 15).",
    )
    parser.add_argument(
        "--min-rate",
        type=float,
        default=2.00,
        help="Fail when speech is slower than this many words per second "
        "(default: 2.00; the reference target is 2.4-3.4).",
    )
    parser.add_argument(
        "--no-audio",
        action="store_true",
        help="Skip gap spectrum analysis even when --video is given.",
    )
    parser.add_argument(
        "--list-gaps",
        type=int,
        default=12,
        help="Show this many of the longest gaps (default: 12).",
    )
    args = parser.parse_args()

    if args.words:
        words = parse_srt(args.words)
        duration = args.duration
    elif args.whisper_json:
        words, duration = parse_whisper_json(args.whisper_json)
        if duration is None:
            duration = args.duration
    else:
        raise SystemExit("Use --words or --whisper-json")

    if duration is None and args.video:
        duration = probe_duration(args.video)
    if duration is None:
        duration = max(word["end"] for word in words)
    if args.duration is not None:
        duration = args.duration

    audio = None
    sample_rate = 16000
    if args.video and not args.no_audio:
        audio = load_audio(args.video, sample_rate)

    gaps: list[dict[str, Any]] = []
    for previous, following in zip(words, words[1:]):
        gap = following["start"] - previous["end"]
        if gap <= 0:
            continue
        entry: dict[str, Any] = {
            "duration": gap,
            "start": previous["end"],
            "end": following["start"],
            "before": previous["text"],
            "after": following["text"],
        }
        if audio is not None:
            entry["features"] = gap_features(audio, sample_rate, previous["end"], following["start"])
        gaps.append(entry)

    gap_values = [gap["duration"] for gap in gaps]
    lead = words[0]["start"]
    tail = duration - words[-1]["end"]
    span = max(words[-1]["end"] - words[0]["start"], EPS)
    rate = len(words) / span
    pause_ratio = 100 * sum(gap_values) / duration if duration > 0 else 0.0
    median = float(np.median(gap_values)) if gap_values else 0.0
    p90 = percentile(gap_values, 90)
    longest = max(gap_values, default=0.0)

    print(f"Video: {args.video if args.video else '(none)'}")
    print(f"Duration: {duration:.3f}s | Words: {len(words)} | Rate: {rate:.2f} w/s")
    print(
        f"Lead: {lead:.3f}s | Tail: {tail:.3f}s | "
        f"Gaps: {len(gaps)} | median {median:.3f}s | p90 {p90:.3f}s | "
        f"max {longest:.3f}s | pause {pause_ratio:.1f}%"
    )
    buckets = {
        "<0.10": (0.0, 0.10),
        "0.10-0.20": (0.10, 0.20),
        "0.20-0.30": (0.20, 0.30),
        "0.30-0.40": (0.30, 0.40),
        "0.40-0.50": (0.40, 0.50),
        ">0.50": (0.50, 99.0),
    }
    counts = {
        label: sum(1 for value in gap_values if low <= value < high)
        for label, (low, high) in buckets.items()
    }
    print("Gap histogram: " + " | ".join(f"{label}: {count}" for label, count in counts.items()))

    failures: list[str] = []
    if lead > args.max_lead:
        failures.append(f"leading silence {lead:.3f}s > {args.max_lead:.3f}s")
    if tail > args.max_tail:
        failures.append(f"trailing silence {tail:.3f}s > {args.max_tail:.3f}s")
    if longest > args.max_gap:
        failures.append(f"longest gap {longest:.3f}s > {args.max_gap:.3f}s")
    if p90 > args.max_p90:
        failures.append(f"p90 gap {p90:.3f}s > {args.max_p90:.3f}s")
    if pause_ratio > args.max_pause_ratio:
        failures.append(
            f"pause ratio {pause_ratio:.1f}% > {args.max_pause_ratio:.1f}%"
        )
    if rate < args.min_rate:
        failures.append(f"speech rate {rate:.2f} w/s < {args.min_rate:.2f} w/s")

    if gaps:
        print(f"\nLongest gaps (top {min(args.list_gaps, len(gaps))}):")
        for gap in sorted(gaps, key=lambda item: item["duration"], reverse=True)[: args.list_gaps]:
            feature_text = ""
            if gap.get("features") is not None:
                feature_text = (
                    f" | {describe_gap(gap['features'])}"
                    f" ({gap['features']['rms_db']:.1f} dB,"
                    f" centroid {gap['features']['centroid_hz']:.0f} Hz)"
                )
            print(
                f"  {gap['duration']:.2f}s at {gap['start']:.2f}-{gap['end']:.2f}"
                f" [{gap['before']} -> {gap['after']}]{feature_text}"
            )

    if failures:
        print("\nFAIL")
        for failure in failures:
            print(f"  - {failure}")
        sys.exit(1)
    print("\nPASS: pacing matches the reference profile")


if __name__ == "__main__":
    main()
