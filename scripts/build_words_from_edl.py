#!/usr/bin/env python3
"""Build a clip-relative word SRT from a source SRT and an EDL.

The EDL can contain several ``audio_chunks``. Each chunk keeps its source time
range and contributes a consecutive clip offset. Source cues are mapped into
that assembled timeline, so this works after pauses have been trimmed or after
the EDL has been split into many pieces.

Example:
    python3 scripts/build_words_from_edl.py \
        --edl renders/my-short/my-short.tracked.edl.json \
        --srt episode.srt \
        --out renders/my-short/my-short.words.srt

The output is one cue per source cue. If the source SRT is already word-level,
the output is word-level. If it is sentence-level, run
``make_words_from_srt.py`` first or split the cue text before caption building.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import language_rules as lang_rules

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


def fmt_time(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, rem = divmod(milliseconds, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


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


def load_edl(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"EDL not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit("EDL root must be a JSON object")
    return data


def audio_chunks(edl: dict[str, Any]) -> list[dict[str, float]]:
    raw_chunks = edl.get("audio_chunks") or []
    if not raw_chunks:
        raise SystemExit("EDL must contain at least one audio_chunks entry")
    chunks: list[dict[str, float]] = []
    offset = 0.0
    for index, raw in enumerate(raw_chunks, 1):
        if not isinstance(raw, dict):
            raise SystemExit(f"audio_chunks[{index}] must be an object")
        start = parse_time(raw.get("in"), f"audio_chunks[{index}].in")
        end = parse_time(raw.get("out"), f"audio_chunks[{index}].out")
        if end <= start:
            raise SystemExit(f"audio_chunks[{index}]: out must be after in")
        chunks.append(
            {
                "in": start,
                "out": end,
                "duration": end - start,
                "offset": offset,
            }
        )
        offset += end - start
    return chunks


def map_cue(
    cue: dict[str, Any], chunks: list[dict[str, float]]
) -> tuple[float, float, int, float] | None:
    """Map one source cue to the assembled timeline.

    Returns ``(clip_start, clip_end, chunk_index, overlap)`` or ``None`` when
    the cue lies outside every selected chunk.
    """
    best: tuple[float, int] | None = None
    for index, chunk in enumerate(chunks):
        overlap = max(
            0.0,
            min(cue["end"], chunk["out"]) - max(cue["start"], chunk["in"]),
        )
        if overlap <= EPS:
            continue
        if best is None or overlap > best[0]:
            best = (overlap, index)
    if best is None:
        return None
    overlap, index = best
    chunk = chunks[index]
    source_start = max(cue["start"], chunk["in"])
    source_end = min(cue["end"], chunk["out"])
    clip_start = chunk["offset"] + (source_start - chunk["in"])
    clip_end = chunk["offset"] + (source_end - chunk["in"])
    clip_start = min(max(clip_start, chunk["offset"]), chunk["offset"] + chunk["duration"])
    clip_end = min(max(clip_end, chunk["offset"]), chunk["offset"] + chunk["duration"])
    if clip_end - clip_start <= 0.005:
        return None
    return clip_start, clip_end, index, overlap


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Map a source word SRT onto an EDL's assembled timeline."
    )
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument("--srt", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    edl = load_edl(args.edl)
    chunks = audio_chunks(edl)
    cues = parse_srt(args.srt)
    total_duration = sum(chunk["duration"] for chunk in chunks)

    mapped: list[dict[str, Any]] = []
    clipped: list[str] = []
    for cue in cues:
        result = map_cue(cue, chunks)
        if result is None:
            continue
        clip_start, clip_end, index, overlap = result
        mapped.append(
            {
                "start": clip_start,
                "end": clip_end,
                "text": cue["text"],
                "chunk": index + 1,
            }
        )
        source_length = cue["end"] - cue["start"]
        if overlap + 0.02 < source_length:
            clipped.append(
                f"{fmt_time(cue['start'])}-{fmt_time(cue['end'])} "
                f"{cue['text']!r} (only {overlap:.3f}s of {source_length:.3f}s)"
            )

    if not mapped:
        raise SystemExit("No source cues map into this EDL")

    mapped.sort(key=lambda cue: (cue["start"], cue["end"]))
    blocks = [
        f"{index}\n{fmt_time(cue['start'])} --> {fmt_time(cue['end'])}\n{cue['text']}\n"
        for index, cue in enumerate(mapped, 1)
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(blocks), encoding="utf-8")
    sample = " ".join(cue["text"] for cue in cues)
    language_code, _, _ = lang_rules.resolve_language(args.srt, text=sample)
    lang_rules.write_lang_sidecar(args.out, language_code)

    first = mapped[0]["start"]
    last = mapped[-1]["end"]
    print(f"EDL: {args.edl}")
    print(f"SRT: {args.srt} ({len(cues)} cues)")
    print(f"Chunks: {len(chunks)}, assembled duration {total_duration:.3f}s")
    print(f"Mapped: {len(mapped)} cues; first at {first:.3f}s, last ends {last:.3f}s")
    if first > 0.15:
        print(f"WARNING: first word starts {first:.3f}s into the clip")
    if total_duration - last > 0.20:
        print(f"WARNING: {total_duration - last:.3f}s of tail after the last word")
    if clipped:
        print(f"WARNING: {len(clipped)} cue(s) touch a cut boundary:")
        for line in clipped[:12]:
            print(f"  {line}")
        if len(clipped) > 12:
            print(f"  ... and {len(clipped) - 12} more")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
