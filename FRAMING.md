# Speaker Framing and Crop Rules

**Rule:** frame the speaker, not the source frame.

A full-height 9:16 crop is the baseline, not a requirement. The viewer should
see a consistent vertical show: the speaker is the subject, has comfortable
headroom, and does not suddenly shrink into a tiny full-body figure standing in
a large room. If a source camera angle is too wide, has too much ceiling/wall
above the head, or leaves the speaker small in frame, crop tighter toward the
speaker and cut the top until the shot matches the other angles.

This applies to every camera angle and every part cut from it. Crop planning
and QA must check framing consistency, not only whether the face stays inside
the crop.

---

## 1. Target framing

For standard speaker / talking-head shots:

| Property | Target |
|---|---|
| Aspect ratio | 9:16, always preserved (`crop_w = round(crop_h * 9 / 16)`) |
| Headroom above crown | **5–12%** of frame height (aim ~7–10%); never more than ~15% empty space above the head unless the shot is a deliberate wide cutaway |
| Eyes / face position | Eyes near the upper third; face clear of the top edge |
| Scale | Close or medium-close: head to chest/waist/hips. Wider lecture angle: head to mid-thigh/knees. Not a tiny head-to-feet figure with a large ceiling and floor |
| Face margin | 10–15% of crop width between face edge and crop edge |
| Captions | Face stays above the caption block; text sits over chest/table at `y=1520` on a 1080×1920 canvas, bottom 400 px clear |
| Consistency | Same source camera angle uses the same crop size and `y` for every part in the short/episode; adjacent angles do not jump wildly in subject scale |

Practical calibration example from a 1920×1080 wide stage angle: the default
full-height crop was `608×1080, y=0`, which put the head ~25% down from the top
and showed ceiling lights and the full body. The accepted fix was
**`450×800, y=280`** (about **1.35× zoom**, top 280 px cut, width/height still
9:16), with `x` keyframes following the face. Headroom became ~8–11%, the
speaker filled the frame like the other shots, and the banner/floor context
still read clearly.

---

## 2. Crop math: baseline vs speaker crop

Start with the baseline full-height crop:

```text
base_h = source_height
base_w = round(base_h * 9 / 16)
```

If the speaker is already well framed with that baseline, keep it. If the
angle is too wide or has too much empty space, choose a smaller 9:16 crop:

```text
zoom    = base_h / crop_h        # 1.0 = baseline, >1.0 = tighter
crop_h  = round(base_h / zoom)
crop_w  = round(crop_h * 9 / 16)

# vertical: cut the top so the crown lands in the target headroom band
crown_y   = source y of the top of the head (not the detected face box only)
headroom  = 0.07..0.10           # fraction of crop_h; 5% minimum
crop_y    = clamp(round(crown_y - headroom * crop_h),
                  0, source_height - crop_h)

# horizontal: centre the speaker and keep tracking the face
crop_x(t) = clamp(round(face_center_x(t) - crop_w / 2),
                  0, source_width - crop_w)
```

Notes:

- Increasing `crop_y` cuts the top (removes ceiling/upper wall and moves the
  crown closer to the top edge). Once `crop_y` reaches
  `source_height - crop_h`, further tightening means reducing `crop_h`
  (zooming in) and recalculating `crop_y`.
- If the crown is still too low after zooming, increase `crop_y`
  (cut more top); if the forehead gets closer than ~5% to the edge, decrease
  `crop_y` or zoom out slightly.
- `crop_h`/`crop_w` remain the source-pixel crop before scaling to 1080×1920.
  In an EDL part, set `crop.width`, `crop.height`, `crop.y` explicitly; leave
  `crop.x` or tracked `crop.keyframes` for horizontal following.
- Derive horizontal keyframes from **face-centre samples**, not from a blind
  shift. If an existing tracked crop of width `old_w` was face-centred and not
  clamped, a width change can be converted as
  `x_new = x_old + (old_w - new_w) / 2`. When in doubt, recompute from the
  track CSV or rerun `track_faces.py` on a test EDL with the new crop size.
  Clamp `x_new` to `0 .. source_width - crop_w`.

### Zoom limits by source resolution

| Source | Baseline full-height crop | Comfortable tighter speaker crop | Caution |
|---|---|---|---|
| 1280×720 | `405×720` | ~`300×533`–`405×720` (1.0–1.35×) | >1.5× starts to look soft |
| 1920×1080 | `608×1080` | ~`450×800`–`608×1080` (1.0–1.35×) | avoid going tighter than ~1.5× (`crop_h < ~720`) unless the source is unusually sharp |
| 3840×2160 | `1215×2160` | ~`810×1440`–`1215×2160` (1.0–1.5×), up to ~`608×1080` (2×) if sharp | always check actual frames; skin/hair detail is the test |

Use the real footage, not only the resolution: inspect start, middle and end
frames at final 1080×1920 size. The goal is **not 100% pixel-perfect crispness**;
it is the right balance between tighter speaker framing and acceptable image
quality. If the zoom causes obvious softness, smearing, blockiness or halos
that are noticeable in normal playback / full-screen viewing, back off in small
steps (about 10–15% less zoom, i.e. increase `crop_h`), or switch to a real
closer camera angle / reaction shot. Mild upscale softness from a modest
1.2–1.35× on 1080p is usually acceptable when the framing gain is real and it
looks fine in motion at normal viewing size.

### Zoom vs framing balance

Framing consistency and image quality are both constraints; neither should be
maximized at the other's expense. Choose the **tightest crop that keeps the
speaker well framed and the image acceptably clear** — not necessarily the
tightest possible crop, and not necessarily native-pixel sharpness.

- A slightly wider, clearly readable shot is better than a noticeably soft
  tight crop.
- Likewise, do not stay with a tiny distant speaker just because any upscale is
  marginally softer than the native close-up angle. A good moderate zoom that
  makes the speaker the subject is usually worth a little softness.
- Treat the zoom ranges above as starting points, not guarantees. Actual source
  bitrate, focus, motion, noise and compression decide the practical limit.
- Judge at the **final 1080×1920 output**, in motion / normal playback, and also
  inspect representative frames at 100% for problem areas — not on a tiny proxy
  or contact-sheet thumbnail alone.
- Check high-detail areas: eyes/eyelashes, hair edges, collar/shirt lines, and
  any text/slide in the background. Mild softness is acceptable; obvious
  smearing, blockiness, ringing or halo artifacts are not.
- Adjust in small steps: change zoom ~10–15% at a time, compare the candidate
  crops side by side, and keep the best balance — the tightest framing that
  still reads acceptably clearly, not the one with the most native sharpness.
- Do not rely on `unsharp` to rescue an obviously over-zoomed source; it only
  sharpens the blur and can add halos/noise. Mild default sharpening is fine.
- If the needed framing becomes noticeably soft at a reasonable zoom, do not
  force it: use a real closer camera angle, a reaction shot, a brief wide
  shot, or choose a different source moment.
- If framing and quality pull in opposite directions, pick the middle: a
  slightly more airy frame beats an obviously soft one, and a modest zoom with
  slight softness beats a tiny distant speaker. **Balance zoom and crop; do
  not chase 100% crispness or maximum zoom.**

---

## 3. When to crop tighter and cut the top

Do it when one or more are true:

- **The source angle is too wide for vertical:** the speaker is a small
  full-body figure surrounded by ceiling, wall, floor, chairs or a large screen.
- **Too much top space:** the crown sits more than ~15% from the top, or more
  than ~20% of the frame is empty ceiling/wall above the head.
- **The speaker reads small next to the rest of the short:** another shot in
  the same short has a medium-close speaker and this angle suddenly makes them
  shrink; tighten this angle so the cut does not feel like a different show.
- **A recurring camera angle is used in several parts:** normalize all parts
  from that angle with one crop preset (same `crop_w`, `crop_h`, `y`), not only
  the first part.
- **There is usable context you want to keep:** e.g. a banner/sign is useful,
  but the speaker is still clearly the main subject at the tighter crop.
  Prefer keeping some background over an empty room.
- **The wide angle is only a brief continuity shot:** tighten to the speaker or
  use it as a short cutaway (≤ ~1.5–2 s), not as the default talking-head view.

Apply the new crop to **every part that comes from that camera angle/shot** in
the short. If the shot is split into several EDL parts by pause trimming, copy
the same `width`/`height`/`y` to all of them and rebase keyframes.

---

## 4. When not to crop tighter or cut the top

Do not force a tighter crop when:

- **The shot is already a close-up / well-framed medium shot:** crown already
  ~5–12% from the top, face fills the screen, gestures fit. More zoom cuts the
  forehead/chin or makes the image soft.
- **The face is already large:** do not zoom on top of an already-tight shot;
  use a reaction shot or a real cut instead.
- **The zoom becomes noticeably soft at normal playback:** 1080p tighter than
  ~1.35× (below ~`crop_h` 800) or 720p tighter than ~1.35× needs a frame check;
  if it shows distracting softness, smearing or blockiness, back off zoom or
  use a real closer angle/reaction shot. **Do not chase 100% crispness, and do
  not force a noticeably blurry crop** — choose the right balance between zoom
  and acceptable clarity. Mild upscale softness is acceptable if the framing
  gain is real.
- **Two or more people matter in the frame:** a speaker/listener exchange,
  panel, interview or reaction shot where tightening would cut off the other
  engaged participant or the reaction. Split at the cut and choose the
  participant who carries the beat; do not crop a group shot down to one
  random face if the context depends on the exchange.
- **The wide shot is deliberate context / establishing:** if the room, screen
  or audience is the point and the speaker still occupies enough of the frame
  to read, keep it briefly. Never leave a banner-only, empty-chair or
  table-only frame; if the speaker is off-camera, cut to an engaged listener.
- **The speaker moves widely or leaves the crop:** a tight fixed crop will
  fail. Use tracked crop with margin/hold, a wider crop, a reaction shot, or a
  different source take. Do not chase with a fast pan.
- **It would cross a camera cut:** split the visual EDL at every camera cut and
  give each shot its own crop. Never animate a crop across a cut.
- **It pushes the head against the top edge or cuts hair/chin:** keep at least
  ~5% crown clearance and 10–15% face margin. If you cannot fit head + gesture
  + caption-safe area, zoom out or use another angle.
- **It collapses caption legibility or face visibility:** captions stay at
  `y=1520` on 1080×1920 and must not cover eyes/face or leave the safe area.
- **A wide cutaway is useful for rhythm:** a 1–2 s wide/reaction beat is fine
  for variety; return to the tightened speaker angle. Do not alternate a tight
  close-up with a distant full-room shot for every sentence.

---

## 5. Uniformity rules across a short / episode

1. **Calibrate once per source camera angle.** Record a framing preset for
   every recurring camera angle in `episode.md` / `source.md`, e.g.
   `stage-medium: 608×1080 y=0, tracked; stage-wide: 450×800 y=280, tracked`.
2. **Reuse the preset for all parts from that angle** in every short from the
   episode. Do not randomly zoom one verse and leave the next verse from the
   same camera tiny.
3. **Match scale across angles.** Jaw/head size should not jump by more than
   roughly 25–30% across a cut unless it is an intentional close-up cut. A
   genuine close-up angle can stay closer; a wide angle should be tightened to
   sit in the same visual range as the rest of the short.
4. **Keep vertical placement consistent.** Crown at ~5–12% from top; eyes in
   the upper third; caption block in the same safe zone. A shot that suddenly
   puts the face near the bottom or top feels like a mistake.
5. **One crop per camera shot.** If a shot is paused-trimmed into multiple EDL
   parts, apply one consistent crop across all pieces and continue the same
   tracked path. Rebase keyframes when splitting/retiming.
6. **Test with the real output.** Render a still or short clip at the new crop
   (or the full master), inspect start/middle/end frames, check sharpness and
   face/caption clearance, then rebuild master → captions → final → QA.
7. **Record the decision.** In the short README, note the source angle, original
   crop, final crop size/y, zoom factor, and why it was changed (e.g. "wide
   stage angle too small; 608×1080 → 450×800 y=280, 1.35×, top cut").

---

## 6. QA checklist

- [ ] Every shot shows the speaker or an engaged participant; no banner-only,
      empty-chair or table-only frames.
- [ ] Crown/headroom is ~5–12% from top; no more than ~15% empty ceiling/wall
      above the head.
- [ ] Speaker is medium/medium-close scale; not a tiny full-body figure unless
      it is a very brief wide cutaway.
- [ ] All parts from the same camera angle share the same crop size and `y`.
- [ ] Head/face scale stays reasonably uniform across cuts; no 2× size jumps.
- [ ] Face not cut; 10–15% face margin; forehead/chin intact.
- [ ] Zoom/crop balance checked at final 1080×1920 in normal playback and on
      representative 100% frames: the tightened crop is **acceptably clear**,
      with no distracting softness, blockiness or halo artifacts. It does not
      need to be pixel-perfect crisp; mild upscale softness is acceptable when
      the framing gain is real.
- [ ] If the zoom becomes obviously soft/blurry, it was backed off or a closer
      angle/reaction shot was used instead — never force a noticeably blurry crop.
- [ ] Captions remain below the face and above the bottom 400 px safe area.
- [ ] Crop does not animate across a camera cut; tracked keyframes stay on the
      speaker.
- [ ] Final contact sheet / QA frames confirm the framing matches the rest of
      the short.
