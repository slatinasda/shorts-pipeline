#!/usr/bin/env python3
"""Re-group a caption SRT into short lines of at most two words.

Input:
  - a one-word-per-cue SRT (source of truth for timings)
  - a grouped SRT (cue text only; word order must match the word SRT)

Output:
  - an SRT where each cue is at most two rendered lines and each rendered
    line is at most two words (when they fit). Lines are separated with `|`
    so `make_shorts_ass.py --break-marker '|'` can preserve them exactly.

Use this after `group_word_srt.py` when you want the 2-words-per-line look
without letting the ASS auto-wrapper choose different line breaks.

Example:
  python3 make_2word_srt.py video.words.srt video.2line.srt \
      video.2word.srt --size 133
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import language_rules as lang_rules
import make_shorts_ass as shorts

DEFAULT_FONT = Path(__file__).resolve().parent / "fonts" / "Roboto-Bold.ttf"
if not DEFAULT_FONT.exists():
    DEFAULT_FONT = Path(__file__).resolve().parent.parent / "fonts" / "Roboto-Bold.ttf"
DEFAULT_SCALE = 0.78
DEFAULT_MAX_WIDTH = 1020
DEFAULT_SIZE = 133


def parse_srt(path: Path, separator: str = " "):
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
        text = separator.join(lines[2:]).strip()
        if text:
            cues.append((start, end, text))
    return cues


def fmt_time(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, rem = divmod(milliseconds, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def line_width(text: str, font, scale: float, rules: dict) -> float:
    return font.getlength(lang_rules.text_transform(text, rules)) * scale


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Regroup a caption SRT into at most 2 words per line."
    )
    parser.add_argument("words_srt", type=Path, help="one word per cue SRT")
    parser.add_argument("grouped_srt", type=Path, help="grouped cue SRT")
    parser.add_argument("out_srt", type=Path, help="output SRT with | line breaks")
    parser.add_argument(
        "--language",
        help="Language code for languages/<code>.json; auto-detected if omitted.",
    )
    parser.add_argument("--font", type=Path, help="explicit .ttf/.otf font path")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    parser.add_argument("--scale", type=float, default=DEFAULT_SCALE)
    parser.add_argument("--max-width", type=int, default=DEFAULT_MAX_WIDTH)
    parser.add_argument(
        "--max-words-per-line",
        type=int,
        default=None,
        help="hard cap on words or characters per rendered line",
    )
    args = parser.parse_args()

    sample = lang_rules.read_srt_text(args.words_srt)
    language_code, rules, language_source = lang_rules.resolve_language(
        args.words_srt, text=sample, language=args.language
    )
    if language_code:
        print(f"Language rules: {language_code} ({language_source})")
    else:
        print("Language rules: neutral (no matching language file)")

    separator = str(rules.get("word_separator", " "))
    max_units = args.max_words_per_line or int(
        rules.get("max_units_per_line", 2)
    )
    if args.font:
        font_path = args.font
    else:
        font_name = str(rules.get("font_name", "Roboto"))
        font_path = Path(shorts.resolve_font(f"{font_name}:bold"))
    if not font_path.exists():
        raise SystemExit(f"Font not found: {font_path}")

    font = ImageFont.truetype(str(font_path), args.size)
    words = parse_srt(args.words_srt, separator)
    grouped = parse_srt(args.grouped_srt, separator)

    word_index = 0
    output_cues = []
    one_word_lines = 0
    total_lines = 0
    max_width = 0.0
    widest = ""

    for cue_start, cue_end, cue_text in grouped:
        tokens = lang_rules.tokenize(cue_text, rules)
        group = words[word_index : word_index + len(tokens)]
        word_index += len(tokens)

        if len(group) != len(tokens):
            raise SystemExit(
                f"Word/group mismatch at {fmt_time(cue_start)}: "
                f"{len(tokens)} tokens in grouped cue, only {len(group)} words left"
            )

        # Build lines greedily. A line is closed when it reaches the unit cap
        # or when adding the next unit would exceed the max width.
        lines = []
        current = []
        for item in group:
            candidate = lang_rules.join_tokens(
                [x[2] for x in current] + [item[2]], rules
            )
            too_many = len(current) >= max_units
            too_wide = (
                line_width(candidate, font, args.scale, rules) > args.max_width
            )
            if current and (too_many or too_wide):
                lines.append(current)
                current = [item]
            else:
                current.append(item)
        if current:
            lines.append(current)

        # A cue can show at most two rendered lines.
        for index in range(0, len(lines), 2):
            cue_lines = lines[index : index + 2]
            start = cue_lines[0][0][0]
            end = cue_lines[-1][-1][1]
            text = "|".join(
                lang_rules.join_tokens([word[2] for word in line], rules)
                for line in cue_lines
            )
            output_cues.append((start, end, text))
            for line in cue_lines:
                total_lines += 1
                if len(line) == 1:
                    one_word_lines += 1
                candidate = lang_rules.join_tokens(
                    [word[2] for word in line], rules
                )
                width = line_width(candidate, font, args.scale, rules)
                if width > max_width:
                    max_width = width
                    widest = candidate

    if word_index != len(words):
        raise SystemExit(
            f"Not all words used: {word_index} of {len(words)}. "
            "The grouped SRT is probably missing cues."
        )

    blocks = []
    for index, (start, end, text) in enumerate(output_cues, 1):
        blocks.append(
            f"{index}\n{fmt_time(start)} --> {fmt_time(end)}\n{text}\n"
        )
    args.out_srt.write_text("\n".join(blocks), encoding="utf-8")
    lang_rules.write_lang_sidecar(args.out_srt, language_code)

    print(f"Wrote {args.out_srt} ({len(output_cues)} cues)")
    print(
        f"Lines: {total_lines}; one-word lines: {one_word_lines}; "
        f"max width: {max_width:.0f}px ({widest!r})"
    )
    if max_width > args.max_width:
        print(
            "WARNING: at least one line is wider than --max-width. "
            "Reduce --size or split that word manually."
        )


if __name__ == "__main__":
    main()
