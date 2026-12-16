# {{TITLE}}

**Output:** `{{SLUG}}_vertical.mp4`
**Format:** 1080×1920, 30 fps, H.264 + AAC stereo
**Source:** `{{SOURCE}}`
**SRT:** `{{SRT}}`
**Message role:** thesis / tension / mirror / application / closing / curiosity / supporting / evergreen
**Why this short:**
**Role note:** use the role that fits the source format; the list above is a guide.

> Commands below assume the pipeline scripts are at `scripts/` relative to this
> project. Adjust the paths if the pipeline lives elsewhere.

---

## 1. Edit decision list (EDL)

| Part | Source in | Source out | Duration | Crop X | What happens |
|------|-----------|------------|----------|--------|--------------|
| 1 | | | | | |
| 2 | | | | | |

**Total:** ___ s.

### Crop / framing notes

- Part 1:
- Part 2:
- Framing rule applied (see `FRAMING.md`): crop size/y, zoom factor, why the
  source angle was tightened or left as-is.
- Zoom/quality balance: checked at final size in normal playback and on 100%
  frames; acceptably clear without distracting softness/blockiness (not 100%
  crispness required). If too soft, zoom was backed off (~10–15% steps) or a
  closer angle/reaction shot was used — balance zoom and crop.
- Same source camera angle uses the same crop size/`y` on all parts; speaker
  framing stays uniform across cuts (crown ~5–12% from top, no excess
  ceiling/wall space, face margin 10–15%).
- Reaction shots are allowed; keep them roughly 1.5–5 s and keep the audio and
  captions continuous across the visual cut.

### Audio joins

- Join 1:
- Join 2:

### Cut padding and pauses

Cap internal pauses first, then protect the new split edges:

```bash
python3 scripts/trim_internal_pauses.py \
  --edl "{{SLUG}}.tracked.edl.json" \
  --srt "{{SRT}}" \
  --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write

python3 scripts/pad_cut_bounds.py \
  --edl "{{SLUG}}.tracked.edl.json" \
  --srt "{{SRT}}" \
  --max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02 --write
```

Rebuild the word SRT with `build_words_from_edl.py` or remap the old one with
`remap_words_srt.py` when it has manual wording fixes.

---

## 2. Subtitle pipeline

| File | Purpose |
|------|---------|
| `{{SLUG}}.words.srt` | One word per cue, clip-relative |
| `{{SLUG}}.2line.srt` | Grouped cues |
| `{{SLUG}}.2line.optimized.srt` | 2-word lines with `|` breaks |
| `{{SLUG}}.highlight.ass` | Final styled captions |

### Commands

```bash
python3 scripts/build_caption_srt.py \
  --srt "{{SRT}}" \
  --edl "{{SLUG}}.edl.json" \
  --out-prefix "{{SLUG}}"

python3 scripts/make_2word_srt.py \
  "{{SLUG}}.words.srt" "{{SLUG}}.2line.srt" \
  "{{SLUG}}.2line.optimized.srt" --size 133

python3 scripts/clean_caption_srt.py \
  "{{SLUG}}.2line.optimized.srt" \
  "{{SLUG}}.2line.optimized.srt"

python3 scripts/make_shorts_ass.py \
  "{{SLUG}}.2line.optimized.srt" "{{SLUG}}.highlight.ass" \
  --word-srt "{{SLUG}}.words.srt" \
  --break-marker '|' --size 133
```

---

## 3. Video filter chain

```text
fps=30
crop=405:720:X:0
scale=1080:1920:flags=lanczos
unsharp=5:5:0.5:5:5:0
setsar=1
concat
eq=contrast=1.04:saturation=1.03
```

Audio:

```text
asetpts=PTS-STARTPTS
volume=XdB
alimiter=limit=0.95:level=false
aresample=48000
fade in/out 20–30 ms
```

---

## 4. QA

Checked frames at:

- [ ] Start tight on the first word; end tight on the last word; no added pause
      at the start, end, or joins.
- [ ] `analyze_pacing.py` passes: median gap <= 0.30 s, p90 <= 0.45 s, longest
      gap <= 0.45 s, pause share <= 15%.
- [ ] First 1-2 seconds use the strongest hook; no slow lead-in.
- [ ] Opening includes a complete first word/sentence.
- [ ] Ending includes a complete last word/sentence.
- [ ] Speaker or engaged participant visible in every shot; reaction shots are allowed.
- [ ] No banner-only, empty-chair, or table-only frames.
- [ ] Speaker framing is uniform across shots: crown ~5–12% from top, no excess
      ceiling/wall, medium/medium-close scale; tightened wide angles remain
      acceptably clear (not necessarily pixel-perfect) and use one framing
      preset per camera angle (`FRAMING.md`).
- [ ] Zoom/crop balance checked at final size in normal playback and on 100%
      frames: tightened crops are acceptably clear, not noticeably blurry;
      mild softness is fine if the framing gain is real; otherwise zoom was
      reduced or a closer angle/reaction shot was used.
- [ ] 2 words per line where possible; max 2 lines.
- [ ] Active word highlight works; no layout shift.
- [ ] No terminal punctuation or long dashes; mid-sentence commas are kept.
- [ ] Face zooms are 6–10%, 1.5–3 s, on a key phrase; no zoom on an
      already-close shot; captions stay stable.
- [ ] Text clear of face and bottom 400 px.
- [ ] 1080×1920, 30 fps.
- [ ] Audio mean −18…−14 dB, peak below −1 dB.
- [ ] Joins verified with Whisper.

### Cut-boundary transcripts

```text
start:
join 1:
join 2:
end:
```

---

## 5. Files

- `{{SLUG}}_vertical.mp4` — final deliverable.
- `{{SLUG}}.master_nosubs.mp4` — clean vertical master.
- `{{SLUG}}.highlight.ass` — styled captions.
- `{{SLUG}}.words.srt` — word timing.
- `{{SLUG}}.2line.optimized.srt` — 2-word caption text.
- `{{SLUG}}.2line.srt` — intermediate grouped SRT.
- `contact.jpg` — QA contact sheet.
- `contact_master.jpg` — master contact sheet.

### Known exceptions

-
