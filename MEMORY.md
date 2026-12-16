# Shorts Production Memory — Generic Rules

The production-level rules behind the pipeline. Use this with
[`README.md`](README.md) (the step-by-step recipe) and
[`TRANSITIONS.md`](TRANSITIONS.md) (effects).

---

## 1. Output contract

| Property | Target |
|---|---|
| Resolution | 1080×1920 |
| Frame rate | 30 fps |
| Video | H.264, `yuv420p`, CRF 18 |
| Audio | AAC 48 kHz stereo, mean −18…−14 dB, peak below −1 dB |
| Duration | 30–90 s; sweet spot 45–65 s |
| Crop | Speaker, listener, or another participant visible at all times; reaction shots are valid; speaker framing uniform across shots (`FRAMING.md`) |
| Captions | 2 words per line where possible, max 2 lines |
| Style | Roboto Bold 133 px, white, orange active word |
| Safe area | Bottom 400 px clear of text |
| Package | final MP4 + master + ASS + SRTs + README + contact sheet |

Folder convention:

```text
renders/<slug>/
├── <slug>_vertical.mp4
├── <slug>.master_nosubs.mp4
├── <slug>.highlight.ass
├── <slug>.words.srt
├── <slug>.2line.optimized.srt
├── <slug>.2line.srt
├── contact.jpg
├── contact_master.jpg
└── README.md
```

---

## 2. Golden rules

1. **The hook is the first 1-2 seconds.** Start on the strongest word,
   question, claim, or image. No intro, no slow lead-in. If the first two
   seconds are not the strongest reason to watch, recut.
2. **One short = one idea.** Do not compress the whole conversation.
3. **Cut on the word and leave no dead air.** Never cut mid-word. Start tight
   on the first word and end tight on the last word. Do not add a pause at the
   start, end, or joins. Keep only the speaker's natural micro-pauses, about
   0.20-0.30 s; cut anything longer than 0.40 s down to about 0.20 s. Use 20-30
   ms audio fades and a 0.02 s guard so the neighbouring word is not pulled in.
   Verify the actual spoken audio with Whisper before rendering; the subtitle
   SRT alone is not proof that the cut is clean.
4. **Check the source for camera cuts.** A single static crop fails when the
   speaker moves or the source cuts to a reverse angle.
5. **Always show a person — speaker, listener, or another participant.**
   Reaction shots are valid and often stronger than holding a stale speaker
   shot. If the speaker is off-camera, show an engaged listener. Never leave a
   banner, empty set, or table only.
6. **Captions are for reading, not transcription.** 2 words per line, max 2
   lines. Do not shrink below 133 px just to fit a pair.
7. **Do not cover the face.** Text sits around `y=1520` over the chest/table.
8. **QA frames at every shot change.** Do not trust the timeline; inspect
   frames.
9. **Keep a no-subs master.** It makes re-crops and re-subs cheap.
10. **Record the EDL and crop choices** in the short’s `README.md`.
11. **Never hide a bad cut with a freeze or invented text.** Extend to a real
    sentence boundary or shorten the short.
12. **Transitions are for joins, not for hiding cuts.** Hard cut at camera
    cuts; use fades/crossfades at assembly joins.
13. **Never use long dashes.** Do not use em dashes, en dashes, or horizontal
    bars in titles, descriptions, subtitles, metadata, or any published text.
    Use a comma, colon, parentheses, or a plain hyphen instead. Write ranges
    with a plain hyphen, for example `80-90`.
14. **15 frames is a search window, not output silence.** At 30 fps, 15 frames
    is 0.5 s, which is exactly the pause that makes viewers scroll. Use it only
    to locate the word in the source; the final cut stays tight with 20-30 ms
    fades.
15. **Frame the speaker, not the source frame.** A full-height 9:16 crop is the
    baseline, not a rule. If an angle is wide, leaves too much ceiling/wall
    above the head, or makes the speaker a tiny full-body figure, tighten the
    crop toward the speaker (`crop.width/height/y`, preserving 9:16) and cut
    the top so the crown sits ~5–12% from the top. Keep framing uniform across
    all shots and use the same crop preset for every part from one camera
    angle. Do not over-zoom an already-tight shot, a soft 1080p source, or a
    two-person/reaction/context shot where the other participant matters.
    Balance zoom and image quality — the goal is the right balance, not 100%
    crispness or maximum zoom. Judge at final size in normal playback and on
    100% frames: mild upscale softness is acceptable when the framing gain is
    real; if softness/blockiness is distracting, back off ~10–15% zoom or use a
    real closer angle/reaction shot. A slightly wider clear shot beats a tight
    blurry one, but don't keep a tiny distant speaker just because it's
    native-sharp. Full rules: [`FRAMING.md`](FRAMING.md).

---

## 3. Moment selection

For a new long video, start from `templates/initial_prompt.md`. It uses a
three-stage workflow: whole-source analysis first, then full candidate
discovery, then a top-impact selection. Do not start the generation pipeline
until the user approves the selected set and content refinements are done.
After that approval, proceed end-to-end through EDL, cut verification, master,
captions, burn, and QA.

For a YouTube-hosted source, `yt-dlp` can also supply published/auto captions
as a **wording reference** (README §4.1.1). Treat rolling auto captions as text
only: dedupe them, never feed the raw rolling SRT to the caption scripts, and
still run Whisper with `-m 1` for word-level timing.

### 3.1 Whole-source analysis first

Read the **entire** transcript before choosing moments, and write `analysis.md`
(template: `templates/analysis.md`):

- one-sentence thesis;
- argument or teaching in 4-9 timestamped movements;
- core claims, convictions, or lessons, and the application or takeaway it asks
  of the viewer/listener;
- emotional and rhetorical arc;
- audience or interlocutor role;
- key illustrations and whether they are message-central or supporting;
- misreadings, sensitive lines, and context a short must keep;
- implications for the short set.

A keyword search is not an analysis. If the source is a different format
(interview, panel, narrative, tutorial), adapt the labels but keep the same
depth.

### 3.2 Keep every candidate

Put **every** candidate in `moments.md`, including message-central moments,
tension, mirror, application, closing, curiosity, supporting, evergreen, and
experimental pieces. Note each candidate's message role. Do not delete
runner-ups because they are not in the top set; they are useful for later
batches, alternate angles, and platform tests.

### 3.3 Select the top-impact set

Using the whole-source analysis, choose the top 3 (or the number the user asks
for) from the full list. Prefer a set that forms an arc:

- **mind → mirror → will**;
- **thesis → tension → application**;
- **problem → turn → call**.

Non-contiguous assembly is allowed. Each selected short must stand alone and be
30-90 seconds. Promote the selected set to `index.md`; keep the runner-ups in
`moments.md` with `hold` status. Explain why each selected short is in and why
the main runner-ups are not. If the source has no clear central message, say so
and select the best standalone candidates instead of forcing an arc.

### 3.4 Selection rules

Choose a self-contained 30-90 second passage (45-65 is the sweet spot):

- starts on a very strong hook;
- ends on a sentence, punchline, or question;
- has no added pause at the start, end, or joins;
- has one clear emotional/intellectual hook;
- can be understood without the rest of the episode.

You may assemble **non-contiguous parts**. Keep the audio continuous across
cuts that are supposed to feel continuous. Cut on the word. If a jump feels
unnatural, use a 20-30 ms audio fade or a short visual dissolve.

If the first line is setup or filler, move the first cut later onto the
strongest existing claim or question. Use `scripts/trim_edl_start.py`; do not
invent a line. A strong hook is usually the thesis, the conflict, or the
question. Do not open on a setup phrase, a transition, or a frequency
lead-in.

If the strongest line is deep in the short and trimming would leave it too
short, use `scripts/assemble_edl_ranges.py` to put that range first and the
body second. Ranges must not overlap, then remap the old word SRT.

Build the EDL before touching ffmpeg. Use exact source times, but treat SRT
cue times as approximate anchors. Start tight on the first word and end tight
on the last word. Before verifying, run `scripts/pad_cut_bounds.py` with tight
pads (`--max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02`) so no pause
is left at a join.

---

## 4. Source inspection

### 4.1 Probe

```bash
ffprobe -v error -show_format -show_streams "$SRC" -of json
```

Note width, height, fps, duration, and audio tracks. Pick the correct audio
track explicitly.

### 4.2 Contact sheets

```bash
mkdir -p /tmp/frames
ffmpeg -y -ss 00:10:00 -t 120 -i "$SRC" \
  -vf "fps=1,scale=320:-1,tile=5x4" -frames:v 1 /tmp/frames/contact.jpg
```

Look for camera cuts, reverse angles, speaker positions, and shots where the
speaker is off-screen.

### 4.3 Scene detection

```bash
ffmpeg -v info -ss 00:10:00 -t 120 -i "$SRC" \
  -vf "select='gt(scene,0.10)',showinfo" -f null - 2>&1 \
  | grep -o 'pts_time:[0-9.]*' | cut -d: -f2
```

Use a threshold around `0.08–0.15`. Cross-check with the contact sheet. Scene
detection is a hint, not truth.

### 4.4 Crop coordinates and speaker framing

**Frame the speaker, not the source frame.** [`FRAMING.md`](FRAMING.md) is the
canonical policy; apply it before and after `track_faces.py`.

For a 16:9 source, the baseline full-height 9:16 crop is:

```text
base_h = source_height
base_w = round(base_h * 9 / 16)
x = clamp(face_center_x - base_w / 2, 0, source_width - base_w)
```

Examples of baseline (and comfortable tighter range):

| Source | Baseline | Speaker crop range |
|---|---|---|
| 1280×720 | `405×720` | ~`300×533`–`405×720` (1.0–1.35×) |
| 1920×1080 | `608×1080` | ~`450×800`–`608×1080` (1.0–1.35×) |
| 3840×2160 | `1215×2160` | ~`810×1440`–`1215×2160` (1.0–1.5×, up to ~`608×1080` at 2× if sharp) |

If the full-height crop leaves too much ceiling/wall above the head
(crown below ~15% from the top) or makes the speaker tiny, use a tighter 9:16
crop:

```text
crop_h = round(source_height / zoom)     # zoom > 1
crop_w = round(crop_h * 9 / 16)
crop_y = clamp(round(crown_y - headroom * crop_h),
               0, source_height - crop_h)  # headroom ~0.07–0.10; min 0.05
crop_x(t) = clamp(round(face_center_x(t) - crop_w / 2),
                  0, source_width - crop_w)
```

- Raising `crop_y` cuts the top (removes ceiling/wall and lifts the crown);
  once at max, reduce `crop_h` to zoom more and recompute `crop_y`.
- Target crown ~5–12% from top (aim 7–10%), eyes in upper third, face margin
  10–15% of crop width, 9:16 always preserved.
- In EDL parts set `crop.width`, `crop.height`, `crop.y` and keep tracking x
  with `crop.keyframes`. Recompute x from face centers; if an old face-centred
  crop of width `old_w` was unclamped, `x_new = x_old + (old_w - new_w)/2`,
  then clamp to `0 .. source_width - new_w`.
- Apply one framing preset to **every part from the same camera angle** in the
  short/episode, and record it in `episode.md`/`source.md` (e.g.
  `stage-wide: 450×800 y=280`). Keep speaker scale within ~25–30% across cuts.
- Judge at final 1080×1920 size in normal playback and on 100% frames; 1080p
  beyond ~1.35–1.5× is often visibly soft. Aim for the right balance between
  zoom and acceptable clarity: mild upscale softness is fine when the framing
  gain is real, but if softness/blockiness is distracting, reduce zoom ~10–15%
  at a time or use a real closer camera angle/reaction shot. A slightly wider
  clear shot beats a tight blurry one; don't chase 100% crispness or keep a
  tiny distant speaker just because it is native-sharp.

### 4.5 Crop decision tree

- **Baseline static crop** when the shot is stable and the speaker already sits
  well in frame (crown ~5–12% from top, medium/medium-close scale).
- **Tighter speaker crop + top cut** when the angle is too wide, has excess
  ceiling/wall above the head, or looks small next to the short's other shots.
  Set `crop.width/height/y` preserving 9:16, keep x tracking the face, and reuse
  the same preset for every part from that camera angle.
- **Keep as-is / do not tighten** if already a close-up or well-framed medium
  shot, if the tightened crop looks noticeably soft/blurry in normal playback,
  or if tightening cuts off an engaged listener, reaction, gesture, or context
  that the shot needs. Balance zoom and quality: back off zoom until it reads
  acceptably clearly, or prefer a real closer source angle/reaction shot; don't
  force a blurry crop and don't chase pixel-perfect crispness.
- **Split the visual EDL at a camera cut** when:
  - the source cuts to a reverse angle;
  - the speaker moves left/right;
  - the crop would land on a banner, empty chair, or listener for more than
    ~1 second.
- **Moving crop** when the camera pans/zooms or the speaker walks/drifts:
  ```text
  crop=405:720:x='if(lt(t,3.5),400-250*t/3.5,150)':y=0
  ```
  `t` is clip-relative after `setpts=PTS-STARTPTS`. Test start/middle/end.
- **Reaction shot** when the speaker is off-camera or a listener’s reaction is
  stronger than the speaker’s face. Crop the listener/participant, keep the
  audio continuous, and return to the speaker when they speak again.
- **Do not use a moving crop** on a static shot — it adds unnecessary motion.
- **Never animate a crop across a camera cut** and never alternate a tight
  speaker shot with a tiny distant wide shot from the same camera angle.

### 4.6 Reaction shots

Reaction shots are a creative choice, not only a fallback.

- Use when the speaker is off-camera, the listener’s face carries the emotional
  beat, the speaker says something that lands better on a reaction, or the
  short needs a break from a long talking-head.
- Keep them roughly 1.5–5 s. Do not ping-pong between every sentence.
- Cut on a pause, sentence boundary, or clear reaction beat; keep the audio
  continuous.
- Choose an engaged listener; avoid phone-checking, looking away, or eyes
  closed.
- If the reaction is a different camera angle, split the visual EDL at the cut
  and use a separate crop.
- A reaction shot can cover an off-camera speaker or a jump cut, but it must
  not hide a bad audio cut or a missing word.
- Captions continue over the reaction; the sentence must remain readable.

### 4.7 Smooth crop moves for a walking/drifting speaker

- Prefer `scripts/track_faces.py`: YuNet detection + tracking + constrained
  path in one step; it rewrites the EDL crops and can write debug sheets.
- Parameters are measured from the footage by default (`--preset auto`): face
  size sets the margin, face speed sets the hold band + smoothing time constant
  + speed limit, and a locked-off shot becomes a static crop.
- The hold band (`--hold`, fraction of crop width) stops the crop chasing 1-2 px
  head bobs: it moves only after the face leaves the band. This is the main
  difference between a calm talking-head crop and a jittery one. Presets `talking-head`,
  `lecture`, `dynamic`, `static` override it.
- Manual CSV: convert with `scripts/make_crop_track.py` (qp planner default):
  ```bash
  python3 scripts/make_crop_track.py \
    --csv face_track.csv \
    --crop-width 1216 \
    --source-width 3840 \
    --out crop_track.json
  ```
  Output is dense 15 fps `linear` keyframes. Use `--planner legacy` for sparse
  `smoothstep` "move, then hold" beats.
- The planner keeps the face inside its margin box at all times; the speed
  limit only shapes how eagerly it follows.
- Keep 10–15% margin between the face and the crop edge.
- Split at camera cuts; never animate the crop across a cut.
- If the speaker leaves the frame, cut to a reaction shot or a wider shot; do
  not chase with a violent pan.
- Check frames at every keyframe and between them.

---

## 5. The EDL model

The EDL separates:

- **`video_parts`** — visual source intervals and crops, joined in order. Use
  one part per camera shot.
- **`audio_chunks`** — audio source intervals, joined in order. Use one chunk
  per continuous audio piece. A chunk can span several video parts.

The total video and audio durations must match within ~0.15 s. Each `xfade` or
`acrossfade` shortens the total by its duration.

```json
{
  "source": "../../source.mp4",
  "output": "my-short.master_nosubs.mp4",
  "video_parts": [
    { "in": "00:10:00.000", "out": "00:10:04.500", "crop": { "x": 700 } },
    { "in": "00:10:04.500", "out": "00:10:15.000", "crop": { "x": 500 } }
  ],
  "audio_chunks": [
    { "in": "00:10:00.000", "out": "00:10:15.000", "gain_db": 4.5 }
  ]
}
```

Full schema and examples: `examples/edl.example.json`,
`examples/edl.assembled.example.json`, `examples/edl.reaction.example.json`,
and `examples/edl.moving-crop.example.json`.

---

## 6. Cut verification

The SRT is **not** proof that a cut is clean. A translated SRT can start or end
on a different word than the speaker.

### 6.1 Verify with Whisper

```bash
ffmpeg -y -ss 00:09:58 -t 14 -i "$SRC" \
  -vn -ac 1 -ar 16000 -c:a pcm_s16le /tmp/cut_check.wav
./transcribe.sh /tmp/cut_check.wav -l "<lang>" -m 1
```

Read the word-level SRT around the planned in/out. For a multi-segment EDL,
check both sides of every join.

### 6.2 Protect internal joins, start tight and cut tight

Cue times are approximate. `scripts/pad_cut_bounds.py` reads the source SRT and
sets tight boundaries. Start directly on the first word, end directly on the
last word, and leave no added pause at any join. Use a maximum 0.05 s handle to
avoid clipping a word, then stop:

```bash
python3 scripts/pad_cut_bounds.py \
  --edl renders/my-short/my-short.edl.json \
  --srt episode.srt \
  --max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02 --write
```

- Internal joins are tight (up to 0.05 s). The start is tight on the first
  word; the end is tight on the last word with at most 0.05 s, capped before
  the next cue.
- Do not add a longer hold. If you need a handle to find a difficult word, keep
  it in the source or the verification file, not as silence in the final.
- If the previous/next cue is closer than the 0.02 s guard, it adds no padding
  on that side and prints a warning. Verify manually; never pull in the
  neighbouring word.
- Word-level cues give the tightest boundary. With sentence-level or translated
  cues, verify with Whisper and extend only enough to complete the word.
- It moves matching `video_parts[].in/out` too, so video and audio keep the same
  duration. Check the printed report; if a video boundary did not match, align
  it manually.
- Re-run it after any EDL timing change, then verify with Whisper and rebuild
  captions (the chunk offsets changed).

### 6.3 Cap internal pauses to the reference profile

Reference Shorts keep natural breaths of about 0.20-0.30 s. They do not leave
0.5-2.4 s gaps. When two consecutive word cues are separated by a gap longer
than 0.40 s, cut the middle and leave 0.10 s of room tone on each side:

```bash
python3 scripts/trim_internal_pauses.py \
  --edl renders/my-short/my-short.tracked.edl.json \
  --srt episode.srt \
  --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write
```

- This is for pauses *inside* one piece. Gaps between separately assembled
  source ranges are EDL joins, not internal pauses.
- The helper splits both audio chunks and matching video parts. Moving-crop
  keyframes are rebased to each new piece; check the printed warning if a crop
  uses `x_expr`. Run it before the final `pad_cut_bounds.py` pass so the split
  edges get the tight guard.
- Never cut at the very start/end of a piece or through a word.
- The helper uses SRT gaps, which are approximate. Run `analyze_pacing.py` on
  the final render and listen to every flagged gap.
- Rebuild the clip-relative word SRT with `build_words_from_edl.py`, or remap
  the old one with `remap_words_srt.py` when it has manual wording fixes, then
  rebuild captions (the chunk offsets changed).

### 6.4 Rules

- First word: first word of a sentence, or a deliberate mid-sentence hook.
- Last word: last word of a sentence, followed by punctuation or a clear pause.
- No word is clipped at the start or end.
- The clip may start directly on the first word and end directly on the last
  word. Do not add a pause. If a word is clipped, extend only enough to
  complete it. Never let the next word leak in.
- Keep natural internal micro-pauses of about 0.20-0.30 s. Cut anything longer
  than 0.40 s down to about 0.20 s; do not leave a 0.5-2.4 s gap. Use 20-30 ms
  fades at the joins.
- For assembled parts, the last word of part N and the first word of part N+1
  must form a natural boundary.
- If a cut is mid-sentence, extend/move it to the nearest word boundary and
  update the EDL, caption offsets, and any card timing.
- The spoken audio is the source of truth, not the subtitle cue boundaries.

### 6.5 Reference pacing check

Run this on every candidate render before release:

```bash
python3 scripts/analyze_pacing.py \
  --video renders/my-short/my-short_vertical.mp4 \
  --words renders/my-short/my-short.words.srt
```

Targets: lead <= 0.15 s, tail <= 0.20 s, median gap <= 0.30 s, p90 <= 0.45 s,
longest gap <= 0.45 s, pause share <= 15%, rate >= 2.0 w/s (target 2.4+). The script labels
each long gap with RMS and spectral centroid, so a real breath can be told
apart from near silence. It exits non-zero on a hard failure.

### 6.6 Common traps

- The translated cue starts on “about that…” while the English sentence starts
  earlier on “we were talking…”.
- The translated cue ends on “understanding” but the English word continues
  past the cut.
- A comma/full stop in the translation where the spoken sentence continues.
- A cue omits a short interjection (`Yeah`, `Right`) and starts late.
- A cut just before the next word can include the first 30–50 ms of it; use a
  20–30 ms fade-out to mask it.

---

## 7. Vertical master

### 7.1 Video chain

```text
fps=30
setpts=PTS-STARTPTS
crop=405:720:X:0
scale=1080:1920:flags=lanczos
unsharp=5:5:0.5:5:5:0
setsar=1
concat (hard cuts) or xfade (dissolves)
eq=contrast=1.04:saturation=1.03
```

### 7.2 Audio chain

```text
asetpts=PTS-STARTPTS
volume=XdB
alimiter=limit=0.95:level=false
aresample=48000
afade in/out 20–30 ms
concat (hard joins) or acrossfade (smooth joins)
```

### 7.3 Levels

- Measure the source with `volumedetect`.
- Typical gain is +2 to +6 dB.
- Target mean −18…−14 dB; peak below −1 dB.
- If chunks have different levels, normalize each chunk before joining.
- Use `alimiter` before fades with `level=false`; the default auto-level would
  raise the output back to 0 dBFS. If AAC still overshoots, lower `limit`.

### 7.4 Transitions

See [`TRANSITIONS.md`](TRANSITIONS.md). Default: hard cut at camera cuts, short
audio fades at assembly joins, optional video dissolve + audio crossfade at
time jumps.

### 7.5 Face zoom / close-up emphasis

A face zoom is a deliberate visual emphasis, not a default. It varies the
rhythm of a talking-head and tells the viewer “this sentence matters”.

- **1–2 per short.** More than that feels like a zoom gimmick.
- **6–10% peak zoom**, held **1.5–3 s**, on a key phrase: the thesis, the turn,
  the emotional peak, the punchline, a short quote.
- **Slow push-in** (4–6% over 3–6 s) for building intensity. **Punch-in**
  (6–10%, 1.5–3 s) for one word/sentence. **Real close-up cut** when the
  source already has a tighter angle — prefer it over digital zoom.
- Apply to the **no-subs master before captions**. Never zoom a video with
  burned ASS; the captions will scale and may clip.
- Keep eyes in the upper third; do not crop forehead or chin; leave 10–15%
  margin around the face.
- Ramp in/out over 0.25–0.4 s with smoothstep; no snap zoom.
- Keep audio continuous; do not cut audio at the zoom boundary.
- Check frames at the start, peak, and end; check captions stay below the face
  and inside the safe area.
- 1080p source: 6–10% digital zoom is usually safe; 4K: 15–20%.
- Do not zoom an already-close shot, a fast-moving speaker, a camera pan, or
  across a camera cut. Split first, then zoom.
- Do not use a zoom to hide a bad cut or a missing word.

Helper:

```bash
python3 scripts/apply_face_zoom.py \
  --input renders/my-short/my-short.master_nosubs.mp4 \
  --output renders/my-short/my-short.zoom.master_nosubs.mp4 \
  --start 12.0 --end 15.0 --zoom 1.08 --ramp 0.3 \
  --center-x 0.5 --center-y 0.42
```

---

## 8. Captions

### 8.1 Timing source

**Option A — word-level ASR (best):**

```bash
./transcribe.sh clip.mp4 -l "<lang>" -m 1
python3 scripts/group_word_srt.py clip.srt clip.2line.srt
python3 scripts/make_2word_srt.py \
  clip.srt clip.2line.srt clip.2line.optimized.srt --size 133
python3 scripts/make_shorts_ass.py \
  clip.2line.optimized.srt clip.highlight.ass \
  --word-srt clip.srt --break-marker '|'
```

Caption scripts load `languages/<code>.json` using `--language`, a sibling
Whisper JSON file, a sibling `.lang` file, or a script/text match, and write
`.lang` sidecars for derived SRTs. Current languages: `bg`, `en`, `es`, `pt`,
`fr`, `de`, `it`, `id`, `vi`, `tr`, `ru`, `uk`, `hi`, `ar`, `zh`, `ja`, `ko`,
`th`. Add a language file under `languages/` instead of hardcoding rules in
scripts. CJK/Thai currently use character tokens, not dictionary segmentation.

**Option B — existing/translated SRT (practical):**

- One continuous interval: `scripts/make_words_from_srt.py`.
- Multi-segment EDL: `scripts/build_caption_srt.py` with the same EDL.
- Optional cue map for cues that are late/early.

**YouTube captions pulled with `yt-dlp` are not a timing source.** They are
rolling, overlap and repeat lines, so dedupe them before reading. Use them to
correct Whisper's wording and verify quotes; keep Whisper `-m 1` as the
word-level timing source. See README §4.1.1.

### 8.2 Layout

- 2 words per rendered line where possible.
- Max 2 lines per cue.
- Do not shrink below 133 px just to fit a pair; use a one-word line.
- Long words that cannot fit as a pair go on their own line.
- Keep the active word orange; the rest white.
- Text block centered at `x=540`, bottom anchored at `y=1520`.
- Bottom 400 px clear for platform UI.
- **No terminal punctuation** at the end of a cue (`. , ! ? … ; :`).
- **No em/en dashes**; replace a dash between words with a comma.
- Mid-sentence commas are allowed and should be kept.
- Drop quotation marks that would be left unmatched.
- Run `scripts/clean_caption_srt.py` on the optimized SRT before generating the
  ASS.

### 8.3 Timing fixes

- If captions drift globally, adjust the word SRT offset once; do not nudge
  individual ASS events.
- If one segment is off, remap that segment’s cue timings in the cue map.
- If a cue starts inside a word, move the source in-point earlier; the caption
  cue anchor can stay approximate.

Full style rules: [`CAPTION_STYLE.md`](CAPTION_STYLE.md).

---

## 9. QA

### 9.1 Visual

- Speaker or engaged participant visible in every shot; reaction shots are allowed.
- No banner-only, empty-chair, or table-only frames.
- Face not cut by the crop.
- Speaker framing is uniform: crown ~5–12% from top, no excess ceiling/wall,
  medium/medium-close scale across cuts; same camera angle uses the same crop
  size/`y` ([`FRAMING.md`](FRAMING.md)).
- Tightened crops balance zoom and quality: acceptably clear at final size in
  normal playback (mild softness okay, no distracting blur/blockiness/halos);
  if too soft, zoom was reduced or a closer angle used instead; no crop jump
  across a camera cut.
- Max 2 caption lines; 2 words per line where possible.
- Active word highlight works; no layout shift.
- Text clear of eyes/face and bottom 400 px.
- No text overflow during the 101% pop.
- Logo/branding not awkwardly cut (optional).

### 9.2 Audio

- Mean −18…−14 dB; peak below −1 dB.
- No clicks at cuts.
- No sudden level jump between chunks.
- No music over the voice unless intentional and ducked.

### 9.3 Sync

- Check the first caption, a middle caption, and the last caption.
- If captions drift, adjust the word SRT offset globally.
- If only one segment is off, remap that segment.

### 9.4 Cut boundaries

- Run `scripts/pad_cut_bounds.py` with tight pads: start tight on the first
  word, end tight on the last word, no added pause.
- Transcribe the first 3–5 s and last 3–5 s of the final video.
- For assembled parts, transcribe every join.
- The first and last words must be complete, not fragments.
- No pause at the start, end, or joins. A 0.05 s handle is the maximum.
- If the last word is cut, extend the source out-point; do not add a freeze or
  text card.

### 9.5 Contact sheet

```bash
ffmpeg -i "$FINAL" \
  -vf "fps=1/2,scale=270:-1,tile=5x4" -frames:v 1 contact.jpg
```

---

## 10. Packaging

Write `renders/<slug>/README.md` with:

- message role and why this short is in the selected set;
- link to the episode `analysis.md`;
- EDL table: source in/out, duration, crop X, why;
- camera cuts and crop changes;
- audio joins and omitted material;
- subtitle pipeline commands;
- QA frames checked;
- known issues/exceptions;
- final output path.

Keep final MP4, no-subs master, ASS, word SRT, optimized 2-line SRT, grouped
SRT, contact sheet, and README.

When one video produces many shorts, use the episode-grouped workspace
structure in [`WORKSPACE.md`](WORKSPACE.md) (“Many shorts from one video”):
`sources/<episode>/`, `projects/<episode>/shorts/<NN_slug>/`,
`index.md`/`moments.md`, `review/`, `archive/`, `tmp/<episode>/` and
`published/<episode>/`.

---

## 11. Generic patterns

### Pattern A — continuous interval with camera cuts

- One audio chunk.
- Several video parts, one per camera shot.
- Hard cuts between video parts; audio continuous.
- Verify the in/out words; the internal cuts do not cut audio.

### Pattern B — assembled chunks

- Several audio chunks with 20–30 ms fades or 80–200 ms crossfades.
- Video parts may be hard-cut or dissolved.
- Verify both sides of every join.
- Keep video/audio durations matched. Per-part frame rounding can make the
  encoded video a few frames longer; the builder defaults to audio duration,
  trims to it, and warns when the actual streams drift by more than 0.05 s.

### Pattern C — reaction shots and off-camera speakers

- Reaction shots are valid creative choices, not only fallbacks.
- Use when the speaker is off-camera, a listener’s reaction carries the
  emotional beat, or the short needs a break from a talking-head.
- Keep them roughly 1.5–5 s; do not ping-pong between every sentence.
- Cut on a pause, sentence boundary, or reaction beat; keep the audio
  continuous.
- Choose an engaged listener; avoid phone-checking, looking away, or eyes
  closed.
- If the source has no usable face for a long stretch, reconsider the moment or
  use a detail shot (hands/table) for a few seconds only.

### Pattern D — moving crop on a tilt/pan

- Use only when the source camera moves or the speaker drifts.
- Start/end the crop on the face; test start/middle/end.
- Do not use a moving crop on a static shot.

### Pattern E — multi-speaker short

- Follow the active speaker’s side of the table.
- When the source cuts away, show the listener or another engaged participant.
- Keep the captions continuous even when the visual speaker changes.
- Verify the first/last word of each speaker’s segment.

---

## 12. Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Captions missing in QA frame | `-ss` before `-i` with burned ASS | Put `-ss` after `-i` |
| Captions too wide / shrunk | 2 words do not fit at 133 px | Split into one-word lines; do not shrink below 133 |
| Line breaks not preserved | ASS generator auto-wrapped | Use `--break-marker '|'` and an optimized SRT |
| Speaker drifts out of crop | Camera pan or cut | Split at the cut, or use a moving crop |
| Banner-only shot | Static crop on a reverse angle | Re-crop the other side for that shot |
| Audio/video drift after concat | Missing `asetpts` / VFR | `setpts`/`asetpts` per part; `fps=30`; `aresample=48000` |
| Clicks at cuts | Audio cut mid-waveform | 10–30 ms fades or crossfades |
| Peak stays at 0 dB after limiting | `alimiter` auto-level re-raises the output | Use `alimiter=limit=0.95:level=false`; lower `limit` if AAC still overshoots |
| Font fallback | `fontsdir` wrong | Point to `fonts/`; check `fontselect` |
| `Error opening memory font 'LICENSE'` | libass loads every file in fontsdir | Harmless; ignore |
| Captions out of sync | SRT cue drift or segment offset | Fix the cue map or the word SRT offset globally |
| Video/audio duration mismatch | `xfade`/`acrossfade` shortened one side | Match joins on both sides, or trim with `--duration-source` |
| Trailing freeze after audio ends | Encoded video is longer than audio from per-part frame rounding | Rebuild with `--duration-source audio` (default) or burn with `-shortest` |
| First word clipped | Start is at or after the word start | Start slightly earlier or fix the cue, then verify with Whisper |
| Last word clipped | End is before the word end | Extend the out-point slightly or fix the cue, then verify with Whisper |
| Neighbouring word audible at a cut | Padding crossed the previous/next cue | Re-run `pad_cut_bounds.py`; increase `--guard` or reduce `--max-pad`/`--end-pad` |
| Long dead air inside a Short | Long internal pause between word cues | Run `trim_internal_pauses.py --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write`; rebuild the word SRT with `build_words_from_edl.py` |
| `CUDA out of memory` on `turbo` | Less than ~6 GB free VRAM | Close GPU apps, use CPU, or build whisper.cpp with `large-v3-turbo` (README §2.2) |
| `whisper not found` | No `./venv`, `../venv`, or binary on `PATH` | `python3 -m venv venv && ./venv/bin/pip install -r requirements.txt`, or set `WHISPER_BIN` |

---

## 13. Definition of done

- [ ] 1080×1920, 30 fps, H.264/AAC.
- [ ] 30–90 s; hook in the first 2 s.
- [ ] Speaker or engaged participant visible in every shot; reaction shots are
      allowed; no banner-only frames.
- [ ] Speaker framing is uniform and tightened where the source angle is wide:
      crown ~5–12% from top, no excess ceiling/wall, same camera angle uses the
      same crop preset ([`FRAMING.md`](FRAMING.md)).
- [ ] Captions 2 words per line where possible, max 2 lines.
- [ ] Active word highlight works; no layout shift.
- [ ] Text clear of face and bottom 400 px.
- [ ] Audio mean −18…−14 dB; peak below −1 dB; no clicks.
- [ ] Every cut verified with Whisper; first/last words complete.
- [ ] Video and audio both run to the end; no freeze or silent tail.
- [ ] Final MP4 + master + ASS + SRTs + README + contact sheet saved.

---

## 14. Tool map

| Tool | Purpose |
|---|---|
| `scripts/build_vertical_master.py` | EDL → vertical master; static/moving/keyframed crops (with `crop.width/height/y` overrides for tighter speaker framing), hard cuts or xfade, audio chunks, fades/acrossfade. |
| `FRAMING.md` | Speaker framing policy: when to crop tighter/cut top, zoom limits, uniformity across angles, QA checklist. |
| `scripts/pad_cut_bounds.py` | EDL + source SRT → tight joins with 0.05 s maximum handles and 0.02 s guard, start tight on the first word, end tight on the last word, and move matching video boundaries. |
| `scripts/trim_internal_pauses.py` | EDL + word SRT → cap gaps longer than 0.40 s to about 0.20 s, split matching video parts, and rebase moving-crop keyframes. |
| `scripts/trim_edl_start.py` | Move the first cut later to start on a stronger hook, dropping earlier chunks and rebasing the first crop. |
| `scripts/assemble_edl_ranges.py` | Build a new EDL from ordered, non-overlapping source ranges for a cold open plus body. |
| `scripts/build_words_from_edl.py` | Source SRT + multi-chunk EDL → clip-relative word SRT after pause trimming. |
| `scripts/remap_words_srt.py` | Existing clip-relative word SRT (with manual wording fixes) + old/new EDL → remapped word SRT. |
| `scripts/analyze_pacing.py` | Rendered Short + word SRT → lead, tail, median/p90/max gap, pause share, rate, and per-gap audio spectrum. Fails the release outside the reference profile. |
| `scripts/make_crop_track.py` | Face-position CSV → crop keyframes. qp planner (default) or legacy dead zone + speed limit. |
| `scripts/track_faces.py` | YuNet face tracking + subject choice + EDL crop rewrite. |
| `scripts/apply_face_zoom.py` | Smooth 6–10% face zoom/punch-in on a time range; apply to the no-subs master before captions. |
| `scripts/build_caption_srt.py` | Multi-segment EDL + source SRT → word/grouped SRTs; optional cue map. |
| `scripts/language_rules.py` | Language config loader, script/vocabulary detection, tokenization, case, and punctuation helpers. |
| `scripts/make_words_from_srt.py` | One continuous interval + source SRT → word/grouped SRTs with language-aware tokenization. |
| `scripts/group_word_srt.py` | Word-level SRT → 2-line grouped SRT; language-neutral with rules loaded from `languages/<code>.json`. |
| `scripts/make_2word_srt.py` | Grouped SRT → 2-unit-per-line SRT with `|` breaks; language-aware units, separator, case, and font. |
| `scripts/clean_caption_srt.py` | Language-aware terminal punctuation, quotes, and dash cleanup. |
| `scripts/make_shorts_ass.py` | SRT → styled ASS with active-word highlight; language-aware font, case, separator, and tokenization. |
| `scripts/qa_short.py` | Contact sheets, QA frames, stream/audio checks. |
| `scripts/verify_cuts.py` | Whisper verification around cuts/joins. |
| `scripts/new_short.py` | Scaffold a new short folder + EDL + README. |
| `transcribe.sh` | Portable Whisper wrapper; resolves `./venv`, `../venv`, `WHISPER_BIN`, or `PATH`. |
| `yt-dlp` | Optional: pull YouTube published/auto captions as a wording reference (README §4.1.1); not a timing source. |
| `templates/initial_prompt.md` | First prompt for a new long video: transcript, whole-source analysis, full candidate list, top-impact selection, approval gate. |
| `templates/analysis.md` | Scaffold for whole-source analysis: thesis, movements, core teaching, emotional arc, audience role, illustrations, sensitive lines, implications for shorts. |
