# Language rules

The caption pipeline is language-neutral by default. Language-specific rules
live in this folder as `<code>.json`, using the same two-letter code as
Whisper.

## Supported languages

Current files, in priority order:

`bg`, `en`, `es`, `pt`, `fr`, `de`, `it`, `id`, `vi`, `tr`, `ru`, `uk`, `hi`,
`ar`, `zh`, `ja`, `ko`, `th`.

All files except Chinese, Japanese, and Thai use whitespace word boundaries.
Hindi and Arabic have their own punctuation rules and bundled fonts. Chinese,
Japanese, and Thai use character/grapheme tokens because they are not
space-delimited; this is a timing/layout fallback, not full morphological word
segmentation. Arabic and other RTL languages use libass bidi/shaping with a
suitable font.

## Schema

```json
{
  "language": "xx",
  "name": "Language name",
  "scripts": ["latin"],
  "direction": "ltr",
  "uppercase": true,
  "tokenization": "whitespace",
  "word_separator": " ",
  "line_unit": "word",
  "max_units_per_line": 2,
  "font_name": "Noto Sans ...",
  "punctuation": {
    "terminal": ".!?…;:",
    "sentence_end": ".!?…",
    "quotes": "\"„“”«»",
    "dashes": "—–",
    "comma": ", "
  },
  "bad_end": ["WORD_A", "WORD_B"],
  "bad_start": ["WORD_C"],
  "abbrev": ["ABBR."],
  "merge_pairs": [["LEFT", "RIGHT", "FUSED"]],
  "detect_tokens": ["TOKEN_A"],
  "detect_chars": ["X"]
}
```

Fields:

- `scripts`: Unicode script names used to narrow language detection before
  vocabulary scoring. Supported names are `latin`, `cyrillic`, `arabic`,
  `devanagari`, `han`, `hiragana`, `katakana`, `hangul`, `thai`.
- `direction`: `ltr` or `rtl`.
- `uppercase`: whether caption styling should uppercase text.
- `tokenization`: `whitespace` or `characters`.
- `word_separator`: string inserted between tokens when rebuilding text.
- `line_unit`: `word` or `char`; `max_units_per_line` sets the default cap.
- `font_name`: font family passed to `make_shorts_ass.py` and used for width
  fitting. Arabic, Devanagari, and Thai families are bundled in `fonts/`;
  CJK families are resolved by `fc-match`.
- `punctuation`: characters used by `clean_caption_srt.py` and sentence
  boundary detection.
- `bad_end`, `bad_start`, `abbrev`, `merge_pairs`: grouping rules.
- `detect_tokens`, `detect_chars`: extra vocabulary/character cues for
  text-based language detection when Whisper JSON is not next to the SRT.

## How the language is selected

1. `--language <code>` if given.
2. The `language` field in a sibling `<stem>.json` written by Whisper.
   For example, `clip.srt` looks for `clip.json`.
3. A sibling `<stem>.lang` file containing the language code.
4. Script and vocabulary matching against the available `languages/*.json`
   files.
5. Neutral defaults if no language matches.

When a script writes a derived SRT (`words.srt`, `2line.srt`, `2word.srt`,
`cleaned.srt`), it writes a matching `.lang` sidecar so downstream scripts do
not need to detect the language again.

An explicit `--config` file and CLI flags are merged on top of the selected
language rules.

## Adding a language

Copy the schema above to `languages/<code>.json`, fill the lists from a
representative sample, and verify punctuation, font coverage, direction, and
tokenization. Run the pipeline on a short sample and inspect the resulting cue
breaks and rendered ASS before using it on a full project.
