# Shorts Pipeline — Generic Recipe

A repeatable recipe for turning a long video (interview, table talk, sermon,
podcast, webinar) into a **30–90 second vertical short** with speaker-focused
crops, styled two-line captions, an active-word highlight, and verified cuts.

This package is intentionally generic. Replace the placeholder names
(`source.mp4`, `episode.srt`, `my-short`, `renders/my-short/…`) with your own.
No episode-specific timestamps, names, or paths are baked into the scripts.

---

## 0. Output contract

| Property | Target |
|---|---|
| Resolution | 1080×1920 |
| Frame rate | 30 fps |
| Video | H.264, `yuv420p`, CRF 18 |
| Audio | AAC 48 kHz stereo, mean −18…−14 dB, peak below −1 dB |
| Duration | 30–90 s; sweet spot 45–65 s |
| Crop | Speaker, listener, or another participant visible at all times; reaction shots are valid; speaker framing uniform across shots (`FRAMING.md`) |
| Captions | 2 words per line where possible, max 2 lines |
| Style | Roboto Bold 133 px, white text, orange active word |
| Safe area | Bottom 400 px clear of text |
| Package | final MP4 + master + ASS + SRTs + README + contact sheet |

---

## 1. Folder layout

```text
shorts-pipeline/
├── README.md                     # this recipe
├── MEMORY.md                     # production rules and patterns
├── CAPTION_STYLE.md              # caption style, grouping, ASS rules
├── TRANSITIONS.md                # smooth transitions, fades, effects
├── FRAMING.md                    # speaker framing, crop tightening, uniformity
├── WORKSPACE.md                  # tracked core vs local workspace
├── .gitignore                    # media/render/workspace ignore rules
├── .gitattributes                # line endings + binary fonts
├── requirements.txt
├── transcribe.sh                 # portable Whisper wrapper
├── fonts/
│   ├── LICENSE, OFL-Noto.txt
│   ├── Roboto-Regular.ttf, Roboto-Bold.ttf, Roboto-Black.ttf
│   ├── NotoSansArabic-Regular.ttf, NotoSansArabic-Bold.ttf
│   ├── NotoSansDevanagari-Regular.ttf, NotoSansDevanagari-Bold.ttf
│   └── NotoSansThai-Regular.ttf, NotoSansThai-Bold.ttf
├── scripts/
│   ├── new_short.py
│   ├── pad_cut_bounds.py
│   ├── trim_internal_pauses.py
│   ├── trim_edl_start.py
│   ├── assemble_edl_ranges.py
│   ├── build_words_from_edl.py
│   ├── remap_words_srt.py
│   ├── language_rules.py
│   ├── analyze_pacing.py
│   ├── build_vertical_master.py
│   ├── build_caption_srt.py
│   ├── make_words_from_srt.py
│   ├── make_2word_srt.py
│   ├── group_word_srt.py
│   ├── clean_caption_srt.py
│   ├── make_shorts_ass.py
│   ├── make_crop_track.py
│   ├── track_faces.py
│   ├── apply_face_zoom.py
│   ├── qa_short.py
│   └── verify_cuts.py
├── examples/
│   ├── edl.example.json
│   ├── edl.assembled.example.json
│   ├── edl.reaction.example.json
│   ├── edl.moving-crop.example.json
│   ├── cue_map.example.json
│   └── face_track.example.csv
├── languages/
│   ├── README.md
│   ├── bg.json, en.json, es.json, pt.json, fr.json, de.json, it.json, ...
│   └── ar.json, zh.json, ja.json, ko.json, th.json
├── templates/
│   ├── initial_prompt.md
│   ├── analysis.md
│   ├── short_README.md
│   ├── episode_notes.md
│   ├── moments.md
│   └── episode_index.md
└── workspace/                    # local-only, gitignored (source, renders, tmp)
```

### 1.1 Tracked core vs local workspace

The repository tracks the **core pipeline only**: docs, scripts, examples,
languages, templates, fonts, `requirements.txt`, `transcribe.sh`, and the git
metadata (`FRAMING.md` is the canonical framing/crop policy; see §5.4–5.5).

The following are **ignored** and stay local:

- `workspace/` — source media, SRTs, EDLs, renders, QA frames, scratch files;
- `renders/`, `tmp/`, `dist/`;
- all media extensions (`.mp4`, `.mkv`, `.wav`, …);
- generated `.ass`, `.srt`, `.vtt`, `.tsv` files;
- `venv/`, Python caches, editor/OS files, logs, archives.

Use `workspace/` for exercises so the core repo stays clean. See
[`WORKSPACE.md`](WORKSPACE.md) for the layout, the first exercise, and the
recommended **episode-grouped structure when one video produces many shorts**.

A working short project usually looks like this (inside `workspace/` or any
external project root):

```text
my-project/
├── source.mp4
├── episode.srt
└── renders/
    └── my-short/
        ├── my-short.edl.json
        ├── my-short.master_nosubs.mp4
        ├── my-short.words.srt
        ├── my-short.2line.srt
        ├── my-short.2line.optimized.srt
        ├── my-short.highlight.ass
        ├── my-short_vertical.mp4
        ├── contact.jpg
        ├── contact_master.jpg
        └── README.md
```

Episode-grouped projects also keep `analysis.md` (whole-source thesis,
argument map, teaching, arc, sensitive lines) and `moments.md` (every
candidate, including runner-ups) next to `index.md`. The selected top-impact
set goes in `index.md`; the rest stay in `moments.md`.

---

## 2. Install

You need `ffmpeg` and `ffprobe` on `PATH`.

For YouTube-hosted sources, `yt-dlp` is optional but recommended: it pulls the
published or auto-generated captions as a **wording reference** before Whisper.
It does not replace the word-level transcript used for cut timing. See
[§4.1.1](#411-youtube-sources-pull-auto-captions-for-wording). Install it with
`pip install -U yt-dlp` or your package manager.

### 2.1 Python venv

Install into a real `./venv` (gitignored):

```bash
cd /path/to/shorts-pipeline
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
```

`requirements.txt` installs Whisper (with torch), Pillow and OpenCV. The first
`transcribe.sh` run downloads the `turbo` weights to `~/.cache/whisper`
(~1.6 GB); `large-v3`, `medium` and `small` land there too if you use them.

Prefer a real venv over a symlink: a shared Whisper venv that later gains a
different torch/numpy version can break the caption and tracking scripts.

`transcribe.sh` resolves `./venv`, `../venv`, `~/.venvs/whisper`, then
`whisper` on `PATH`. Set `WHISPER_BIN=/path/to/whisper` to point at a specific
binary.

### 2.2 New-machine check: CUDA and VRAM

Run this once on every new machine before installing. Do not assume CUDA is
present just because the pipeline works elsewhere.

```bash
# 1. Is an NVIDIA GPU visible?
command -v lspci >/dev/null && lspci | grep -Ei 'nvidia|vga'
command -v nvidia-smi && nvidia-smi -L

# 2. Driver, total VRAM, and currently free VRAM
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free \
  --format=csv,noheader

# 3. CUDA toolkit (optional for running, required for CUDA builds)
command -v nvcc && nvcc --version

# 4. After installing requirements.txt: does PyTorch see CUDA?
python -c "import torch; print('cuda:', torch.cuda.is_available()); print('device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
```

The default OpenAI Whisper `turbo` (`large-v3-turbo`) model is listed at about
**6 GB VRAM**. Use **free** VRAM, not the card's total, and close browsers,
games, or other CUDA jobs before measuring.

Decision:

| New-machine result | Backend |
|---|---|
| PyTorch sees CUDA and **≥ 6 GB free VRAM** | OpenAI Whisper (`requirements.txt`), `WHISPER_MODEL=turbo` (default). |
| PyTorch sees CUDA but **< 6 GB free VRAM** | Build **whisper.cpp** with CUDA and use `ggml-large-v3-turbo`. |
| Free VRAM is very tight (< 3 GB) | Use the quantized whisper.cpp model `large-v3-turbo-q5_0`. |
| No NVIDIA GPU/driver | whisper.cpp CPU build, or OpenAI Whisper on CPU (slow). |

If `torch.cuda.is_available()` is `False` even though `nvidia-smi` works,
install a CUDA build of PyTorch from
<https://pytorch.org/get-started/locally/> before blaming Whisper.

`transcribe.sh` selects CUDA when `nvidia-smi` is available, otherwise CPU.
Override with:

```bash
WHISPER_DEVICE=cpu WHISPER_MODEL=medium ./transcribe.sh clip.mp4 -l "<lang>" -m 1
```

#### Fallback: whisper.cpp with the multilingual turbo model

whisper.cpp uses less VRAM and runs the same `large-v3-turbo` weights.

```bash
git clone https://github.com/ggml-org/whisper.cpp
cd whisper.cpp

# NVIDIA build; drop -DGGML_CUDA=1 for CPU-only
cmake -B build -DGGML_CUDA=1
cmake --build build -j --config Release

# Multilingual turbo model (f16).
sh ./models/download-ggml-model.sh large-v3-turbo

# For < 3 GB free VRAM, download a quantized model instead:
# sh ./models/download-ggml-model.sh large-v3-turbo-q5_0

# whisper-cli expects 16 kHz mono PCM WAV
ffmpeg -i input.mp4 -ar 16000 -ac 1 -c:a pcm_s16le input.wav

# Word-level SRT (the transcribe.sh -m 1 equivalent)
./build/bin/whisper-cli \
  -m models/ggml-large-v3-turbo.bin \
  -f input.wav -l "<lang>" -ml 1 -osrt -of input
```

`-ml 1` writes word-level cues and `-osrt` writes `input.srt`. Use `-l auto`
for language detection and add `-oj` for JSON. If you downloaded a quantized
model, point `-m` at `models/ggml-large-v3-turbo-q5_0.bin` instead. Translation
still requires a non-turbo multilingual model (`medium` or `large`), as with
OpenAI Whisper.

`transcribe.sh` wraps only the OpenAI CLI. With whisper.cpp, run `whisper-cli`
directly and feed the resulting word-level SRT into the caption scripts.

### 2.3 Git hygiene

- `git status --short` should show only code, docs, examples, templates, and
  fonts — never media or renders.
- Check an ignored path:
  ```bash
  git check-ignore -v workspace/source/source.mp4
  ```
- If a media or generated file appears in `git status`, stop and add an ignore
  rule instead of committing it.
- Do exercises under `workspace/`; see [`WORKSPACE.md`](WORKSPACE.md).

---

## 3. The recipe at a glance

```bash
# 1. Transcribe, analyze the whole source, and list every candidate
#    (templates/initial_prompt.md -> analysis.md + moments.md)
# 2. Select the top-impact set, then inspect framing and camera cuts
ffprobe -v error -show_format -show_streams source.mp4 -of json

# 3. Write the EDL
cp examples/edl.example.json renders/my-short/my-short.edl.json

# 4. Protect joins, start tight, end tight, then verify
python3 scripts/pad_cut_bounds.py \
  --edl renders/my-short/my-short.edl.json --srt episode.srt --write
python3 scripts/verify_cuts.py \
  --video source.mp4 --times start,15.8,37.0,end

# 5. Build the vertical master
python3 scripts/build_vertical_master.py \
  --edl renders/my-short/my-short.edl.json --dry-run
python3 scripts/build_vertical_master.py \
  --edl renders/my-short/my-short.edl.json

# 6. Build captions
python3 scripts/build_caption_srt.py \
  --srt episode.srt \
  --edl renders/my-short/my-short.edl.json \
  --out-prefix renders/my-short/my-short

python3 scripts/make_2word_srt.py \
  renders/my-short/my-short.words.srt \
  renders/my-short/my-short.2line.srt \
  renders/my-short/my-short.2line.optimized.srt --size 133

python3 scripts/make_shorts_ass.py \
  renders/my-short/my-short.2line.optimized.srt \
  renders/my-short/my-short.highlight.ass \
  --word-srt renders/my-short/my-short.words.srt \
  --break-marker '|' --size 133

# 7. Burn
ffmpeg -y -i renders/my-short/my-short.master_nosubs.mp4 \
  -vf "ass=renders/my-short/my-short.highlight.ass:fontsdir=fonts" \
  -c:v libx264 -crf 18 -preset medium -pix_fmt yuv420p \
  -c:a copy -shortest -movflags +faststart \
  renders/my-short/my-short_vertical.mp4

# 8. QA
python3 scripts/qa_short.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --master renders/my-short/my-short.master_nosubs.mp4 \
  --times 0.5,3,15,30
python3 scripts/verify_cuts.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --times start,15.8,37.0,end
python3 scripts/analyze_pacing.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --words renders/my-short/my-short.words.srt
```

---

## 4. Step 1 — Pick the moment

### 4.1 Start with the initial prompt

For a new long video, use
[`templates/initial_prompt.md`](templates/initial_prompt.md) before choosing a
moment. It tells the agent to:

1. reuse a timestamped `.srt`/`.vtt`/Whisper `.json` for analysis and moment
   selection;
2. run `./transcribe.sh "<source>" -m 1` if it is missing, incomplete, or only
   sentence-level;
3. read the **whole** transcript and write `analysis.md`: thesis, argument map,
   core teaching, emotional arc, audience role, illustrations, sensitive lines,
   and implications for shorts;
4. put **every** candidate in `moments.md`, including supporting, curiosity,
   evergreen, experimental, and runner-up moments;
5. select the top-impact set from that full list, allowing non-contiguous
   assembly, and explain why each selected short is in and why the main
   runner-ups are not;
6. stop for approval instead of rendering blindly.

Replace `{{SOURCE}}` with the source path. You can also tell the agent:
“Read `templates/initial_prompt.md` and follow it for `<source>`.”

The prompt is deliberately gated: no EDL, master, or caption work starts until
you approve the top-impact set and finish content refinements. After that
approval the agent proceeds through the generation pipeline end to end: EDL →
verify cuts → vertical master → captions → burn → QA → package.

The full candidate list stays in `moments.md`. The selected set is promoted to
`index.md`; selecting a top set does not delete the runner-ups.

#### 4.1.1 YouTube sources: pull auto captions for wording

When the source is a YouTube video (or a local download whose video ID you
know), pull the subtitle tracks before or alongside Whisper. This gives you a
reliable wording reference and quote checking; Whisper still supplies the
word-level timing.

```bash
cd workspace/sources/<episode>

# Inspect what is available first.
yt-dlp --list-subs "https://www.youtube.com/watch?v=<ID>"

# Download published and auto captions. `<lang>-orig` is usually the
# original-language auto track; use the target language code.
yt-dlp --skip-download \
  --write-subs --write-auto-subs \
  --sub-langs "<lang>,<lang>-orig" \
  --sub-format "srt/vtt/best" \
  --convert-subs srt \
  -o "%(id)s.%(ext)s" \
  "https://www.youtube.com/watch?v=<ID>"
```

Rules:

- `--write-subs` gets published subtitles; `--write-auto-subs` gets YouTube's
  ASR. Prefer published subtitles when they exist.
- Auto captions are a **wording reference, not a timing source**. They are
  rolling: consecutive cues overlap and repeat the previous line. Dedupe them
  into a readable transcript before reading, and never feed the raw rolling SRT
  to the caption scripts.
- Still run `./transcribe.sh "<source>" -m 1` for word-level cues. Use the
  YouTube text to correct Whisper spelling and to verify quotes.
- Fetch only the languages you need. If YouTube returns HTTP 429, stop and
  retry later; do not retry in a loop. `--cookies-from-browser` can help with
  age/login restrictions, but never commit cookies.
- Keep the files under `workspace/sources/<episode>/`:
  `youtube.<lang>.srt` plus a deduped `youtube.<lang>.md` reading copy. Raw
  `.srt` files are already gitignored.

#### 4.1.2 Whole-source analysis and the two-layer shortlist

A shortlist built only from keyword hits can miss the source's actual message.
Before choosing moments, read the whole transcript and write `analysis.md` with:

- a one-sentence thesis;
- the argument or teaching in 4-9 timestamped movements;
- the core claims, convictions, or lessons, and the application or takeaway it
  asks of the viewer/listener;
- the emotional and rhetorical arc;
- the audience or interlocutor role;
- key illustrations and whether they are message-central or supporting;
- misreadings, sensitive lines, and context a short must keep;
- implications for the short set.

Use [`templates/analysis.md`](templates/analysis.md) as the scaffold.

After the analysis, the shortlist is two layers:

1. **`moments.md` keeps every candidate.** Include message-central moments,
   tension, mirror, application, closing, curiosity, supporting, evergreen, and
   experimental pieces. Runner-ups stay here; do not delete them.
2. **`index.md` holds the selected top-impact set.** Select 3 (or the number
   the user asks for) from the full list. Prefer a set that forms an arc:
   mind → mirror → will, thesis → tension → application, or problem → turn →
   call. Non-contiguous assembly is allowed. Each selected short must stand
   alone and be 30-90 seconds.

Explain why each selected short is in the set and why the main runner-ups are
not. If the source has no clear central message, say so and select the best
standalone candidates instead of forcing an arc.

### 4.2 Selection rules

Choose a self-contained 30–90 second passage:

- starts on a very strong hook, not on setup;
- ends on a sentence, punchline, or question;
- has no added pause at the start, end, or joins;
- has one clear emotional/intellectual hook;
- works without the rest of the episode;
- the first 1–2 seconds make sense without sound.

**One short = one idea.** Do not compress a whole conversation.

You may assemble non-contiguous source parts. Cut on pauses or sentence
boundaries. The audio must remain continuous across cuts that are supposed to
feel continuous; use a short audio fade or crossfade when it does not.

#### 4.2.1 Top-impact selection from the full list

Keep the full candidate list in `moments.md`. Select the top set from it; do
not silently drop a candidate because it is not selected.

- Default to the top 3, or the number the user asks for.
- Prefer an arc over isolated facts. A good set can be:
  - **mind → mirror → will**;
  - **thesis → tension → application**;
  - **problem → turn → call**.
- Non-contiguous assembly is allowed. Combine the strongest setup, turn, and
  landing even if they are minutes apart.
- Each selected short must still stand alone, start on a hook, and land on a
  sentence, question, or punchline.
- Do not let a shareable curiosity fact displace a message-central short unless
  the user asks for a broad batch.
- If the source has no clear central message, select the best standalone
  candidates instead of forcing an arc.
- Record the selected set in `index.md`; keep the runner-ups in `moments.md`
  with `hold` status.

#### 4.2.2 Hook and pacing

Two rules override any softer padding or slow-start habit:

1. **The first 1–2 seconds must be a very strong hook.** Start on the strongest
   word, question, claim, or image. No intro, no setup, no slow lead-in.
2. **Do not leave dead air.** Viewers scroll at a long pause. Keep only the
   speaker's natural micro-pauses, about 0.20–0.30 s. Cut anything longer than
   0.40 s down to about 0.20 s. Never leave a 0.5–2.4 s gap at a join.

Use a 15-frame source handle only as a search window for the word. At 30 fps,
15 frames is 0.5 s, so do not leave that handle as silence in the final. If a
word is clipped, extend only enough to complete the word, then stop.

Internal pause command, run first:

```bash
python3 scripts/trim_internal_pauses.py \
  --edl renders/my-short/my-short.tracked.edl.json \
  --srt episode.srt \
  --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write
```

Then protect the new split edges:

```bash
python3 scripts/pad_cut_bounds.py \
  --edl renders/my-short/my-short.tracked.edl.json \
  --srt episode.srt \
  --max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02 --write
```

If the opening is still setup, move the first cut to a later, stronger line
before rebuilding captions:

```bash
python3 scripts/trim_edl_start.py \
  --edl renders/my-short/my-short.tracked.edl.json \
  --new-start 00:29:38.430 --write
```

The helper drops earlier chunks, trims the first remaining chunk, and rebases
moving-crop keyframes. Remap the word SRT afterward with `remap_words_srt.py`.

For a cold open taken from later in the short, assemble the ranges in the new
order:

```bash
python3 scripts/assemble_edl_ranges.py \
  --edl renders/my-short/my-short.tracked.edl.json \
  --range 00:30:05.500-00:30:19.460 \
  --range 00:29:47.790-00:30:05.500 \
  --output renders/my-short/my-short.reordered.edl.json
```

The ranges must not overlap. Each source second appears once, so the word SRT
can still be remapped from the old cut. Audio gains, fades, and crop keyframes
are preserved.

#### 4.2.3 Reference pacing profile

Measure real reference Shorts before tuning a batch. Use Whisper word
timestamps and an audio spectrum check; do not guess from the transcript.

- Start on the first word: leading silence 0.00–0.10 s.
- End within 0.10 s of the last word.
- Typical word gap: 0.20–0.30 s.
- 90th-percentile gap: 0.27–0.53 s; target <= 0.45 s.
- Longest gap: 0.34–0.42 s in normal reels; one 0.92 s near-silent outlier is
  not the target.
- Pause share of runtime: 7.6–12.4% in normal reels; hard limit 15%.
- Speech rate: 2.6–3.45 words/second in the references; target >= 2.4,
  with a 2.0 floor for a naturally slower speaker.

The gaps in the references contain breath and room tone, not music. A short
breath is allowed; a long room-tone pause is not. Keep the reference study in
`reference/analysis.md` inside the project folder.

Analyze a rendered Short before release:

```bash
python3 scripts/analyze_pacing.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --words renders/my-short/my-short.words.srt
```

It fails when lead, tail, p90, longest gap, pause share, or speech rate is
outside the profile. The gap list includes RMS and spectral centroid, so a
breath can be distinguished from near silence.

---

## 5. Step 2 — Inspect the source

### 5.1 Probe

```bash
ffprobe -v error -show_format -show_streams source.mp4 -of json
```

Note width, height, fps, duration, and audio tracks. Pick the correct audio
track explicitly in the EDL (`audio_track`, default `0`).

### 5.2 Contact sheets

```bash
mkdir -p /tmp/short-frames
ffmpeg -y -ss 00:10:00 -t 120 -i source.mp4 \
  -vf "fps=1,scale=320:-1,tile=5x4" -frames:v 1 /tmp/short-frames/contact.jpg
```

Look for camera cuts, reverse angles, speaker positions, and shots where the
speaker is off-screen. Scene detection is a hint, not truth.

### 5.3 Detect cuts

```bash
ffmpeg -v info -ss 00:10:00 -t 120 -i source.mp4 \
  -vf "select='gt(scene,0.10)',showinfo" -f null - 2>&1 \
  | grep -o 'pts_time:[0-9.]*' | cut -d: -f2
```

Use a threshold around `0.08–0.15`. Cross-check with the contact sheet.

### 5.4 Crop math

**Frame the speaker, not the source frame.** The full-height 9:16 crop is the
baseline, not a requirement. If the source angle is wide, leaves too much
ceiling/wall above the head, or makes the speaker a tiny full-body figure,
tighten the crop toward the speaker and cut the top. Full rules and
when-to/when-not-to guidance: [`FRAMING.md`](FRAMING.md).

Baseline full-height crop for a 16:9 source:

```text
base_h = source_height
base_w = round(base_h * 9 / 16)
x = clamp(face_center_x - base_w / 2, 0, source_width - base_w)
```

Tighter speaker crop (same 9:16 ratio; `zoom > 1.0`):

```text
crop_h = round(source_height / zoom)
crop_w = round(crop_h * 9 / 16)
crop_y = clamp(round(crown_y - headroom * crop_h), 0, source_height - crop_h)
crop_x(t) = clamp(round(face_center_x(t) - crop_w / 2), 0, source_width - crop_w)
```

Target: crown **5–12%** from the top (aim ~7–10%), eyes in the upper third,
face margin 10–15% of crop width, 9:16 preserved. Cutting the top means raising
`crop_y`; once it hits `source_height - crop_h`, zoom in further by reducing
`crop_h`. On 1080p stay around a comfortable **1.0–1.35×** zoom (e.g.
`608×1080` baseline → `450×800, y=280` wide stage fix); up to ~1.5× only if
frames remain acceptably clear. 4K can usually take 1.25–1.5×, up to ~2× if
the image stays acceptably clear.

**Balance zoom against image quality: aim for the right balance, not 100%
crispness or maximum zoom.** Judge at the final 1080×1920 output in normal
playback and on representative 100% frames (eyes, hair, collar, background
text). Mild upscale softness from a modest 1.2–1.35× zoom is acceptable when it
buys real framing improvement; if softness/smearing/blockiness is noticeable,
back off ~10–15% zoom at a time until acceptably clear, or use a real closer
camera angle / reaction shot. A slightly wider clear shot beats a tight blurry
one, but don't keep a tiny distant speaker just because it is native-sharp;
`unsharp` is not a fix for obvious over-zooming.

Examples of baseline crops:

| Source | Baseline | Comfortable tighter crop |
|---|---|---|
| 1280×720 | `405×720` | ~`300×533`–`405×720` (≈1.0–1.35×) |
| 1920×1080 | `608×1080` | ~`450×800`–`608×1080` (≈1.0–1.35×) |
| 3840×2160 | `1215×2160` | ~`810×1440`–`1215×2160` (≈1.0–1.5×; up to ~`608×1080` at 2× if sharp) |

In the EDL, set `crop.width`, `crop.height`, `crop.y`, and keep `crop.x` /
`crop.keyframes` on the speaker. Apply the same crop size and `y` to **every
part from the same source camera angle** in the short/episode; record the
preset in `episode.md`/`source.md`. See [`FRAMING.md`](FRAMING.md) §3–6 for the
full do/don't list and QA checklist.

Test a crop on representative frames:

```bash
ffmpeg -y -ss 00:10:29 -i source.mp4 -frames:v 1 \
  -vf "crop=450:800:950:280,scale=1080:1920:flags=lanczos,unsharp=5:5:0.5:5:5:0" \
  /tmp/short-frames/test.jpg
```

### 5.5 Crop decision tree

- **Baseline static crop** (`crop_h = source_height`, `crop_y = 0`) when the
  shot is stable and the speaker is already nicely sized with ~5–12% headroom.
- **Tighter speaker crop + top cut** when the angle is too wide, the crown sits
  below ~15% from the top, there is a large empty ceiling/wall area, or the
  speaker reads small next to the short's other shots. Set `crop.width`,
  `crop.height`, `crop.y` (9:16 preserved) and keep x tracking on the face;
  reuse the same framing preset for all parts from that camera angle. Do not
  exceed source sharpness (see [`FRAMING.md`](FRAMING.md) §2–3).
- **Keep the shot as-is / do not tighten** when it is already a good close-up
  or medium shot, when tightening would cut an engaged second participant or a
  needed reaction/context, or when the tightened frame looks noticeably
  soft/blurry in normal playback. In that case reduce zoom step by step or use
  a real closer camera angle / reaction shot; keep the right balance, don't
  force a blurry crop and don't chase pixel-perfect crispness.
- **Split the visual EDL at a camera cut** when the speaker moves from left to
  right (or vice versa), or the crop would land on a banner, empty chair, or
  listener for more than ~1 second.
- **Moving crop** when the camera pans/zooms or the speaker walks/drifts:
  ```text
  crop=405:720:x='if(lt(t,3.5),400-250*t/3.5,150)':y=0
  ```
  `t` is clip-relative after `setpts=PTS-STARTPTS`. Test start, middle, end.
- **Do not** use a moving crop on a static shot; it adds unnecessary motion.
- **Do not** animate a crop across a camera cut, and do not alternate a tight
  speaker angle with a tiny distant full-room shot for the same camera.
- If the speaker is off-camera, or a listener’s reaction is stronger than the
  speaker’s face, show the listener/participant. Reaction shots are valid.
  Never leave a banner, empty set, or table only.

### 5.6 Moving speaker / tracking crop

If the speaker walks, leans, or the camera pans, a static crop will eventually
cut the face. Track the face smoothly instead of re-centering on every frame.

**Method (automatic):**

1. Track the speaker and rewrite the EDL crops in one step:
   ```bash
   python3 scripts/track_faces.py \
     --edl renders/my-short/my-short.edl.json \
     --out-edl renders/my-short/my-short.tracked.edl.json \
     --csv-dir renders/my-short/tracks \
     --debug-dir workspace/tmp/tracks
   ```
   YuNet face detection, track association, subject choice and cut detection.
   The planner adapts per part: locked static shots stay locked, walking shots
   get a longer smoothing time constant and a higher speed limit, and a hold
   band keeps the crop still during small head movements (`--hold`, default
   measured from face speed). In
   multi-person shots it follows the face nearest the part's existing `crop.x`
   (`--anchor existing`, default) or the most-detected face
   (`--anchor dominant`).
   `--debug-dir` writes annotated contact sheets of the chosen crop.
2. Render the tracked EDL with `build_vertical_master.py` as usual.
3. Inspect the contact sheet of the final before publishing.

**Method (manual CSV):**

1. Sample the face centre every 0.25–0.5 s in source pixels:
   ```text
   t,face_center_x
   0.0,700
   0.5,690
   1.0,655
   1.5,620
   ```
2. Convert with the default constrained planner. It measures the track and
   picks margin/smoothing/speed itself (override with `--preset`,
   `--margin`, `--smoothness`, `--max-speed`):
   ```bash
   python3 scripts/make_crop_track.py \
     --csv face_track.csv \
     --crop-width 1216 \
     --source-width 3840 \
     --out crop_track.json
   ```
3. Paste the resulting `crop` object into the matching `video_parts[]` entry
   with `"easing": "linear"` (dense planner output).

**Rules for smooth tracking:**

- Use **smoothstep** interpolation (the default). It starts and stops with zero
  velocity, so the camera does not jerk when the speaker changes direction.
- Add a **dead zone** of 3–5% of the source width. Small head movements should
  not move the crop.
- Limit crop speed to roughly **80–120 source px/s**. Faster pans look like a
  camera whip and are distracting.
- Sample at 0.25–0.5 s, not every frame. Per-frame face tracking jitters.
- Leave **10–15% margin** between the face and the crop edge.
- If the speaker crosses a **camera cut**, split the visual part at the cut and
  use a separate crop for each shot. Never animate the crop across a cut.
- If the speaker leaves the frame, cut to an engaged listener/reaction shot or
  a wider shot. Do not chase with a violent pan.
- If the speaker’s size changes a lot (walking toward/away from camera), a
  moving crop alone cannot keep the head size constant; add a slow scale/push
  or cut to a different shot.
- Check the first, middle, and last frame of the move, plus the frames between
  keyframes. A mathematically smooth path can still look wrong.

For manual control, `crop.x_expr` accepts any ffmpeg expression. Prefer
keyframes for anything longer than two moves.

### 5.7 Reaction shots and cutaways

You do **not** have to keep the speaker on screen the whole time. A reaction
shot of another participant can be stronger than a stale talking-head shot.

Use a reaction shot when:

- the speaker is off-camera;
- a listener’s face carries the emotional beat (surprise, doubt, pain, laughter);
- the speaker is saying something that lands better on the listener’s reaction;
- you need to break a long static shot or cover a jump cut;
- the source cuts away from the speaker and there is no usable speaker angle.

Rules:

- Keep reaction shots roughly **1.5–5 s**. Return to the speaker when they
  speak again, or when the reaction stops carrying the scene.
- Cut on a pause, a sentence boundary, or a clear reaction beat. Keep the audio
  continuous across the visual cut.
- Choose an **engaged** listener. Avoid someone checking a phone, looking away,
  or with eyes closed.
- If the reaction is from a different camera angle, split the visual EDL at the
  cut and use a separate crop for that shot. Do not animate the crop across a
  camera cut.
- Reaction shots can cover an off-camera speaker or a jump cut, but they must
  not hide a bad audio cut or a missing word. Fix the audio first.
- Do not overuse them. If every sentence cuts to a reaction, the short becomes
  a ping-pong edit. Use reactions for emphasis, not as a default.
- Captions continue over the reaction shot; the viewer must still be able to
  follow the sentence.

Example EDL: two video parts (speaker → reaction) with one continuous audio
chunk. See `examples/edl.reaction.example.json`.

### 5.8 Face zoom / close-up punch-ins

A face zoom is a deliberate visual emphasis. It breaks the monotony of a
talking-head and tells the viewer “this sentence matters”. Use it sparingly.

**Recommendation:** 1–2 zooms per short, roughly **6–10%**, held for
**1.5–3 s**, on a key phrase — not every sentence.

Three ways to do it:

| Type | Best for | Amount | Duration |
|---|---|---|---|
| Slow push-in | Building intensity over a paragraph | 4–6% | 3–6 s |
| Punch-in | One word or one sentence | 6–10% | 1.5–3 s |
| Real close-up cut | The source already has a tighter angle | n/a | 1.5–5 s |

Prefer a **real close-up cut** when the source has one. Digital zoom loses
sharpness; use it when there is no tighter angle.

**Apply it to the no-subs master, before captions:**

```bash
python3 scripts/apply_face_zoom.py \
  --input renders/my-short/my-short.master_nosubs.mp4 \
  --output renders/my-short/my-short.zoom.master_nosubs.mp4 \
  --start 12.0 --end 15.0 \
  --zoom 1.08 \
  --ramp 0.3 \
  --center-x 0.5 --center-y 0.42
```

Then burn captions onto the zoomed master. Do **not** zoom a video that
already has burned captions; the text will scale and may clip.

**Where to use it:**

- the thesis sentence or the turn of the argument;
- the emotional peak or the punchline;
- a short quote you want the viewer to remember;
- a reaction shot where the listener’s face carries the beat (4–6% is enough).

**Where not to use it:**

- on a shot that is already a close-up;
- while the speaker is moving fast or the camera is panning;
- across a camera cut — split the clip first;
- on a low-resolution source where 8% already looks soft;
- on every sentence, or as a substitute for a better cut.

**Quality rules:**

- Keep the eyes in the upper third; do not crop the forehead or chin.
- Leave 10–15% margin around the face.
- Ramp in/out over 0.25–0.4 s with smoothstep; no snap zoom.
- Keep audio continuous; do not cut the audio at the zoom boundary.
- Check frames at the start, peak, and end of the zoom.
- Check that captions still sit below the face and inside the safe area.
- 1080p source: 6–10% digital zoom is usually safe; 4K: 15–20%.
- If the face is already large in frame, use a reaction shot or a cut instead
  of more zoom.

Full recipes: [`TRANSITIONS.md`](TRANSITIONS.md) §7.

---

## 6. Step 3 — Write the EDL

The EDL is a JSON file with two independent lists:

- `video_parts` — visual source intervals and their crops; these are joined in
  order. Use one part per camera shot.
- `audio_chunks` — audio source intervals; these are joined in order. Use one
  chunk per continuous audio piece. A chunk can span several video parts.

The total video duration and total audio duration must match (within a few
frames). The assembler prints a warning if they differ.

### 6.1 Minimal EDL

```json
{
  "source": "../../source.mp4",
  "output": "my-short.master_nosubs.mp4",
  "format": {
    "width": 1080,
    "height": 1920,
    "fps": 30,
    "crf": 18,
    "preset": "medium",
    "pix_fmt": "yuv420p",
    "audio_bitrate": "192k",
    "sample_rate": 48000
  },
  "video": {
    "unsharp": "5:5:0.5:5:5:0",
    "eq": "contrast=1.04:saturation=1.03"
  },
  "video_parts": [
    {
      "label": "A1",
      "in": "00:10:00.000",
      "out": "00:10:04.500",
      "crop": { "x": 700 }
    },
    {
      "label": "A2",
      "in": "00:10:04.500",
      "out": "00:10:15.000",
      "crop": { "x_expr": "if(lt(t,4),650-150*t/4,500)" }
    }
  ],
  "audio_chunks": [
    {
      "label": "A",
      "in": "00:10:00.000",
      "out": "00:10:15.000",
      "gain_db": 4.5,
      "limiter": 0.95,
      "fade_in": 0.03,
      "fade_out": 0.03
    }
  ]
}
```

### 6.2 Fields

| Field | Meaning |
|---|---|
| `source` | Source video path, relative to the EDL file or absolute. |
| `output` | Master output path, relative to the EDL file or absolute. |
| `format.width/height` | Output canvas (default 1080×1920). |
| `format.fps` | Output frame rate (default 30). |
| `format.crf/preset` | x264 quality/speed. |
| `format.sample_rate` | Audio sample rate (default 48000). |
| `video.unsharp` | Sharpening after upscale. Set `""` to disable. |
| `video.eq` | Global colour lift after concat. Set `""` to disable. |
| `video_parts[].in/out` | Source interval for this camera shot. |
| `video_parts[].crop.x` | Static crop X (pixels). Clamped automatically. |
| `video_parts[].crop.x_expr` | Moving crop expression; use `t` in seconds. |
| `video_parts[].crop.keyframes` | List of `{t, x}` points; `t` is clip-relative. The assembler builds a smooth expression. |
| `video_parts[].crop.easing` | `smoothstep` (default) or `linear`; use smoothstep for moving speakers. |
| `video_parts[].crop.width/height/y` | Optional overrides; default 9:16 full height. |
| `video_parts[].join` | How this part joins the previous video part: `{"type":"cut"}` (default) or `{"type":"xfade","transition":"fade","duration":0.25}`. |
| `audio_chunks[].in/out` | Source interval for this audio piece. |
| `audio_chunks[].gain_db` | Gain before the limiter. |
| `audio_chunks[].limiter` | Limiter ceiling (default 0.95). |
| `audio_chunks[].fade_in/fade_out` | Per-chunk fades in seconds. |
| `audio_chunks[].audio_track` | Audio stream index (default 0). |
| `audio_chunks[].join` | How this chunk joins the previous chunk: `cut` or `acrossfade` with `duration`. At an `acrossfade`, the adjacent per-chunk fades are skipped automatically so the crossfade is not doubled. |

### 6.3 The duration rule

- If all joins are `cut`, total duration is the sum of the parts.
- Each `xfade` / `acrossfade` shortens the total by its duration.
- Keep the video and audio totals within ~0.15 s. The assembler warns if they
  differ; use `--duration-source shortest|video|audio` only when intentional.
- Audio is the timing source. Per-part frame rounding can make the encoded
  video a few frames longer than the audio, which leaves a silent trailing
  freeze. The builder now defaults to `--duration-source audio`, trims the
  output to the audio duration, and prints a warning if the actual stream
  durations drift by more than 0.05 s.

### 6.4 Examples

- Continuous source, several camera cuts:
  `examples/edl.example.json`
- Assembled chunks with a video dissolve and audio crossfade:
  `examples/edl.assembled.example.json`
- Speaker → reaction shot with continuous audio:
  `examples/edl.reaction.example.json`
- Moving speaker with smooth crop keyframes:
  `examples/edl.moving-crop.example.json`
- Face-position samples for a moving crop:
  `examples/face_track.example.csv`

Use `new_short.py` to scaffold:

```bash
python3 scripts/new_short.py \
  --slug my-short \
  --title "My short title" \
  --source source.mp4 \
  --srt episode.srt
```

### 6.5 Protect internal joins, start tight and cut tight

SRT cue times are approximate: the spoken word can start slightly before or end
slightly after the cue. Start directly on the first word, end directly on the
last word, and do not add a pause at the start, end, or joins. Use a maximum
0.05 s handle to avoid clipping a word, then stop. Verify the actual words with
Whisper.

```bash
python3 scripts/pad_cut_bounds.py \
  --edl renders/my-short/my-short.edl.json \
  --srt episode.srt \
  --max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02 --write
```

The helper:

- reads the cue immediately before and after each internal run;
- moves internal joins by up to `--max-pad` seconds (use 0.05 for tight cuts);
- stops `--guard` seconds (use 0.02) before the neighbouring cue, so the
  previous/next word is never pulled into the clip;
- starts tight on the first word (`--start-pad 0`);
- ends tight on the last word (`--end-pad 0.05`), capped before the next cue;
- moves matching `video_parts[].in/out` so video and audio keep the same
  duration;
- prints every proposed change. Without `--write` it is a dry run.

Do not force padding when the neighbouring cue is closer than the guard. A
0.02 s guard is enough for word-level cues; for sentence-level or translated
cues, verify manually and extend only enough to complete the word. Re-run the
helper after any EDL timing change, then rebuild captions because the chunk
offsets changed.

### 6.6 Cap internal pauses to the reference profile

Do not leave dead air inside a selected piece. Reference Shorts keep natural
breaths of about 0.20–0.30 s. When two consecutive word cues are separated by a
gap longer than 0.40 s, cut the middle and leave 0.10 s of room tone on each
side. The resulting pause is about 0.20 s.

```bash
python3 scripts/trim_internal_pauses.py \
  --edl renders/my-short/my-short.tracked.edl.json \
  --srt episode.srt \
  --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write
```

The helper splits both audio chunks and matching video parts. Moving-crop
keyframes are rebased to each new piece, so the framing stays on the same source
frames. This only handles pauses *inside* a piece; gaps between separately
assembled source ranges are EDL joins. Run this before the final
`pad_cut_bounds.py` pass so the new split edges get the tight guard.

Because the EDL now has more chunks, rebuild the clip-relative word SRT before
rebuilding captions. If the old word SRT has manual wording fixes, remap it
instead of rebuilding from the raw source SRT:

```bash
python3 scripts/remap_words_srt.py \
  --old-edl archive/pre-trim/my-short.tracked.edl.json \
  --old-words archive/pre-trim/my-short.words.srt \
  --new-edl renders/my-short/my-short.tracked.edl.json \
  --out renders/my-short/my-short.words.srt
```

If there are no manual fixes, build it from the source SRT:

```bash
python3 scripts/build_words_from_edl.py \
  --edl renders/my-short/my-short.tracked.edl.json \
  --srt episode.srt \
  --out renders/my-short/my-short.words.srt
```

Then run `group_word_srt.py`, `make_2word_srt.py`, `clean_caption_srt.py`, and
`make_shorts_ass.py` as usual.

---

## 7. Step 4 — Verify cut boundaries

**The SRT is not proof that a cut is clean.** A translated SRT can start or end
on a different word than the speaker. Run `pad_cut_bounds.py` first, then verify
with Whisper before rendering.

### 7.1 Automatic verification

```bash
python3 scripts/verify_cuts.py \
  --video source.mp4 \
  --times start,00:10:04.500,00:10:15.000,end \
  --window 2.5 \
  --language "<lang>"
```

For a final rendered file, use the final MP4 and clip-relative times:

```bash
python3 scripts/verify_cuts.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --times start,15.8,37.0,end
```

The script prints a transcript for each window and saves
`cut_<label>.txt` next to the video.

### 7.2 Manual verification

```bash
ffmpeg -y -ss 00:09:58 -t 14 -i source.mp4 \
  -vn -ac 1 -ar 16000 -c:a pcm_s16le /tmp/cut_check.wav
./transcribe.sh /tmp/cut_check.wav -l "<lang>" -m 1
```

Read the word-level SRT around the planned in/out.

### 7.3 Rules

- First word of the clip: first word of a sentence, or a deliberate
  mid-sentence hook.
- Last word: last word of a sentence, followed by punctuation or a clear pause.
- No word is clipped at the start or end.
- The clip may start directly on the first word and end directly on the last
  word. Do not add a pause. If a word is clipped, extend only enough to
  complete it. Never let the next word leak in.
- Keep natural internal micro-pauses of about 0.20-0.30 s. Cut anything longer
  than 0.40 s down to about 0.20 s; do not leave a 0.5-2.4 s gap. Use 20-30 ms
  fades at the joins.
- For assembled parts, check both sides of every join.
- If a cut is mid-sentence or mid-word, extend/move it to the nearest word
  boundary and update the EDL, caption offsets, and any card timing.
- If a translated SRT says “about that…” but the English starts earlier on
  “we were talking…”, trust the audio.

Common traps:

- SRT cue starts inside the first word.
- SRT cue ends before the final consonant.
- A comma in the translation where the spoken sentence continues.
- A translated cue omits a short interjection (`Yeah`, `Right`) and starts late.

---

## 8. Step 5 — Build the vertical master

Dry run first:

```bash
python3 scripts/build_vertical_master.py \
  --edl renders/my-short/my-short.edl.json --dry-run
```

Render:

```bash
python3 scripts/build_vertical_master.py \
  --edl renders/my-short/my-short.edl.json
```

Outputs:

- `<output>` — clean vertical master, no captions.
- `<output>.cmd.txt` — the exact ffmpeg command used.

### 8.1 Video chain

Each part:

```text
fps=30
setpts=PTS-STARTPTS
crop=405:720:X:0
scale=1080:1920:flags=lanczos
unsharp=5:5:0.5:5:5:0
setsar=1
```

Then:

```text
concat (hard cuts) or xfade (dissolves)
eq=contrast=1.04:saturation=1.03
```

### 8.2 Audio chain

Each chunk:

```text
asetpts=PTS-STARTPTS
volume=XdB
alimiter=limit=0.95:level=false
aresample=48000
afade in/out 20–30 ms
```

Then:

```text
concat (hard joins) or acrossfade (smooth joins)
```

### 8.3 Why keep a no-subs master?

Re-crops, re-subs, translation changes, and platform variants are cheap from
the master. Never throw it away.

---

## 9. Step 6 — Build captions

### 9.1 Option A — word-level ASR (best)

Use when the spoken language is the caption language:

```bash
./transcribe.sh clip.mp4 -l "<lang>" -m 1
python3 scripts/group_word_srt.py clip.srt clip.2line.srt
python3 scripts/make_shorts_ass.py clip.2line.srt clip.highlight.ass \
  --word-srt clip.srt
```

`group_word_srt.py` respects pauses, punctuation, max 6 words, max 2 lines,
and a minimum font size. Its grouping logic is language-neutral and loads
language-specific rules from `languages/<code>.json`.

The language is selected in this order:

1. `--language <code>`.
2. The `language` field in a sibling `<stem>.json` written by Whisper.
   For example, `clip.srt` looks for `clip.json`.
3. A sibling `<stem>.lang` file containing the language code.
4. The best text match against the available `languages/*.json` files.
5. Neutral defaults if no language matches.

Current language files: `bg`, `en`, `es`, `pt`, `fr`, `de`, `it`, `id`, `vi`,
`tr`, `ru`, `uk`, `hi`, `ar`, `zh`, `ja`, `ko`, `th`. Derived SRTs get a
matching `.lang` sidecar so later scripts inherit the detected language.
Chinese, Japanese, and Thai use character/grapheme tokens; they are not
full dictionary word segmentation. Arabic, Devanagari, and Thai fonts are
bundled in `fonts/`; CJK fonts are resolved through `fc-match`.

Extra overrides can be merged with a JSON config or CLI flags:

```bash
python3 scripts/group_word_srt.py clip.srt clip.2line.srt \
  --config grouping_words.json
```

The config has four optional lists:

```json
{
  "bad_end": ["WORD_A", "WORD_B"],
  "bad_start": ["WORD_C"],
  "abbrev": ["ABBR."],
  "merge_pairs": [["LEFT", "RIGHT", "FUSED"]]
}
```

`bad_end` and `bad_start` penalize function words at cue edges. `abbrev` lists
punctuation-ending tokens that are not sentence ends. `merge_pairs` repairs a
token split into two cues. The same values can be passed with `--bad-end`,
`--bad-start`, `--abbrev`, and `--merge-pair`. See `languages/README.md` for
the schema and how to add a language.

### 9.2 Option B — existing/translated SRT (practical)

Use when you have a translated SRT whose timings are approximate.

For one continuous interval:

```bash
python3 scripts/make_words_from_srt.py \
  episode.srt \
  --start 00:10:00.000 --end 00:10:15.000 \
  --out-prefix renders/my-short/my-short
```

For a multi-segment EDL:

```bash
python3 scripts/build_caption_srt.py \
  --srt episode.srt \
  --edl renders/my-short/my-short.edl.json \
  --out-prefix renders/my-short/my-short
```

If specific cues are late/early, add a cue map:

```bash
python3 scripts/build_caption_srt.py \
  --srt episode.srt \
  --edl renders/my-short/my-short.edl.json \
  --out-prefix renders/my-short/my-short \
  --cue-map renders/my-short/cue_map.json
```

Cue map format:

```json
{
  "12": { "start_source": "00:01:02.500", "end_source": "00:01:05.000" },
  "13": { "start_source": "00:01:05.000", "end_source": "00:01:07.200" }
}
```

Keys are SRT cue numbers (1-based). Values are source-relative times. The
builder maps them into the final clip using the EDL’s audio-chunk offsets.

### 9.3 Force two words per line

```bash
python3 scripts/make_2word_srt.py \
  renders/my-short/my-short.words.srt \
  renders/my-short/my-short.2line.srt \
  renders/my-short/my-short.2line.optimized.srt \
  --size 133
```

This writes `|` between rendered lines. Long pairs that do not fit at 133 px
become one-word lines; do not shrink the font just to fit a pair.

### 9.4 Clean caption text

```bash
python3 scripts/clean_caption_srt.py \
  renders/my-short/my-short.2line.optimized.srt \
  renders/my-short/my-short.2line.optimized.srt
```

This removes terminal punctuation at the end of each cue and long dashes
(`—`, `–`). Mid-sentence commas are kept. Quotation marks that would be left
unmatched are dropped. Run this before generating the ASS.

### 9.5 Render the ASS

```bash
python3 scripts/make_shorts_ass.py \
  renders/my-short/my-short.2line.optimized.srt \
  renders/my-short/my-short.highlight.ass \
  --word-srt renders/my-short/my-short.words.srt \
  --break-marker '|' \
  --size 133
```

Defaults:

| Parameter | Value |
|---|---|
| Canvas | 1080×1920 |
| Font | Roboto Bold |
| Size | 133 px |
| Horizontal scale | 78% |
| Text | white |
| Active word | orange `&H0000A5FF&` |
| Outline | 6 px black |
| Shadow | 3 px black |
| Position | `(540, 1520)` |
| Max lines | 2 |
| Words per line | 2 where possible |

Full caption rules: [`CAPTION_STYLE.md`](CAPTION_STYLE.md).

---

## 10. Step 7 — Burn captions

```bash
ffmpeg -y -i renders/my-short/my-short.master_nosubs.mp4 \
  -vf "ass=renders/my-short/my-short.highlight.ass:fontsdir=fonts" \
  -c:v libx264 -crf 18 -preset medium -pix_fmt yuv420p \
  -c:a copy -shortest -movflags +faststart \
  renders/my-short/my-short_vertical.mp4
```

Notes:

- `fontsdir` must point to the folder containing the `.ttf` files.
- `Error opening memory font 'LICENSE'` is harmless.
- When extracting QA frames from a video with burned ASS, put `-ss` **after**
  `-i`; otherwise libass may evaluate against the wrong PTS and captions can
  appear missing.

---

## 11. Step 8 — QA

### 11.1 Automatic QA

```bash
python3 scripts/qa_short.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --master renders/my-short/my-short.master_nosubs.mp4 \
  --times 0.5,3,15,30
```

It writes `contact.jpg`, `contact_master.jpg`, QA frames, prints stream info,
and checks audio mean/peak.

### 11.2 Cut-boundary QA

```bash
python3 scripts/verify_cuts.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --times start,15.8,37.0,end
```

### 11.3 Visual checklist

- [ ] Speaker or engaged participant visible in every shot; reaction shots are allowed.
- [ ] No banner-only, empty-chair, or table-only frames.
- [ ] Face not cut by the crop.
- [ ] Speaker framing is uniform: crown ~5–12% from top, no excess ceiling/wall
      space, medium/medium-close scale across cuts; same camera angle uses the
      same crop size and y ([`FRAMING.md`](FRAMING.md)).
- [ ] Tightened crops have the right zoom/quality balance at final size in
      normal playback and on 100% frames: acceptably clear, no distracting
      softness/blockiness/halos (not 100% crispness required); no crop jumps
      across a camera cut.
- [ ] No more than 2 caption lines.
- [ ] 2 words per line where possible; long-word exceptions readable.
- [ ] Active word highlight works; no layout shift.
- [ ] Text does not cover eyes/face.
- [ ] Bottom 400 px clear of text.
- [ ] Text does not overflow 1080 px during the 101% pop.
- [ ] Logo/branding not awkwardly cut (optional).
- [ ] No freeze or silent tail.
- [ ] Face zooms are 6–10%, 1.5–3 s, on a key phrase; no zoom on an
      already-close shot; captions stay stable.
- [ ] Video and audio both run to the end.

### 11.4 Audio checklist

- [ ] Mean −18…−14 dB.
- [ ] Peak below −1 dB.
- [ ] No clicks at cuts.
- [ ] No sudden level jump between chunks.
- [ ] No music over the voice unless intentional and ducked.

---

## 12. Step 9 — Package

Write a `README.md` for every short using
[`templates/short_README.md`](templates/short_README.md):

- EDL table: source in/out, duration, crop X, why;
- camera cuts and crop changes;
- audio joins and omitted material;
- caption pipeline commands;
- QA frames checked;
- known issues/exceptions;
- final output path.

Keep:

- final MP4;
- no-subs master;
- ASS;
- word SRT;
- optimized 2-line SRT;
- contact sheet;
- README.

---

## 13. Transitions and effects

**Default: hard cuts at camera cuts.** A transition should not hide a bad cut;
fix the cut instead. Use effects at assembly joins, time jumps, or deliberate
chapter breaks.

Quick rules:

- Camera cut inside a continuous shot → hard cut, no effect.
- Speaker off-camera or a listener’s reaction is stronger → hard cut to the
  reaction shot; keep the audio continuous.
- Speaker walks/drifts within a shot → smooth keyframed crop (smoothstep,
  dead zone, speed limit); don’t chase with a fast pan.
- Assembled source chunks → 20–30 ms audio fades or 80–200 ms audio crossfade.
- Visual dissolve → matching video `xfade` + audio `acrossfade`; keep the
  durations equal.
- Dip to black → fade out the outgoing part and fade in the incoming part;
  keep it 0.12–0.3 s.
- J-cut / L-cut → start the next audio before the video cut (J) or let the
  previous audio run over the next video (L).
- Face zoom / punch-in → 6–10%, 1.5–3 s, 1–2 per short, on a key phrase; use
  `apply_face_zoom.py` on the no-subs master before captions.

Full recipes and exact ffmpeg filter graphs:
[`TRANSITIONS.md`](TRANSITIONS.md).

---

## 14. Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Captions missing in QA frame | `-ss` before `-i` with burned ASS | Put `-ss` after `-i` |
| Captions too wide / shrunk | 2 words do not fit at 133 px | Split into one-word lines; do not shrink below 133 |
| Line breaks not preserved | ASS generator auto-wrapped | Use `--break-marker '|'` and an optimized SRT |
| Speaker drifts out of crop | Camera pan or cut | Split at the cut, or use a moving crop |
| Wide angle looks tiny / too much ceiling above speaker | Full-height 9:16 crop kept on a distant source angle | Tighten to speaker (`crop.width/height/y`, keep 9:16) and cut top; same preset for every part from that angle (`FRAMING.md`) |
| Tightened crop looks noticeably blurry/soft in normal playback | Zoom/quality balance pushed too far for source sharpness/bitrate | Don't force 100% crispness either: back off zoom ~10–15% until acceptably clear, or use a real closer angle/reaction shot; a slightly wider clear shot beats a tight blurry one |
| Speaker shrinks or jumps scale between angles | Inconsistent framing presets per camera angle | Match crop scale/headroom across shots; prefer real closer angle or reaction shot over over-zoom |
| Banner-only shot | Static crop on a reverse angle | Re-crop the other side for that shot |
| Audio/video drift after concat | Missing `asetpts` / VFR | `setpts`/`asetpts` per part; `fps=30`; `aresample=48000` |
| Clicks at cuts | Audio cut mid-waveform | 10–30 ms fades or crossfades |
| Font fallback | `fontsdir` wrong | Point to `fonts/`; check `fontselect` |
| `Error opening memory font 'LICENSE'` | libass loads every file in fontsdir | Harmless; ignore |
| Captions out of sync | SRT cue drift or segment offset | Fix the cue map or the word SRT offset globally |
| Video/audio duration mismatch | `xfade`/`acrossfade` shortened one side | Match joins on both sides, or trim with `--duration-source` |
| Trailing freeze after audio ends | Encoded video is longer than audio from per-part frame rounding | Rebuild with `--duration-source audio` (default) or burn with `-shortest` |
| First word clipped | Start is at or after the word start | Start slightly earlier or fix the cue, then verify with Whisper |
| Last word clipped | End is before the word end | Extend the out-point slightly or fix the cue, then verify with Whisper |
| Neighbouring word audible at a cut | Padding crossed the previous/next cue | Re-run `pad_cut_bounds.py`; increase `--guard` or reduce `--max-pad`/`--end-pad` |
| Long dead air inside a Short | Long internal pause between word cues | Run `trim_internal_pauses.py --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write`; rebuild the word SRT with `build_words_from_edl.py` |

---

## 15. Definition of done

- [ ] 1080×1920, 30 fps, H.264/AAC.
- [ ] 30–90 s; hook in the first 2 s.
- [ ] Speaker or engaged participant visible in every shot; reaction shots are
      allowed; no banner-only frames.
- [ ] Captions 2 words per line where possible, max 2 lines.
- [ ] Active word highlight works; no layout shift.
- [ ] Text clear of face and bottom 400 px.
- [ ] Audio mean −18…−14 dB; peak below −1 dB; no clicks.
- [ ] Start tight on the first word; end tight on the last word; no added pause at the start, end, or joins.
- [ ] Pacing passes `analyze_pacing.py`: median gap <= 0.30 s, p90 <= 0.45 s, longest gap <= 0.45 s, pause share <= 15%.
- [ ] First 1-2 seconds use the strongest hook; no slow lead-in.
- [ ] Every cut verified with Whisper; first/last words complete.
- [ ] Video and audio both run to the end; no freeze or silent tail.
- [ ] Final MP4 + master + ASS + SRTs + README + contact sheet saved.

---

## 16. Reference docs

- [`MEMORY.md`](MEMORY.md) — production rules, crop patterns, caption timing,
  QA philosophy.
- [`CAPTION_STYLE.md`](CAPTION_STYLE.md) — exact ASS style, grouping algorithm,
  animation, fitting rules.
- [`TRANSITIONS.md`](TRANSITIONS.md) — hard cuts, audio fades/crossfades,
  video dissolves, dip to black, J/L cuts, push-ins, text cards.
- [`templates/initial_prompt.md`](templates/initial_prompt.md) — first prompt
  for a new MP4: timestamped-transcript check, ASR fallback, ranked moments.
- [`templates/reference_analysis.md`](templates/reference_analysis.md) — pacing
  and breath study for a set of reference Shorts.
- [`languages/README.md`](languages/README.md) — language-specific grouping
  rules and how they are auto-selected.
