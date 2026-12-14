# Language rules

`group_word_srt.py` is language-neutral by default. Language-specific scoring
lives in this folder as `<code>.json`, using the same two-letter code as
Whisper.

## Schema

```json
{
  "language": "xx",
  "name": "Language name",
  "bad_end": ["WORD_A", "WORD_B"],
  "bad_start": ["WORD_C"],
  "abbrev": ["ABBR."],
  "merge_pairs": [["LEFT", "RIGHT", "FUSED"]]
}
```

- `bad_end`: function words that should not end a grouped cue.
- `bad_start`: function words that should not start a grouped cue.
- `abbrev`: punctuation-ending tokens that are not sentence ends.
- `merge_pairs`: repair a token that Whisper split across two cues.

All fields are optional.

## How the language is selected

`group_word_srt.py` resolves rules in this order:

1. `--language <code>` if given.
2. The `language` field in a sibling `<stem>.json` written by Whisper.
   For example, `clip.srt` looks for `clip.json`.
3. A sibling `<stem>.lang` file containing the language code.
4. The best text match against the available `languages/*.json` files.
5. Neutral defaults if no language matches.

An explicit `--config` file and CLI flags are merged on top of the selected
language rules.

## Adding a language

Copy the schema above to `languages/<code>.json` and fill the lists from a
representative sample of that language. Run `group_word_srt.py` on a short
sample and inspect the resulting cue breaks before using it on a full project.
