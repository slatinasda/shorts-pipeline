#!/usr/bin/env python3
"""Group a one-word-per-cue SRT into cues that fit a two-line Shorts layout.

The input is the SRT produced by `./transcribe.sh ... -m 1`. The output keeps
the exact word timings but combines consecutive words into readable cues.

Language-specific scoring is loaded from `languages/<code>.json`. The script
picks the language from `--language`, a sibling Whisper JSON file, a sibling
`.lang` file, or a text match against the available language files.

Explicit overrides are still available:

    --language "xx"               load languages/xx.json
    --config FILE                 extra JSON rules merged on top
    --bad-end "WORD1,WORD2"       words that should not end a group
    --bad-start "WORD1,WORD2"     words that should not start a group
    --abbrev "TOKEN1,TOKEN2"      punctuation-ending tokens that are not
                                  sentence ends
    --merge-pair "LEFT|RIGHT|FUSED"
                                  merge a token split into two cues; repeatable
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import language_rules as lang_rules
import make_shorts_ass as shorts


def parse_word_list(raw: str) -> set[str]:
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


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
        "--language",
        help="Language code for languages/<code>.json; auto-detected if omitted.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Extra JSON rules merged on top of the selected language file.",
    )
    parser.add_argument(
        "--bad-end",
        default="",
        help="Comma-separated words that should not end a grouped cue.",
    )
    parser.add_argument(
        "--bad-start",
        default="",
        help="Comma-separated words that should not start a grouped cue.",
    )
    parser.add_argument(
        "--abbrev",
        default="",
        help="Comma-separated punctuation-ending tokens that are not sentence ends.",
    )
    parser.add_argument(
        "--merge-pair",
        action="append",
        default=[],
        metavar="LEFT|RIGHT|FUSED",
        help="Merge two consecutive split tokens into one cue (repeatable).",
    )
    parser.add_argument(
        "--replace",
        action="append",
        default=[],
        metavar="OLD=NEW",
        help="rename a token before grouping (repeatable)",
    )
    args = parser.parse_args()

    output = args.out or args.srt.with_suffix(".2line.srt")
    sample = lang_rules.read_srt_text(args.srt)
    language_code, language_rules, language_source = lang_rules.resolve_language(
        args.srt, text=sample, language=args.language
    )
    if language_code:
        print(f"Language rules: {language_code} ({language_source})")
    else:
        print("Language rules: neutral (no matching language file)")

    config = lang_rules.load_json(args.config) if args.config else {}
    if args.config:
        lang_rules.validate_rules(config, str(args.config))
    rules = lang_rules.merge_rules(language_rules, config)
    bad_end = {str(word).lower() for word in rules.get("bad_end", [])}
    bad_start = {str(word).lower() for word in rules.get("bad_start", [])}
    abbrev = {str(token) for token in rules.get("abbrev", [])}
    bad_end |= parse_word_list(args.bad_end)
    bad_start |= parse_word_list(args.bad_start)
    abbrev |= {token.strip() for token in args.abbrev.split(",") if token.strip()}
    rules["abbrev"] = sorted(abbrev)

    shorts.FONT_PATH = shorts.resolve_font(
        f"{rules.get('font_name', 'Roboto')}:bold"
    )
    shorts.WORD_SEPARATOR = str(rules.get("word_separator", " "))
    shorts.UPPERCASE = bool(rules.get("uppercase", True))

    cues = shorts.parse_srt(args.srt)
    items = [[text, start, end] for start, end, text in cues]

    merge_pairs: list[tuple[str, str, str]] = []
    for raw in rules.get("merge_pairs", []):
        left, right, fused = (str(value) for value in raw)
        merge_pairs.append((left, right, fused))
    for raw in args.merge_pair:
        parts = raw.split("|")
        if len(parts) != 3:
            raise SystemExit(
                f"--merge-pair expects LEFT|RIGHT|FUSED, got {raw!r}"
            )
        merge_pairs.append((parts[0], parts[1], parts[2]))

    merged = []
    for item in items:
        merged_any = False
        for left, right, fused in merge_pairs:
            if merged and merged[-1][0] == left and item[0] == right:
                merged[-1][0] = fused
                merged[-1][2] = item[2]
                merged_any = True
                break
        if not merged_any:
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
            if lang_rules.sentence_end(items[k - 1][0], rules):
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
        if lang_rules.sentence_end(last, rules):
            value += 12
        elif re.search(r"[,;:]$", last):
            value += 5
        if last.lower() in bad_end:
            value -= 10
        if first.lower() in bad_start:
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
        text = lang_rules.join_tokens([item[0] for item in group], rules)
        blocks.append(
            f"{index}\n"
            f"{format_srt_time(group[0][1])} --> {format_srt_time(group[-1][2])}\n"
            f"{text}\n"
        )

    output.write_text("\n".join(blocks), encoding="utf-8")
    lang_rules.write_lang_sidecar(output, language_code)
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
