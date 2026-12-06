#!/usr/bin/env python3
"""Group a one-word-per-cue SRT into cues that fit a two-line Shorts layout.

The input is the SRT produced by `./transcribe.sh ... -m 1`. The output keeps
the exact word timings but combines consecutive words into readable cues.
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_shorts_ass as shorts

BAD_END = {
    "и", "на", "в", "за", "от", "с", "да", "към", "пред", "че", "а", "но",
    "или", "по", "при", "без", "през", "е", "се", "си", "го", "не", "би",
}
BAD_START = {
    "и", "на", "в", "за", "от", "с", "да", "към", "пред", "че", "а", "но",
    "или", "по", "при", "без", "през", "е", "се", "си", "го",
}


def sentence_end(text: str) -> bool:
    return bool(re.search(r"[.!?…]$", text)) and text != "Т.е."


def format_srt_time(seconds: float) -> str:
    ms = round(seconds * 1000)
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(ms, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def apply_replacements(items, replacements):
    for old, new in replacements:
        for item in items:
            if item[0] == old:
                item[0] = new


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("srt", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--max-words", type=int, default=6)
    parser.add_argument(
        "--min-size",
        type=int,
        default=int(shorts.BASE_FONT_SIZE * 0.92),
        help=(
            "minimum font size for a grouped cue "
            f"(default: {int(shorts.BASE_FONT_SIZE * 0.92)})"
        ),
    )
    parser.add_argument("--max-pause", type=float, default=0.35)
    parser.add_argument("--max-duration", type=float, default=2.8)
    parser.add_argument(
        "--replace",
        action="append",
        default=[],
        metavar="OLD=NEW",
        help="rename a token before grouping (repeatable)",
    )
    args = parser.parse_args()

    output = args.out or args.srt.with_suffix(".2line.srt")
    cues = shorts.parse_srt(args.srt)
    items = [[text, start, end] for start, end, text in cues]

    # Whisper can split "Т.е." into separate one-word cues.
    merged = []
    for item in items:
        if merged and merged[-1][0] == "Т" and item[0] == ".е.":
            merged[-1][0] = "Т.е."
            merged[-1][2] = item[2]
        else:
            merged.append(item)
    items = merged

    replacements = []
    for raw in args.replace:
        if "=" not in raw:
            parser.error(f"--replace expects OLD=NEW, got {raw!r}")
        old, new = raw.split("=", 1)
        replacements.append((old, new))
    apply_replacements(items, replacements)

    def fit_of(i, j):
        return shorts.fit_text(
            [x[0] for x in items[i:j]],
            shorts.BASE_FONT_SIZE,
            shorts.MAX_TEXT_WIDTH,
        )

    def valid(i, j):
        if j <= i or j - i > args.max_words:
            return False
        for k in range(i + 1, j):
            # Do not jump over a real pause.
            if items[k][1] - items[k - 1][2] > args.max_pause:
                return False
            # Do not merge across a sentence boundary.
            if sentence_end(items[k - 1][0]):
                return False
        if items[j - 1][2] - items[i][1] > args.max_duration:
            return False
        lines, size = fit_of(i, j)
        return size >= args.min_size and len(lines) <= 2

    def score(i, j):
        group = items[i:j]
        n = j - i
        duration = group[-1][2] - group[0][1]
        last = group[-1][0]
        first = group[0][0]
        lines, size = fit_of(i, j)
        value = 10 * n
        if len(lines) == 2:
            value += 8
        if n == 1:
            value -= 6
        if n >= 4:
            value += 2
        if duration < 0.45:
            value -= 8
        elif 0.8 <= duration <= 2.2:
            value += 4
        elif duration > 2.4:
            value -= 5
        if sentence_end(last):
            value += 12
        elif re.search(r"[,;:]$", last):
            value += 5
        if last.lower() in BAD_END:
            value -= 10
        if first.lower() in BAD_START:
            value -= 8
        if j < len(items) and items[j][1] - group[-1][2] > 0.25:
            value += 5
        if size < shorts.BASE_FONT_SIZE:
            value -= (shorts.BASE_FONT_SIZE - size) * 0.3
        return value

    grouped = []
    i = 0
    while i < len(items):
        best = None
        for j in range(i + 1, min(len(items), i + args.max_words) + 1):
            if not valid(i, j):
                continue
            value = score(i, j)
            if best is None or value > best[0]:
                best = (value, j)
        j = best[1] if best else i + 1
        grouped.append(items[i:j])
        i = j

    blocks = []
    for index, group in enumerate(grouped, start=1):
        text = " ".join(item[0] for item in group)
        blocks.append(
            f"{index}\n"
            f"{format_srt_time(group[0][1])} --> {format_srt_time(group[-1][2])}\n"
            f"{text}\n"
        )

    output.write_text("\n".join(blocks), encoding="utf-8")
    print(f"Wrote {output} ({len(grouped)} cues)")

    from collections import Counter

    word_counts = Counter(len(group) for group in grouped)
    # Report the layout size the ASS generator will use for each cue.
    layout_sizes = Counter()
    for group in grouped:
        _, size = shorts.fit_text(
            [item[0] for item in group],
            shorts.BASE_FONT_SIZE,
            shorts.MAX_TEXT_WIDTH,
        )
        layout_sizes[size] += 1
    print("words per cue:", dict(sorted(word_counts.items())))
    print("layout sizes:", dict(sorted(layout_sizes.items())))


if __name__ == "__main__":
    main()
