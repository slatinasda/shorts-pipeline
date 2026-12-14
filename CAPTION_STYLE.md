# Caption Style & Rules

Reusable workflow for turning a vertical video into styled, two-line ASS
captions.

> See also [`MEMORY.md`](MEMORY.md) for the full production workflow:
> choosing the moment, planning speaker-focused crops, cutting around camera
> angles, assembling with ffmpeg, transitions, and QA.

The caption tools live in `scripts/`. Run commands from the pipeline root or
from your project root; pass explicit input/output paths.

Generated media, SRTs, and ASS files are not committed to the template; use
the placeholders below for each new Short.

---

## 1. Project layout

```text
shorts-pipeline/
├── README.md
├── CAPTION_STYLE.md
├── MEMORY.md
├── TRANSITIONS.md
├── requirements.txt
├── transcribe.sh
├── fonts/
│   ├── LICENSE, OFL-Noto.txt
│   ├── Roboto-Regular.ttf, Roboto-Bold.ttf, Roboto-Black.ttf
│   ├── NotoSansArabic-Regular.ttf, NotoSansArabic-Bold.ttf
│   ├── NotoSansDevanagari-Regular.ttf, NotoSansDevanagari-Bold.ttf
│   └── NotoSansThai-Regular.ttf, NotoSansThai-Bold.ttf
└── scripts/
    ├── make_shorts_ass.py
    ├── group_word_srt.py
    ├── make_2word_srt.py
    ├── make_words_from_srt.py
    └── build_caption_srt.py
```

`transcribe.sh` uses `./venv` or `../venv` (a real venv or a symlink to one)
and falls back to `whisper` on `PATH`. It selects CUDA when available,
otherwise CPU. See [`README.md`](README.md) §2.2 for the CUDA/VRAM check and
the whisper.cpp fallback.

The Roboto faces used by the default and classic styles are bundled in
`fonts/`, together with the small Noto Sans Arabic, Devanagari, and Thai
families. The renderer only needs to be pointed at that directory
(`fontsdir=fonts` for ffmpeg, `--sub-fonts-dir=fonts` for mpv). CJK fonts are
resolved through fontconfig and are not bundled.

The caption scripts are generic; they take input/output paths on the command
line. `build_caption_srt.py` is the multi-segment EDL companion to
`make_words_from_srt.py`.

---

## 2. Primary command

First-time setup:

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt

# Or reuse an existing Whisper venv; `venv` is gitignored.
ln -s /path/to/whisper/venv venv
```

```bash
./transcribe.sh video.mp4 -l "<lang>" -m 1
```

- Replace `video.mp4` with the source clip.
- Replace `<lang>` with the language code you need.
- `-m 1` produces one word per SRT cue, which is the input for the grouping
  step.
- Whisper also writes `video.json`, `video.vtt`, `video.tsv`, and `video.txt`.

The JSON contains word timings, but the SRT is the source of truth for the
caption workflow. Do not regenerate timings from JSON unless you intentionally
want a fresh transcription.

---

## 3. TL;DR workflow

```bash
# 1. Word-level transcription
./transcribe.sh video.mp4 -l "<lang>" -m 1

# 2. Group one-word cues into two-line cues
python3 scripts/group_word_srt.py video.srt video.2line.srt

# 3. Force two words per rendered line (the Shorts look)
python3 scripts/make_2word_srt.py \
  video.srt video.2line.srt video.2line.optimized.srt --size 133

# 4. Render the styled ASS (defaults: 133 px, Roboto Bold, orange active word)
python3 scripts/make_shorts_ass.py \
  video.2line.optimized.srt video.highlight.ass \
  --word-srt video.srt --break-marker '|'

# 5. Preview
mpv video.mp4 --sub-file=video.highlight.ass --sub-fonts-dir=fonts

# 6. Burn
ffmpeg -i video.mp4 \
  -vf "ass=video.highlight.ass:fontsdir=fonts" \
  -c:v libx264 -crf 18 -preset slow -pix_fmt yuv420p \
  -c:a copy video-subbed.mp4
```

If you prefer 3–6 word cues without the 2-word constraint, skip step 3 and
render `video.2line.srt` directly.

Optional text fixes can be applied while grouping:

```bash
python3 scripts/group_word_srt.py video.srt video.2line.srt \
  --replace OLD=NEW \
  --replace OLD2=NEW2
```

---

## 4. Style specification

| Parameter | Value |
| :--- | :--- |
| Canvas | 1080 × 1920 |
| Script resolution | `PlayResX: 1080`, `PlayResY: 1920` |
| Font | `Roboto` (Bold) |
| Base font size | `133` |
| Horizontal scale | `78%` (`ScaleX=78`, `ScaleY=100`) |
| Text case | UPPERCASE (done by the generator) |
| Primary colour | white, `&H00FFFFFF` |
| Active word colour | orange, `&H0000A5FF&` (on by default) |
| Outline colour | black, `&H00000000` |
| Outline width | `6` |
| Shadow colour | black at ~45% alpha, `&H8C000000` |
| Shadow depth | `3` |
| Alignment | `2` = bottom centre |
| Position | `\pos(540,1520)` |
| Bottom safe area | 400 px (Shorts/Reels/TikTok UI) |
| Max text width | `1020 px` effective |
| Max lines per cue | `2` |
| Wrap style | `WrapStyle: 2` (manual `\N` only) |
| Scaled border/shadow | yes |
| YCbCr matrix | `TV.709` |

Exact style line:

```ass
Style: Shorts,Roboto,133,&H00FFFFFF,&H00FFFFFF,&H00000000,&H8C000000,-1,0,0,0,78,100,0,0,1,6,3,2,60,60,400,1
```

Event template:

```ass
Dialogue: 0,0:00:02.20,0:00:04.16,Shorts,,0,0,0,,{\an2\pos(540,1520)\fad(30,0)\fscy80\t(0,100,\fscx78.78\fscy101)\t(100,160,\fscx78\fscy100)}FIRST LINE\NSECOND LINE
```

### Why 78% horizontal scale?

At 133 px, Roboto Bold is still wide enough that long words can overflow a
1080 px frame if the text is not condensed. The 78% horizontal scale keeps
the longest words inside the frame while preserving the layout and safe area.
The scale was originally tuned at 156 px Roboto Black and remains unchanged.

A naturally condensed font can be used instead. Change `--font-name` and
re-measure; do not mix a condensed ASS font with the 78% scale blindly.

### Larger/classic variant

For the older heavier look, regroup with `--min-size 144` and use 156 px,
Roboto Black, a thicker outline, and no active-word highlight:

```bash
python3 scripts/group_word_srt.py video.srt video.classic.srt --min-size 144
python3 scripts/make_shorts_ass.py video.classic.srt video.2line.shorts.ass \
  --size 156 --font-name "Roboto Black" --no-bold \
  --outline 8 --shadow 4 --no-highlight
```

### Text cleanup (required)

- **No terminal punctuation at the end of a cue**: drop `. , ! ? … ; :` at the
  end of the rendered cue.
- **No long dashes**: drop em/en dashes (`—`, `–`). Between words, replace the
  dash with a comma; at the start of a line, just remove it.
- **Mid-sentence commas are allowed** and should be kept.
- Drop quotation marks that would be left unmatched after terminal punctuation
  is removed.
- Preserve `|` line breaks for the two-word layout.

Run the cleaner after the 2-word optimizer and before the ASS generator:

```bash
python3 scripts/clean_caption_srt.py \
  video.2line.optimized.srt video.2line.optimized.srt

python3 scripts/make_shorts_ass.py \
  video.2line.optimized.srt video.highlight.ass \
  --word-srt video.srt --break-marker '|'
```

The word SRT can keep its punctuation; the ASS generator matches words by
normalized text, and the displayed text comes from the optimized SRT.

---

## 5. Caption rhythm

Three valid styles:

1. **Classic 3-word style** — `-m 3`, no grouping pass. 1–3 words per cue.
2. **Two-line fill style** — `-m 1`, then `group_word_srt.py`. 2–6 words per
   cue, as long as the cue fits in two lines at ≥122 px.
3. **Two-word Shorts look** — `-m 1` → `group_word_srt.py` →
   `make_2word_srt.py`. Each rendered line has at most 2 words; each cue has
   at most 2 lines (max 4 words). Long pairs become one-word lines instead of
   shrinking the font.

Rules:

- Target **3–6 words** for the two-line fill style; hard maximum **6**.
- For the two-word look, target **2 words per line**; fall back to 1 word only
  when the pair is too wide at 133 px.
- Do not shrink below 133 px just to keep a pair together.
- Do not force more words into a cue if it would need a third line or drop
  below 122 px.
- 1-word cues are fine for long words and short list-item pauses.
- Do not force more words into a cue if it would need a third line or drop
  below 122 px.
- Break at natural phrase boundaries and punctuation.
- Keep names and fixed phrases together when possible.
- Avoid ending a cue on a conjunction/preposition (`and`, `to`, `of`, etc.)
  when a better boundary is available.
- A comma is a good split; a full stop is better.
- A pause longer than **0.35 s** is a cue boundary.
- Prefer cue durations of **0.8–2.2 s**; avoid going far beyond **2.8 s**.
- Keep short gaps where the speaker pauses; they read as breathing room.

---

## 6. Grouping algorithm

`group_word_srt.py` takes the `-m 1` SRT and combines consecutive word cues.

Defaults:

| Option | Default | Meaning |
| :--- | :---: | :--- |
| `--max-words` | 6 | hard cap per cue |
| `--min-size` | 122 | minimum font size for a grouped cue |
| `--max-pause` | 0.35 | pause in seconds that forces a break |
| `--max-duration` | 2.8 | maximum cue duration in seconds |
| `--replace OLD=NEW` | none | rename a token before grouping |

The grouper:

1. Merges one-word cues in order.
2. Stops before a pause longer than `--max-pause`.
3. Stops at sentence punctuation (`! ? . …`).
4. Stops if the cue would need more than two lines.
5. Stops if the cue would shrink below `--min-size`.
6. Stops at `--max-duration`.
7. Scores candidates to prefer two-line cues, punctuation boundaries, and
   natural starts/ends, then picks the best next break.
8. Keeps the first word's `start` and the last word's `end` exactly.
9. Writes a normal SRT; no line breaks are stored in the SRT.

The grouping and fit logic is language-agnostic. Language-specific rules live
in `languages/<code>.json`: function words, abbreviations, split-token
repairs, punctuation, case behavior, tokenization, line units, direction, and
font family. The script picks the language from `--language`, a sibling
Whisper JSON file, a sibling `.lang` file, or a script/text match against the
available language files. Extra overrides are available with `--config` or the
`--bad-end`, `--bad-start`, `--abbrev`, and `--merge-pair` flags.

---

## 7. Layout rules

- **Two rendered lines maximum.** Prefer one line when it fits.
- Break at word boundaries only.
- Balance line widths; avoid a very long first line and a one-word second line.
- Hard line break is `\N`; automatic wrapping is disabled.
- Keep the text block centred at `x = 540`.
- Anchor the bottom of the block at `y = 1520`:
  - 1-line cue: sits low, over the chest.
  - 2-line cue: grows upward, still below the chin.
- Keep the bottom **400 px** clear for platform UI.
- Do not use a filled box or banner; the outline plus shadow is enough.
- Avoid placing text over the eyes/face. If framing changes, lower `POS_Y`
  or reduce `--size`.

### Fitting rule

1. Try the whole cue on one line at the base size.
2. If it does not fit, try every split into two lines.
3. Pick the split with the smallest maximum line width.
4. If no two-line split fits, reduce the font size by 2 px and repeat.
5. Minimum size is 96 px.
6. If even that fails, fall back to one word per line (last resort only;
   split the cue in the SRT instead).

---

## 8. Animation rules

Pop-in:

```text
fade in:        30 ms
vertical scale: 80% at t=0 → 101% at t=100 ms → 100% at t=160 ms
horizontal:     78% at t=0 → 78.78% at t=100 ms → 78% at t=160 ms
fade out:       none
```

Override:

```ass
{\an2\pos(540,1520)\fad(30,0)\fscy80\t(0,100,\fscx78.78\fscy101)\t(100,160,\fscx78\fscy100)}
```

### Critical detail when using `ScaleX`

If the style has `ScaleX=78`, any `\fscx` animation **must include that
scale**. Writing `\fscx101` would temporarily make the text 101% of normal
width instead of 101% of 78%, which causes clipping.

Correct:

```ass
\t(0,100,\fscx78.78\fscy101)\t(100,160,\fscx78\fscy100)
```

Wrong:

```ass
\fscx80\t(0,100,\fscx101\fscy101)\t(100,160,\fscx100\fscy100)
```

The second form resets the horizontal scale to 100%, breaking the layout.

### Active word highlight

Orange highlight for the currently spoken word is **on by default**:

```bash
python3 scripts/make_shorts_ass.py video.2line.optimized.srt video.highlight.ass \
  --word-srt video.srt --break-marker '|'
```

- `--word-srt video.srt` uses the exact `-m 1` word timings.
- Without `--word-srt`, the generator interpolates word timing inside each cue.
- `--highlight-color` changes the active colour. Default orange is
  `&H0000A5FF&`; white is `&H00FFFFFF&`.
- `--text-color` changes the inactive word colour (default white).
- `--no-highlight` disables highlighting for plain white captions.

How it behaves:

1. Each cue becomes one event per word state.
2. The active word is orange; the rest remain white.
3. The first event keeps the pop-in animation.
4. Later events are static, so the text does not re-pop or reflow when the
   highlight moves.
5. Colour switches at each word's start; the final word stays active until the
   cue ends.
6. Line breaks are unchanged; only colour tags are inserted inside the words.

This increases the event count (one per word instead of one per cue), which is
expected. The ASS file remains small.

---

## 9. Workflow for a new Short

### 9.1 Transcribe

```bash
./transcribe.sh video.mp4 -l "<lang>" -m 1
```

Use the language code for the speaker. `-m 1` is the project default because
it preserves exact word timing for the grouping pass.

If you already have an SRT, use `make_words_from_srt.py` for one continuous
interval or `build_caption_srt.py` for a multi-segment EDL; both write the
one-word SRT and grouped SRT that the rest of the pipeline expects.

### 9.2 Group

```bash
python3 scripts/group_word_srt.py video.srt video.2line.srt
```

Add `--replace OLD=NEW` for known transcription fixes. Do not add manual line
breaks to the SRT; the ASS generator wraps.

### 9.3 Edit the grouped SRT

- Fix names, terminology, and punctuation.
- Keep **2–6 words per cue** for the two-line fill style.
- For the two-word look, leave the cue text as edited; the optimizer handles
  the 2-word line breaks.
- Split cues that are too long; merge cues that flash too fast.
- Keep the edited timings.

**Visual cuts do not reset the caption timeline.** A camera cut, a crop change,
or a cut to a listener’s reaction only changes the picture. Captions follow the
audio; keep them continuous across reaction shots and return to the speaker
without re-timing the cues.

### 9.4 Optimize and render the ASS

```bash
python3 scripts/make_2word_srt.py \
  video.srt video.2line.srt video.2line.optimized.srt --size 133

python3 scripts/clean_caption_srt.py \
  video.2line.optimized.srt video.2line.optimized.srt

python3 scripts/make_shorts_ass.py \
  video.2line.optimized.srt video.highlight.ass \
  --word-srt video.srt --break-marker '|'
```

For the 3–6 word look, skip the optimizer and render `video.2line.srt`
directly.

Defaults are `--size 133 --font-name Roboto --bold --outline 6 --shadow 3`
with orange highlighting. Useful options:

```bash
--font-name Roboto            # default
--font-path /path/to/font.ttf
--bold                        # default
--no-bold                     # classic
--size 133                    # default
--max-width 1020
--outline 6                   # default
--shadow 3                    # default
--highlight-color '&H0000A5FF&'  # default orange
--no-highlight
```

For the larger classic look, regroup with `--min-size 144` first, then use
`--size 156 --font-name "Roboto Black" --no-bold --outline 8 --shadow 4 --no-highlight`.

If `--font-path` is omitted, the script checks the bundled `fonts/` directory
first and falls back to `fc-match`. `SHORTS_FONT_PATH` still overrides both.

### 9.5 QA

Render representative frames:

```bash
ffmpeg -y -i video.mp4 -ss 3.0  -vf "ass=video.highlight.ass:fontsdir=fonts" -frames:v 1 /tmp/f3.png
ffmpeg -y -i video.mp4 -ss 6.5  -vf "ass=video.highlight.ass:fontsdir=fonts" -frames:v 1 /tmp/f6.png
ffmpeg -y -i video.mp4 -ss 38.5 -vf "ass=video.highlight.ass:fontsdir=fonts" -frames:v 1 /tmp/f38.png
ffmpeg -y -i video.mp4 -ss 47.5 -vf "ass=video.highlight.ass:fontsdir=fonts" -frames:v 1 /tmp/f47.png
```

Check:

- [ ] Font resolves to the intended family, not a fallback.
- [ ] Text is fully inside 1080 px, including the 101% pop.
- [ ] No cue has more than two lines.
- [ ] No rendered line has more than 2 words (two-word look), or no cue has
      more than 6 words (two-line fill style).
- [ ] Bottom 400 px is clear.
- [ ] Text does not cover the face.
- [ ] No terminal punctuation at the end of a cue.
- [ ] No em/en dashes; mid-sentence commas are preserved.
- [ ] Cue count matches the SRT.
- [ ] First and last cue timings are correct.
- [ ] No overlapping events.
- [ ] If highlighting: exactly one orange word at a time.
- [ ] If highlighting: no layout shift when the active word changes.
- [ ] If highlighting: only the first word-event of a cue pops in.

Check font resolution:

```bash
ffmpeg -v info -i video.mp4 -ss 3 -vf "ass=video.highlight.ass:fontsdir=fonts" -frames:v 1 /tmp/f.png 2>&1 | grep fontselect
```

Expected example:

```text
fontselect: (Roboto, 700, 0) -> .../shorts-pipeline/fonts/Roboto-Bold.ttf
```

### 9.6 Preview and burn

**Face zooms go before this step.** Apply them to the clean master, then burn
captions onto the zoomed master. If you zoom a video with burned ASS, the
captions scale with the picture and may clip.

```bash
mpv video.mp4 --sub-file=video.highlight.ass --sub-fonts-dir=fonts
```

```bash
ffmpeg -i video.mp4 \
  -vf "ass=video.highlight.ass:fontsdir=fonts" \
  -c:v libx264 -crf 18 -preset slow -pix_fmt yuv420p \
  -c:a copy video-subbed.mp4
```

---

## 10. Quick QA script

```bash
python3 - <<'PY'
import re
from PIL import ImageFont

SCALE = 0.78
MAX = 1020
OUTLINE = 6
FONT = "fonts/Roboto-Bold.ttf"

max_w = 0
worst = None
line_counts = {}
sizes = {}

for line in open("video.highlight.ass", encoding="utf-8"):
    if not line.startswith("Dialogue:"):
        continue
    text = line.rstrip("\n").split(",", 9)[9]
    size = 133
    match = re.search(r"\\fs(\d+)", text)
    if match:
        size = int(match.group(1))
    sizes[size] = sizes.get(size, 0) + 1
    font = ImageFont.truetype(FONT, size)
    clean = re.sub(r"\{[^}]*\}", "", text)
    lines = clean.split(r"\N")
    line_counts[len(lines)] = line_counts.get(len(lines), 0) + 1
    for item in lines:
        width = font.getlength(item) * SCALE
        if width > max_w:
            max_w = width
            worst = item

peak = max_w * 1.01 + 2 * OUTLINE
print("sizes:", sizes)
print("lines per cue:", line_counts)
print("max width:", round(max_w), worst)
print("peak width with 101% pop + outline:", round(peak))
assert max_w <= MAX, "line too wide"
assert peak <= 1080, "line clips during pop"
assert all(n <= 2 for n in line_counts), "more than 2 lines"
PY
```

---

## 11. Known limitations

- **SRT is cue-level only.** The grouped SRT does not store per-word timing,
  so the ASS cannot highlight the currently spoken word without extra work.
- If true word-by-word captions are wanted, use `-m 1` and either keep one
  word per cue or map the JSON word timings onto the grouped cues.
- `make_shorts_ass.py` does **not** re-group words across SRT cues. Cue rhythm
  is controlled by the SRT; use `group_word_srt.py` first.
- Long cues auto-shrink. Too many shrunk cues look inconsistent; split them in
  the SRT instead.
- Horizontal scale (78%) is a design choice. A condensed font can be used
  instead, but the look will change.
- The bundled fonts must be visible to the renderer. Use `fontsdir=fonts`
  with ffmpeg and `--sub-fonts-dir=fonts` with mpv; otherwise libass falls
  back to another font and the measured line widths no longer match.
- ASS styling is not portable to every editor. CapCut/Premiere may ignore
  custom fonts, outline widths, or `\t` animations.
- The grouper is language-neutral by default and loads rules from
  `languages/<code>.json` using the detected language.
- Non-Latin languages need a font that covers their script. `make_shorts_ass.py`
  uses the language's `font_name`; the font must be bundled or resolvable by
  `fc-match`.
- Chinese, Japanese, and Thai currently use character/grapheme tokens. Treat
  them as layout/timing fallback until a language-specific word segmenter is
  added.

---

## 12. Version history

| Version | Base size | Width handling | Outline | Notes |
| :--- | :---: | :--- | :---: | :--- |
| v1 | 100 | normal, max 940 px | 7 | initial style |
| v2 | 108 | normal, max 1010 px | 7 | larger |
| v3 | 120 | normal, max 1020 px, auto-shrink | 7 | 20% over v1 |
| v4 | 156 | 78% ScaleX, max 1020 px, auto-shrink | 8 | 30% over v3 |
| v5 | 156 | 78% ScaleX, max 1020 px, auto-shrink | 8 | `-m 1` → grouped 2-line SRT → ASS |
| v6 | 156 | 78% ScaleX, max 1020 px, auto-shrink | 8 | optional orange active-word highlight |
| v7 | 133 | 78% ScaleX, max 1020 px | 6 | optional thin preset: Roboto Bold, 15% smaller |
| v8 | 133 | 78% ScaleX, max 1020 px | 6 | current default: Roboto Bold + orange active word |
| v9 | 133 | 78% ScaleX, max 1020 px | 6 | self-contained: bundled Roboto fonts, local transcript helper, requirements.txt |
