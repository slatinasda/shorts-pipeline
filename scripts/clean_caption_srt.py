#!/usr/bin/env python3
"""Clean caption SRT text for the Shorts style.

Rules:
- remove terminal punctuation at the end of each cue
- remove long dashes; between words they become the language comma
- keep commas and other punctuation inside the sentence
- remove quotation marks that would otherwise be left unmatched
- preserve `|` line breaks used by the 2-word layout

Punctuation and quote characters come from `languages/<code>.json` when a
language is detected or passed with `--language`.

Usage:
    python3 scripts/clean_caption_srt.py in.srt out.srt
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import language_rules as lang_rules


def clean_text(text: str, rules: dict) -> str:
    terminal = lang_rules.punctuation_chars(rules, "terminal")
    quotes = lang_rules.punctuation_chars(rules, "quotes")
    dashes = lang_rules.punctuation_chars(rules, "dashes")
    comma = str((rules.get("punctuation") or {}).get("comma", ", "))

    text = text.replace(">>", " ")
    if dashes:
        dash_class = re.escape(dashes)
        # Long dash between words -> language comma; elsewhere -> space.
        text = re.sub(
            rf"(?<=\w)\s*[{dash_class}]\s*(?=\w)", comma, text
        )
        text = re.sub(rf"\s*[{dash_class}]\s*", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    for char in quotes:
        text = text.replace(char, "")

    if terminal:
        terminal_class = re.escape(terminal)
        closing = re.escape("'’)]" + quotes)
        text = re.sub(
            rf"[\s]*[{terminal_class}]+[\s{closing}]*$", "", text
        )
        text = re.sub(rf"\s+([{terminal_class}])", r"\1", text)
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_srt(path: Path, separator: str = " "):
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = [line for line in block.split("\n") if line.strip()]
        if len(lines) < 3:
            continue
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue
        text = separator.join(lines[timing_index + 1 :]).strip()
        if text:
            cues.append((lines[0], lines[timing_index], text))
    return cues


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--language",
        help="Language code for languages/<code>.json; auto-detected if omitted.",
    )
    args = parser.parse_args()

    sample = lang_rules.read_srt_text(args.input)
    language_code, rules, language_source = lang_rules.resolve_language(
        args.input, text=sample, language=args.language
    )
    if language_code:
        print(f"Language rules: {language_code} ({language_source})")
    else:
        print("Language rules: neutral (no matching language file)")

    separator = str(rules.get("word_separator", " "))
    cues = parse_srt(args.input, separator)
    blocks = []
    for number, timing, text in cues:
        cleaned = clean_text(text, rules)
        if not cleaned:
            continue
        blocks.append(f"{len(blocks) + 1}\n{timing}\n{cleaned}\n")
    args.output.write_text("\n".join(blocks), encoding="utf-8")
    lang_rules.write_lang_sidecar(args.output, language_code)
    print(f"Wrote {args.output} ({len(blocks)} cues)")


if __name__ == "__main__":
    main()
