#!/usr/bin/env python3
"""Make clip-relative word and grouped SRTs from an existing SRT.

Use this when you already have a translated/edited SRT and you do not want to
run Whisper. The script:

  1. selects the SRT cues inside a source interval;
  2. splits each cue into words and spreads the cue duration across the words;
  3. offsets the timings so the clip starts at 00:00:00,000;
  4. writes a one-word-per-cue SRT;
  5. writes a grouped SRT (max 4 words per cue) that respects the original cue
     boundaries.

The grouped SRT is the input for `make_2word_srt.py`, then `make_shorts_ass.py`.

Example:
  python3 make_words_from_srt.py \
      "episode.srt" \
      --start 00:08:36.989 --end 00:09:13.817 \
      --out-prefix ../renders/02_short/short2
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import language_rules as lang_rules


def parse_time(value: str) -> float:
    value = value.strip().replace(",", ".")
    parts = value.split(":")
    if len(parts) == 2:
        minutes, seconds = parts
        return int(minutes) * 60 + float(seconds)
    if len(parts) == 3:
        hours, minutes, seconds = parts
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    raise argparse.ArgumentTypeError(
        f"Expected HH:MM:SS.mmm or MM:SS.mmm, got {value!r}"
    )


def parse_srt(path: Path):
    raw = path.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", raw.strip())
    cues = []
    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip()]
        if len(lines) < 3:
            continue
        match = re.search(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*"
            r"(\d+):(\d+):(\d+)[,.](\d+)",
            lines[1],
        )
        if not match:
            continue
        values = [int(x) for x in match.groups()]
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
        text = " ".join(lines[2:]).strip()
        if text:
            cues.append((start, end, text))
    return cues


def fmt_time(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, rem = divmod(milliseconds, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build clip-relative word/grouped SRTs from an existing SRT."
    )
    parser.add_argument("srt", type=Path)
    parser.add_argument("--start", type=parse_time, required=True)
    parser.add_argument("--end", type=parse_time, required=True)
    parser.add_argument(
        "--out-prefix",
        type=Path,
        required=True,
        help="Output prefix, e.g. ../renders/02_short/short2",
    )
    parser.add_argument(
        "--language",
        help="Language code for languages/<code>.json; auto-detected if omitted.",
    )
    parser.add_argument(
        "--max-words",
        type=int,
        default=4,
        help="Max tokens per grouped cue (default: 4)",
    )
    args = parser.parse_args()

    if args.end <= args.start:
        raise SystemExit("--end must be after --start")

    all_cues = parse_srt(args.srt)
    cues = [
        cue
        for cue in all_cues
        if cue[0] >= args.start - 0.01 and cue[1] <= args.end + 0.01
    ]
    if not cues:
        raise SystemExit("No SRT cues found inside the requested interval")

    sample = " ".join(cue[2] for cue in cues)
    language_code, rules, language_source = lang_rules.resolve_language(
        args.srt, text=sample, language=args.language
    )
    if language_code:
        print(f"Language rules: {language_code} ({language_source})")
    else:
        print("Language rules: neutral (no matching language file)")

    words = []
    cue_groups = []
    for start, end, text in cues:
        tokens = lang_rules.tokenize(text, rules)
        if not tokens:
            continue
        share = (end - start) / len(tokens)
        group = []
        for index, token in enumerate(tokens):
            word_start = (start + share * index) - args.start
            word_end = (start + share * (index + 1)) - args.start
            item = (word_start, word_end, token)
            words.append(item)
            group.append(item)
        cue_groups.append(group)

    # Group within each original cue, max N words, balancing the remainder.
    groups = []
    for cue in cue_groups:
        n = len(cue)
        if n <= args.max_words:
            groups.append(cue)
            continue
        index = 0
        while index < n:
            remaining = n - index
            if remaining <= args.max_words:
                groups.append(cue[index:])
                break
            take = args.max_words
            if remaining - take == 1:
                take = max(args.max_words - 1, 1)
            groups.append(cue[index : index + take])
            index += take

    prefix = args.out_prefix
    prefix.parent.mkdir(parents=True, exist_ok=True)
    words_srt = prefix.with_suffix(".words.srt")
    grouped_srt = prefix.with_suffix(".2line.srt")

    word_blocks = []
    for index, (start, end, word) in enumerate(words, 1):
        word_blocks.append(
            f"{index}\n{fmt_time(start)} --> {fmt_time(end)}\n{word}\n"
        )
    words_srt.write_text("\n".join(word_blocks), encoding="utf-8")

    grouped_blocks = []
    for index, group in enumerate(groups, 1):
        start = group[0][0]
        end = group[-1][1]
        text = lang_rules.join_tokens([item[2] for item in group], rules)
        grouped_blocks.append(
            f"{index}\n{fmt_time(start)} --> {fmt_time(end)}\n{text}\n"
        )
    grouped_srt.write_text("\n".join(grouped_blocks), encoding="utf-8")
    lang_rules.write_lang_sidecar(words_srt, language_code)
    lang_rules.write_lang_sidecar(grouped_srt, language_code)

    print(f"Wrote {words_srt} ({len(words)} words)")
    print(f"Wrote {grouped_srt} ({len(groups)} cues, {args.end - args.start:.3f}s)")


if __name__ == "__main__":
    main()
