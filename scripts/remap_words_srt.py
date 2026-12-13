#!/usr/bin/env python3
"""Remap an existing clip-relative word SRT through an EDL change.

Use this when the word SRT contains manual wording fixes that must survive a
pause trim or an assembly change. The source SRT is not used: every word's
clip time is converted back to source time with the old EDL, then forward to
the new clip with the new EDL.

Example:
    python3 scripts/remap_words_srt.py \
        --old-edl archive/pre-trim/my-short.tracked.edl.json \
        --old-words archive/pre-trim/my-short.words.srt \
        --new-edl renders/my-short/my-short.tracked.edl.json \
        --out renders/my-short/my-short.words.srt
"""

from __future__ import annotations

import argparse
from pathlib import Path

from build_words_from_edl import (
    EPS,
    audio_chunks,
    fmt_time,
    load_edl,
    parse_srt,
)


def chunk_at_source(chunks: list[dict[str, float]], source_time: float) -> int | None:
    for index, chunk in enumerate(chunks):
        if chunk["in"] - EPS <= source_time <= chunk["out"] + EPS:
            return index
    return None


def chunk_at_clip(chunks: list[dict[str, float]], clip_time: float) -> int | None:
    for index, chunk in enumerate(chunks):
        start = chunk["offset"]
        end = chunk["offset"] + chunk["duration"]
        if start - EPS <= clip_time <= end + EPS:
            return index
    return None


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Remap a clip-relative word SRT through an EDL change."
    )
    parser.add_argument("--old-edl", type=Path, required=True)
    parser.add_argument("--old-words", type=Path, required=True)
    parser.add_argument("--new-edl", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    old_chunks = audio_chunks(load_edl(args.old_edl))
    new_chunks = audio_chunks(load_edl(args.new_edl))
    old_words = parse_srt(args.old_words)

    mapped: list[dict[str, object]] = []
    dropped: list[str] = []
    for word in old_words:
        old_start = float(word["start"])
        old_end = float(word["end"])
        midpoint = (old_start + old_end) / 2
        old_index = chunk_at_clip(old_chunks, midpoint)
        if old_index is None:
            # The midpoint may be just outside the chunk edge; use the chunk
            # that contains most of the word.
            overlaps = [
                (
                    max(0.0, min(old_end, chunk["out"]) - max(old_start, chunk["in"])),
                    index,
                )
                for index, chunk in enumerate(old_chunks)
            ]
            overlaps = [item for item in overlaps if item[0] > EPS]
            if not overlaps:
                dropped.append(word["text"])
                continue
            old_index = max(overlaps)[1]

        old_chunk = old_chunks[old_index]
        source_start = old_chunk["in"] + (old_start - old_chunk["offset"])
        source_end = old_chunk["in"] + (old_end - old_chunk["offset"])
        new_index = chunk_at_source(new_chunks, (source_start + source_end) / 2)
        if new_index is None:
            overlaps = [
                (
                    max(
                        0.0,
                        min(source_end, chunk["out"]) - max(source_start, chunk["in"]),
                    ),
                    index,
                )
                for index, chunk in enumerate(new_chunks)
            ]
            overlaps = [item for item in overlaps if item[0] > EPS]
            if not overlaps:
                dropped.append(word["text"])
                continue
            new_index = max(overlaps)[1]

        new_chunk = new_chunks[new_index]
        clip_start = new_chunk["offset"] + (source_start - new_chunk["in"])
        clip_end = new_chunk["offset"] + (source_end - new_chunk["in"])
        clip_start = min(
            max(clip_start, new_chunk["offset"]),
            new_chunk["offset"] + new_chunk["duration"],
        )
        clip_end = min(
            max(clip_end, new_chunk["offset"]),
            new_chunk["offset"] + new_chunk["duration"],
        )
        if clip_end - clip_start <= 0.005:
            dropped.append(word["text"])
            continue
        mapped.append(
            {
                "start": clip_start,
                "end": clip_end,
                "text": word["text"],
            }
        )

    if not mapped:
        raise SystemExit("No words mapped into the new EDL")
    mapped.sort(key=lambda item: (float(item["start"]), float(item["end"])))
    blocks = [
        f"{index}\n{fmt_time(float(item['start']))} --> "
        f"{fmt_time(float(item['end']))}\n{item['text']}\n"
        for index, item in enumerate(mapped, 1)
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(blocks), encoding="utf-8")

    print(f"Old EDL: {args.old_edl}")
    print(f"Old words: {args.old_words} ({len(old_words)} cues)")
    print(f"New EDL: {args.new_edl} ({len(new_chunks)} chunks)")
    print(f"Mapped: {len(mapped)} cues")
    if dropped:
        print(f"WARNING: dropped {len(dropped)} cue(s): {', '.join(dropped[:10])}")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
