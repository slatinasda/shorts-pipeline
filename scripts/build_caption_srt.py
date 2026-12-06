#!/usr/bin/env python3
"""Build clip-relative word and grouped SRTs from a source SRT + EDL.

This is the multi-segment companion to ``make_words_from_srt.py``. It reads the
``audio_chunks`` of an EDL, computes each chunk's offset in the final clip, and
maps the cues of an existing SRT into that timeline.

Optional cue overrides are useful when the SRT timings are close but not exact
(for example a translated SRT whose cue boundaries are late by a second):

    {
      "12": {"start_source": "00:01:02.500", "end_source": "00:01:05.000"},
      "13": {"start_source": "00:01:05.000", "end_source": "00:01:07.200"}
    }

Keys are SRT cue numbers (1-based). Values are source-relative times.

Example:
    python3 scripts/build_caption_srt.py \
        --srt episode.srt \
        --edl renders/my-short/my-short.edl.json \
        --out-prefix renders/my-short/my-short \
        --cue-map renders/my-short/cue_map.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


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


def parse_srt(path: Path) -> list[tuple[int, float, float, str]]:
    if not path.exists():
        raise SystemExit(f"SRT not found: {path}")
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = [line for line in block.split("\n") if line.strip()]
        if len(lines) < 3:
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
        start = (
            values[0] * 3600
            + values[1] * 60
            + values[2]
            + values[3] / 1000
        )
        end = (
            values[4] * 3600
            + values[5] * 60
            + values[6]
            + values[7] / 1000
        )
        text = " ".join(lines[timing_index + 1 :]).strip()
        if not text:
            continue
        try:
            number = int(lines[0])
        except ValueError:
            number = len(cues) + 1
        cues.append((number, start, end, text))
    if not cues:
        raise SystemExit(f"No cues found in {path}")
    return cues


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"{path} must contain a JSON object")
    return data


def build_offsets(edl: dict[str, Any]) -> list[dict[str, Any]]:
    raw_chunks = edl.get("audio_chunks") or []
    if not raw_chunks:
        raise SystemExit("EDL must contain at least one audio_chunks entry")
    chunks = []
    previous_offset = 0.0
    previous_duration = 0.0
    for index, raw in enumerate(raw_chunks, 1):
        start = parse_time(raw.get("in"), f"audio_chunks[{index}].in")
        end = parse_time(raw.get("out"), f"audio_chunks[{index}].out")
        if end <= start:
            raise SystemExit(f"audio_chunks[{index}]: out must be after in")
        if index > 1:
            join = raw.get("join") or {"type": "cut"}
            join_type = str(join.get("type", "cut")).lower()
            join_duration = (
                float(join.get("duration", 0.0)) if join_type == "acrossfade" else 0.0
            )
            offset = previous_offset + previous_duration - join_duration
        else:
            offset = 0.0
        chunks.append(
            {
                "index": index,
                "label": raw.get("label", f"A{index}"),
                "in": start,
                "out": end,
                "duration": end - start,
                "offset": offset,
            }
        )
        previous_offset = offset
        previous_duration = end - start
    return chunks


def find_chunk(
    chunks: list[dict[str, Any]], start: float, end: float, tolerance: float
) -> tuple[dict[str, Any] | None, str]:
    for chunk in chunks:
        if start >= chunk["in"] - tolerance and end <= chunk["out"] + tolerance:
            return chunk, "inside"
    for chunk in chunks:
        if end <= chunk["in"] or start >= chunk["out"]:
            continue
        return chunk, "overlap"
    return None, "outside"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build clip-relative word/grouped SRTs from a source SRT and EDL."
    )
    parser.add_argument("--srt", type=Path, required=True)
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument("--out-prefix", type=Path, required=True)
    parser.add_argument(
        "--cue-map",
        type=Path,
        help="Optional JSON object with per-cue source timing overrides.",
    )
    parser.add_argument("--max-words", type=int, default=4)
    parser.add_argument(
        "--weight",
        choices=["equal", "length"],
        default="equal",
        help="Distribute a cue's duration equally or by word length.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.05,
        help="Tolerance when deciding whether a cue is inside a chunk.",
    )
    parser.add_argument(
        "--clamp",
        action="store_true",
        help="Clamp overlapping cues to the chunk boundary instead of skipping.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print every skipped cue. By default only a short summary is shown.",
    )
    args = parser.parse_args()

    edl = load_json(args.edl)
    chunks = build_offsets(edl)
    cue_map = load_json(args.cue_map) if args.cue_map else {}

    total_duration = chunks[-1]["offset"] + chunks[-1]["duration"]
    print("Audio chunk offsets:")
    for chunk in chunks:
        print(
            f"  {chunk['label']:>4}  source {chunk['in']:.3f}–{chunk['out']:.3f}"
            f"  clip {chunk['offset']:.3f}–{chunk['offset'] + chunk['duration']:.3f}"
        )
    print(f"  total clip duration: {total_duration:.3f}s")

    cues = parse_srt(args.srt)
    words: list[tuple[float, float, str]] = []
    groups: list[list[tuple[float, float, str]]] = []
    used = 0
    skipped = []

    for number, start, end, text in cues:
        override = cue_map.get(str(number)) or cue_map.get(number)
        if override:
            start = parse_time(
                override.get("start_source", override.get("start")),
                f"cue {number} start",
            )
            end = parse_time(
                override.get("end_source", override.get("end")),
                f"cue {number} end",
            )
        chunk, state = find_chunk(chunks, start, end, args.tolerance)
        if chunk is None:
            skipped.append((number, start, end, "outside all chunks"))
            continue
        if state == "overlap" and not args.clamp:
            skipped.append(
                (number, start, end, f"spans chunk boundary ({chunk['label']})")
            )
            continue
        if state == "overlap" and args.clamp:
            start = max(start, chunk["in"])
            end = min(end, chunk["out"])

        clip_start = chunk["offset"] + (start - chunk["in"])
        clip_end = chunk["offset"] + (end - chunk["in"])
        if clip_end <= clip_start:
            skipped.append((number, start, end, "zero or negative clip duration"))
            continue

        tokens = text.split()
        if not tokens:
            continue
        weights = (
            [max(len(token), 1) for token in tokens]
            if args.weight == "length"
            else [1.0] * len(tokens)
        )
        total_weight = sum(weights)
        current = clip_start
        cue_words = []
        for token, weight in zip(tokens, weights):
            duration = (clip_end - clip_start) * weight / total_weight
            word_start = current
            word_end = current + duration
            item = (word_start, word_end, token)
            cue_words.append(item)
            words.append(item)
            current = word_end
        if cue_words:
            cue_words[-1] = (cue_words[-1][0], clip_end, cue_words[-1][2])

        n = len(cue_words)
        if n <= args.max_words:
            groups.append(cue_words)
        else:
            index = 0
            while index < n:
                remaining = n - index
                take = args.max_words
                if remaining - take == 1:
                    take = max(args.max_words - 1, 1)
                groups.append(cue_words[index : index + take])
                index += take
        used += 1

    if not words:
        raise SystemExit("No cues were mapped into the EDL timeline.")

    prefix = args.out_prefix
    prefix.parent.mkdir(parents=True, exist_ok=True)
    words_srt = prefix.with_suffix(".words.srt")
    grouped_srt = prefix.with_suffix(".2line.srt")

    word_blocks = [
        f"{index}\n{fmt_time(start)} --> {fmt_time(end)}\n{word}\n"
        for index, (start, end, word) in enumerate(words, 1)
    ]
    words_srt.write_text("\n".join(word_blocks), encoding="utf-8")

    grouped_blocks = []
    for index, group in enumerate(groups, 1):
        start = group[0][0]
        end = group[-1][1]
        group_text = " ".join(item[2] for item in group)
        grouped_blocks.append(
            f"{index}\n{fmt_time(start)} --> {fmt_time(end)}\n{group_text}\n"
        )
    grouped_srt.write_text("\n".join(grouped_blocks), encoding="utf-8")

    print(f"\nMapped {used}/{len(cues)} cues, skipped {len(skipped)}.")
    if skipped:
        show = skipped if args.verbose else skipped[:5]
        for number, start, end, reason in show:
            print(
                f"  skipped cue {number}: {fmt_time(start)}–{fmt_time(end)} ({reason})",
                file=__import__("sys").stderr,
            )
        if not args.verbose and len(skipped) > len(show):
            print(
                f"  … and {len(skipped) - len(show)} more; use --verbose to list them.",
                file=__import__("sys").stderr,
            )
    print(f"Wrote {words_srt} ({len(words)} words)")
    print(f"Wrote {grouped_srt} ({len(groups)} cues, {total_duration:.3f}s)")


if __name__ == "__main__":
    main()
