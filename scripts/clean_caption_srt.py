#!/usr/bin/env python3
"""Clean caption SRT text for the Shorts style.

Rules:
- remove terminal punctuation at the end of each cue (.,!?…;:)
- remove long dashes (em/en); between words they become a comma
- keep commas and other punctuation inside the sentence
- remove quotation marks that would otherwise be left unmatched
- preserve `|` line breaks used by the 2-word layout

Usage:
    python3 scripts/clean_caption_srt.py in.srt out.srt
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path


def clean_text(text: str) -> str:
    text = text.replace(">>", " ")
    # Long dash between words -> comma; elsewhere -> space.
    text = re.sub(r"(?<=\w)\s*[—–]\s*(?=\w)", ", ", text)
    text = re.sub(r"\s*[—–]\s*", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Quotation marks are dropped entirely (otherwise one side is left alone
    # after the terminal punctuation is removed).
    for ch in ('"', "„", "“", "”"):
        text = text.replace(ch, "")

    # Remove terminal punctuation and any closing brackets/quotes after it.
    text = re.sub(r"[\s]*[.,!?…;:]+[\s'’)\]]*$", "", text)
    # Tidy spaces around punctuation and doubled commas.
    text = re.sub(r"\s+([,.!?…;:])", r"\1", text)
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_srt(path: Path):
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = [line for line in block.split("\n") if line.strip()]
        if len(lines) < 3:
            continue
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue
        text = " ".join(lines[timing_index + 1 :]).strip()
        if text:
            cues.append((lines[0], lines[timing_index], text))
    return cues


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    cues = parse_srt(args.input)
    blocks = []
    for index, (number, timing, text) in enumerate(cues, 1):
        cleaned = clean_text(text)
        if not cleaned:
            continue
        blocks.append(f"{index}\n{timing}\n{cleaned}\n")
    args.output.write_text("\n".join(blocks), encoding="utf-8")
    print(f"Wrote {args.output} ({len(blocks)} cues)")


if __name__ == "__main__":
    main()
