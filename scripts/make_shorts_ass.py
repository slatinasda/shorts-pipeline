#!/usr/bin/env python3
"""Convert an SRT into a bold, centred, word-chunked ASS for vertical Shorts.

Requires Pillow for font measurement:
    python3 -m pip install -r requirements.txt

Roboto and the small Noto Sans Arabic, Devanagari, and Thai families are
bundled in ./fonts. Pass --font-path, or set SHORTS_FONT_PATH, to override
the bundled font. CJK families resolve through fontconfig.

Default use (133 px, Roboto Bold, orange active word):
    python3 make_shorts_ass.py video.2line.srt video.highlight.ass \
        --word-srt video.srt

Larger classic variant (156 px, Roboto Black, no highlight):
    python3 make_shorts_ass.py video.2line.srt video.shorts.ass \
        --size 156 --font-name "Roboto Black" --no-bold \
        --outline 8 --shadow 4 --no-highlight

The SRT is the source of truth. Cue timing and text are preserved; words are
only wrapped inside each cue.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PIL import ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import language_rules as lang_rules

WIDTH = 1080
HEIGHT = 1920

PROJECT_DIR = Path(__file__).resolve().parent
FONT_DIR = PROJECT_DIR / "fonts"
if not FONT_DIR.exists():
    # Support scripts/ next to a root-level fonts/ directory.
    FONT_DIR = PROJECT_DIR.parent / "fonts"

BUNDLED_FONT_FILES = {
    ("roboto", "regular"): "Roboto-Regular.ttf",
    ("roboto", "bold"): "Roboto-Bold.ttf",
    ("roboto", "black"): "Roboto-Black.ttf",
    # The "Roboto Black" family only ships a single black weight.
    ("roboto black", "regular"): "Roboto-Black.ttf",
    ("roboto black", "bold"): "Roboto-Black.ttf",
    ("roboto black", "black"): "Roboto-Black.ttf",
    ("noto sans arabic", "regular"): "NotoSansArabic-Regular.ttf",
    ("noto sans arabic", "bold"): "NotoSansArabic-Bold.ttf",
    ("noto sans devanagari", "regular"): "NotoSansDevanagari-Regular.ttf",
    ("noto sans devanagari", "bold"): "NotoSansDevanagari-Bold.ttf",
    ("noto sans thai", "regular"): "NotoSansThai-Regular.ttf",
    ("noto sans thai", "bold"): "NotoSansThai-Bold.ttf",
}

FONT_NAME = "Roboto"
BASE_FONT_SIZE = 133
MAX_TEXT_WIDTH = 1020
MIN_FONT_SIZE = 96
POS_X = 540
POS_Y = 1520
SCALE_X = 78
DEFAULT_OUTLINE = 6
DEFAULT_SHADOW = 3

DEFAULT_TEXT_COLOR = "&H00FFFFFF&"
DEFAULT_ACTIVE_COLOR = "&H0000A5FF&"  # orange


def bundled_font(name: str) -> Optional[str]:
    """Return the matching font in ./fonts, if the project ships one."""
    family, sep, style = name.partition(":")
    family = family.strip().lower()
    style = style.strip().lower() if sep else "regular"
    filename = BUNDLED_FONT_FILES.get((family, style))
    if filename:
        path = FONT_DIR / filename
        if path.exists():
            return str(path)
    return None


def resolve_font(name: str) -> str:
    """Find a font file: project fonts, then fontconfig.

    Order: SHORTS_FONT_PATH, the bundled fonts/ directory, then fc-match.
    """
    override = os.environ.get("SHORTS_FONT_PATH")
    if override:
        if not os.path.exists(override):
            raise SystemExit(f"SHORTS_FONT_PATH does not exist: {override}")
        return override

    bundled = bundled_font(name)
    if bundled:
        return bundled

    try:
        result = subprocess.run(
            ["fc-match", "-f", "%{file}\n", name],
            capture_output=True,
            text=True,
            check=True,
        )
        path = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
    except (OSError, subprocess.CalledProcessError):
        path = ""

    if path and os.path.exists(path):
        return path

    raise SystemExit(
        f"Could not find font {name!r}. Add it to {FONT_DIR}, install it, "
        "pass --font-path, or set SHORTS_FONT_PATH to a .ttf/.otf file."
    )


FONT_PATH = resolve_font(f"{FONT_NAME}:bold")
WORD_SEPARATOR = " "
UPPERCASE = True


def styled(text: str) -> str:
    return text.upper() if UPPERCASE else text


def join_words(words) -> str:
    return WORD_SEPARATOR.join(words)


def parse_srt(path: Path):
    raw = path.read_text(encoding="utf-8-sig")
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    cues = []
    for block in re.split(r"\n\s*\n", raw):
        lines = [line for line in block.split("\n") if line.strip()]
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue
        match = re.search(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)",
            lines[timing_index],
        )
        if not match:
            continue
        g = [int(value) for value in match.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text = WORD_SEPARATOR.join(lines[timing_index + 1 :]).strip()
        text = re.sub(r"<[^>]*>", "", text)
        text = text.replace("\\", "/").replace("{", "(").replace("}", ")")
        text = re.sub(r"\s+", " ", text)
        if text:
            cues.append((start, end, text))
    return cues


def ass_time(seconds: float) -> str:
    centiseconds = round(seconds * 100)
    hours, rem = divmod(centiseconds, 360000)
    minutes, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def normalize_word(text: str) -> str:
    return re.sub(r"[^\w]+", "", text.lower(), flags=re.UNICODE)


def ass_color(value: str) -> str:
    value = value.strip()
    if not value.startswith("&H"):
        value = "&H" + value
    if not value.endswith("&"):
        value += "&"
    return value


def parse_word_timings(path: Path, rules: dict | None = None):
    """Read a one-word-per-cue SRT into [(word, start, end), ...]."""
    words = []
    for start, end, text in parse_srt(path):
        tokens = lang_rules.tokenize(text, rules) if rules else text.split()
        if not tokens:
            continue
        if len(tokens) == 1:
            words.append((tokens[0], start, end))
        else:
            share = (end - start) / len(tokens)
            for index, token in enumerate(tokens):
                words.append(
                    (token, start + share * index, start + share * (index + 1))
                )
    return words


def align_word_timings(cue_words, word_list, cursor):
    """Map a grouped cue's words onto the next contiguous word timings."""
    count = len(cue_words)
    if not count:
        return [], cursor

    if cursor + count <= len(word_list):
        candidate = word_list[cursor : cursor + count]
        if all(
            normalize_word(cue_words[i]) == normalize_word(candidate[i][0])
            for i in range(count)
        ):
            return [(item[1], item[2]) for item in candidate], cursor + count

    # Tolerate small text corrections by searching forward.
    timings = []
    search_from = cursor
    for word in cue_words:
        target = normalize_word(word)
        found = None
        for index in range(search_from, min(len(word_list), search_from + 30)):
            if normalize_word(word_list[index][0]) == target:
                found = index
                break
        if found is None:
            return None, cursor
        timings.append((word_list[found][1], word_list[found][2]))
        search_from = found + 1
    return timings, search_from


def interpolate_timings(words, start, end):
    """Fallback word timing inside a cue, weighted by word length."""
    weights = [max(len(normalize_word(word)), 1) for word in words]
    total = sum(weights)
    current = start
    timings = []
    for weight in weights:
        duration = (end - start) * weight / total
        timings.append((current, current + duration))
        current += duration
    if timings:
        timings[-1] = (timings[-1][0], end)
    return timings


def wrap_word_groups(words, font, max_width, words_per_line=0):
    """Return line groups as word indices, or None if more than 2 lines.

    If words_per_line is > 0, force that many words per rendered line
    (still capped at two lines). This is useful for the "two words per
    line" Shorts look.
    """
    if not words:
        return []
    if words_per_line and words_per_line > 0:
        groups = [
            list(range(i, min(i + words_per_line, len(words))))
            for i in range(0, len(words), words_per_line)
        ]
        if len(groups) > 2:
            return None
        for group in groups:
            text = styled(join_words(words[i] for i in group))
            if font.getlength(text) * SCALE_X / 100 > max_width:
                return None
        return groups
    text = styled(join_words(words))
    if font.getlength(text) * SCALE_X / 100 <= max_width:
        return [list(range(len(words)))]

    best = None
    for split in range(1, len(words)):
        first = styled(join_words(words[:split]))
        second = styled(join_words(words[split:]))
        first_width = font.getlength(first) * SCALE_X / 100
        second_width = font.getlength(second) * SCALE_X / 100
        if first_width <= max_width and second_width <= max_width:
            score = max(first_width, second_width)
            if best is None or score < best[0]:
                best = (
                    score,
                    [list(range(0, split)), list(range(split, len(words)))],
                )
    return best[1] if best else None


def fit_word_groups(words, base_size, max_width, words_per_line=0):
    size = base_size
    while size >= MIN_FONT_SIZE:
        font = ImageFont.truetype(FONT_PATH, size)
        groups = wrap_word_groups(words, font, max_width, words_per_line)
        if groups is not None:
            return groups, size
        size -= 2
    return [[index] for index in range(len(words))], MIN_FONT_SIZE


def build_highlight_body(words, groups, active_index, active_color, text_color):
    lines = []
    for group in groups:
        parts = []
        for index in group:
            word = styled(words[index])
            if index == active_index:
                parts.append(rf"{{\c{active_color}}}{word}{{\c{text_color}}}")
            else:
                parts.append(word)
        lines.append(join_words(parts))
    return r"\N".join(lines)


def wrap_text(words, font, max_width, words_per_line=0):
    if words_per_line and words_per_line > 0:
        lines = [
            styled(join_words(words[i : i + words_per_line]))
            for i in range(0, len(words), words_per_line)
        ]
        if len(lines) > 2:
            return None
        for line in lines:
            if font.getlength(line) * SCALE_X / 100 > max_width:
                return None
        return lines
    text = styled(join_words(words))
    if font.getlength(text) * SCALE_X / 100 <= max_width:
        return [text]

    best = None
    for i in range(1, len(words)):
        first = styled(join_words(words[:i]))
        second = styled(join_words(words[i:]))
        first_width = font.getlength(first) * SCALE_X / 100
        second_width = font.getlength(second) * SCALE_X / 100
        if first_width <= max_width and second_width <= max_width:
            score = max(first_width, second_width)
            if best is None or score < best[0]:
                best = (score, [first, second])
    return best[1] if best else None


def fit_text(words, base_size, max_width, words_per_line=0):
    size = base_size
    while size >= MIN_FONT_SIZE:
        font = ImageFont.truetype(FONT_PATH, size)
        lines = wrap_text(words, font, max_width, words_per_line)
        if lines:
            return lines, size
        size -= 2
    # Last resort: one word per line at the minimum size.
    return [styled(word) for word in words], MIN_FONT_SIZE


def main():
    global FONT_PATH, WORD_SEPARATOR, UPPERCASE

    parser = argparse.ArgumentParser()
    parser.add_argument("srt", type=Path)
    parser.add_argument("ass", type=Path, nargs="?")
    parser.add_argument("--size", type=int, default=BASE_FONT_SIZE)
    parser.add_argument("--max-width", type=int, default=MAX_TEXT_WIDTH)
    parser.add_argument(
        "--language",
        help="Language code for languages/<code>.json; auto-detected if omitted.",
    )
    parser.add_argument(
        "--font-name", default=None, help="ASS font family name (default: language font)"
    )
    parser.add_argument("--font-path", type=Path, help="explicit .ttf/.otf path")
    parser.add_argument(
        "--bold",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="use the bold face (default: on)",
    )
    parser.add_argument(
        "--outline", type=float, default=DEFAULT_OUTLINE, help="outline width"
    )
    parser.add_argument(
        "--shadow", type=float, default=DEFAULT_SHADOW, help="shadow depth"
    )
    parser.add_argument(
        "--word-srt",
        type=Path,
        help="one-word-per-cue SRT for exact active-word timing",
    )
    parser.add_argument(
        "--highlight-color",
        nargs="?",
        const=DEFAULT_ACTIVE_COLOR,
        default=DEFAULT_ACTIVE_COLOR,
        help=f"ASS color for the active word (default: {DEFAULT_ACTIVE_COLOR})",
    )
    parser.add_argument(
        "--no-highlight",
        action="store_true",
        help="disable active-word highlighting",
    )
    parser.add_argument(
        "--text-color",
        default=DEFAULT_TEXT_COLOR,
        help=f"ASS color for inactive words (default: {DEFAULT_TEXT_COLOR})",
    )
    parser.add_argument(
        "--words-per-line",
        type=int,
        default=0,
        help="force N words per rendered line (0 = auto-wrap; max 2 lines)",
    )
    parser.add_argument(
        "--break-marker",
        default="",
        help="treat this marker in the SRT text as a hard line break (e.g. '|')",
    )
    args = parser.parse_args()

    sample = lang_rules.read_srt_text(args.srt)
    language_code, rules, language_source = lang_rules.resolve_language(
        args.srt, text=sample, language=args.language
    )
    if language_code:
        print(f"Language rules: {language_code} ({language_source})")
    else:
        print("Language rules: neutral (no matching language file)")

    WORD_SEPARATOR = str(rules.get("word_separator", " "))
    UPPERCASE = bool(rules.get("uppercase", True))
    font_name = args.font_name or str(rules.get("font_name", FONT_NAME))

    if args.font_path:
        FONT_PATH = str(args.font_path)
        if not os.path.exists(FONT_PATH):
            parser.error(f"--font-path does not exist: {FONT_PATH}")
    else:
        pattern = f"{font_name}:bold" if args.bold else font_name
        FONT_PATH = resolve_font(pattern)

    bold_value = -1 if args.bold else 0

    output = args.ass or args.srt.with_suffix(".shorts.ass")
    cues = parse_srt(args.srt)
    highlight_color = None if args.no_highlight else ass_color(args.highlight_color)
    text_color = ass_color(args.text_color)
    word_list = (
        parse_word_timings(args.word_srt, rules) if args.word_srt else None
    )
    word_cursor = 0

    header = f"""[Script Info]
Title: {args.srt.stem} shorts captions
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
Timer: 100.0000

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Shorts,{font_name},{args.size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H8C000000,{bold_value},0,0,0,{SCALE_X},100,0,0,1,{args.outline:g},{args.shadow:g},2,60,60,400,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events = []
    sizes = {}
    for start, end, text in cues:
        hard_lines = None
        if args.break_marker:
            hard_lines = [line.strip() for line in text.split(args.break_marker)]
            hard_lines = [line for line in hard_lines if line]
            words = [
                token
                for line in hard_lines
                for token in lang_rules.tokenize(line, rules)
            ]
        else:
            words = lang_rules.tokenize(text, rules)
        if not words:
            continue

        if highlight_color:
            if hard_lines is not None:
                groups = []
                idx = 0
                for line in hard_lines:
                    n = len(lang_rules.tokenize(line, rules))
                    groups.append(list(range(idx, idx + n)))
                    idx += n
                size = args.size
                while size >= MIN_FONT_SIZE:
                    font = ImageFont.truetype(FONT_PATH, size)
                    if all(
                        font.getlength(styled(join_words([words[i] for i in group])))
                        * SCALE_X
                        / 100
                        <= args.max_width
                        for group in groups
                    ) and len(groups) <= 2:
                        break
                    size -= 2
                if len(groups) > 2:
                    # Fall back to auto-wrap if more than two hard lines.
                    groups, size = fit_word_groups(
                        words, args.size, args.max_width, args.words_per_line
                    )
            else:
                groups, size = fit_word_groups(
                    words, args.size, args.max_width, args.words_per_line
                )
            sizes[size] = sizes.get(size, 0) + 1
            size_tag = "" if size == args.size else rf"\fs{size}"

            timings = None
            if word_list is not None:
                timings, new_cursor = align_word_timings(words, word_list, word_cursor)
                if timings is not None:
                    word_cursor = new_cursor
            if timings is None or len(timings) != len(words):
                timings = interpolate_timings(words, start, end)

            for index in range(len(words)):
                word_start = max(timings[index][0], start)
                if index == 0:
                    event_start = start
                else:
                    event_start = word_start

                if index + 1 < len(timings):
                    event_end = timings[index + 1][0]
                else:
                    event_end = end
                event_end = min(max(event_end, event_start + 0.01), end)
                if event_start >= event_end:
                    continue

                if index == 0:
                    override = (
                        rf"{{\an2\pos({POS_X},{POS_Y})\fad(30,0){size_tag}"
                        rf"\fscy80\t(0,100,\fscx{SCALE_X * 1.01:g}\fscy101)"
                        rf"\t(100,160,\fscx{SCALE_X:g}\fscy100)}}"
                    )
                else:
                    override = rf"{{\an2\pos({POS_X},{POS_Y}){size_tag}}}"

                body = build_highlight_body(
                    words, groups, index, highlight_color, text_color
                )
                events.append(
                    f"Dialogue: 0,{ass_time(event_start)},{ass_time(event_end)},"
                    f"Shorts,,0,0,0,,{override}{body}"
                )
        else:
            if hard_lines is not None:
                lines = [styled(line) for line in hard_lines]
                size = args.size
            else:
                lines, size = fit_text(
                    words, args.size, args.max_width, args.words_per_line
                )
            sizes[size] = sizes.get(size, 0) + 1
            body = r"\N".join(lines)
            size_tag = "" if size == args.size else rf"\fs{size}"
            override = (
                rf"{{\an2\pos({POS_X},{POS_Y})\fad(30,0){size_tag}"
                rf"\fscy80\t(0,100,\fscx{SCALE_X * 1.01:g}\fscy101)"
                rf"\t(100,160,\fscx{SCALE_X:g}\fscy100)}}"
            )
            events.append(
                f"Dialogue: 0,{ass_time(start)},{ass_time(end)},"
                f"Shorts,,0,0,0,,{override}{body}"
            )

    output.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    print(
        f"Wrote {output} ({len(events)} events, {len(cues)} cues; sizes: {sizes})"
    )


if __name__ == "__main__":
    main()
