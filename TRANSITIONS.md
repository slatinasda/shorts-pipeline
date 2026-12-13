# Transitions, Fades and Effects — Generic Recipes

The default edit is a **hard cut at every camera cut**. Effects are for
assembly joins, time jumps, or deliberate chapter breaks. A transition must
never hide a bad cut: fix the cut first, then decide whether a transition helps.

This file gives exact ffmpeg recipes. All examples assume 1080×1920, 30 fps,
H.264/AAC. Adapt sizes and paths.

---

## 1. Decision table

| Situation | Video | Audio |
|---|---|---|
| Camera cut inside one continuous shot | Hard cut | Continuous; no audio edit |
| Two source chunks assembled from the same conversation | Hard cut, or 0.12–0.25 s dissolve if the jump feels harsh | 20–30 ms fades, or 0.08–0.2 s crossfade |
| Time jump (hours/days later) | Dip to black, 0.15–0.3 s | Fade out/in or crossfade |
| Chapter break / quote card | Card with 0.15 s fade in/out | Room tone or short silence |
| Emphasis on a word | 6–10% punch-in | No audio change |
| Next speaker starts before the visual cut | Hard cut | J-cut (next audio starts early) |
| Previous speaker continues over next visual | Hard cut | L-cut (previous audio runs late) |
| Speaker off-camera or a listener reacts | Hard cut to the reaction shot | Continuous; no audio edit |
| Speaker walks/drifts within a shot | Smooth keyframed crop (smoothstep, dead zone, speed limit) | Audio unchanged |
| Speaker crosses a camera cut | Hard cut at the cut; new crop for the new shot | Continuous; do not animate the crop across the cut |

Rules:

- One effect per join. Do not stack a dissolve, a zoom, and a flash.
- Keep transitions 0.12–0.3 s. Longer feels like a slideshow.
- Match the audio transition to the video transition.
- Never use a transition to cover a clipped word or a missing shot.
- Check frames at the start, middle, and end of every effect.

---

## 2. Hard cut (default)

Video:

```text
[v0][v1]concat=n=2:v=1:a=0[v]
```

Audio (duration-preserving):

```text
[a0][a1]concat=n=2:v=0:a=1[a]
```

Use hard cuts at camera cuts. If the audio clicks, add 10–30 ms fades to each
chunk (next section), not a video transition.

---

## 3. Audio-only smoothing

### 3.1 Short fades (duration-preserving)

Best for hard cuts between assembled chunks. Each chunk fades out/in over
20–30 ms, so there is no click and the total duration is unchanged.

```text
[0:a]asetpts=PTS-STARTPTS,volume=4.5dB,alimiter=limit=0.95:level=false,
     aresample=48000,afade=t=in:st=0:d=0.025,
     afade=t=out:st=9.975:d=0.025[a0];
[1:a]asetpts=PTS-STARTPTS,volume=3.0dB,alimiter=limit=0.95:level=false,
     aresample=48000,afade=t=in:st=0:d=0.025,
     afade=t=out:st=14.975:d=0.025[a1];
[a0][a1]concat=n=2:v=0:a=1[a]
```

The `afade=t=out:st=...` start is `chunk_duration - fade_duration`.

In the EDL this is:

```json
{
  "audio_chunks": [
    { "in": "00:10:00.000", "out": "00:10:10.000",
      "fade_in": 0.025, "fade_out": 0.025 },
    { "in": "00:12:00.000", "out": "00:12:15.000",
      "fade_in": 0.025, "fade_out": 0.025,
      "join": { "type": "cut" } }
  ]
}
```

### 3.2 Audio crossfade (shortens total by D)

Use when the audio jump is jarring and a short dip is not enough.

```text
[a0][a1]acrossfade=d=0.15:c1=tri:c2=tri[a]
```

The result is `dur0 + dur1 − 0.15`. If the video is hard-cut and must keep its
length, either:

- extend the outgoing chunk by 0.15 s at the source, or
- trim the video by 0.15 s, or
- accept the 0.15 s shorter audio and add `-shortest`.

In the EDL:

```json
{ "join": { "type": "acrossfade", "duration": 0.15 } }
```

### 3.3 Which one?

- Same room, same speaker, sentence boundary → 20–30 ms fades.
- Different acoustic space, time jump, or emotional reset → 100–200 ms
  crossfade.
- Do not crossfade two different words into each other. Cut on a pause.
- Protect internal joins with `scripts/pad_cut_bounds.py` first: start tight on
  the first word, keep a small end tail, and stop before the next cue so the
  transition never blends in the neighbouring word.

---

## 4. Video dissolve / crossfade

Use `xfade` for a visual dissolve. The offset is always:

```text
offset = accumulated_duration - transition_duration
```

### 4.1 Two parts

Part A = 5.0 s, part B = 6.0 s, dissolve = 0.25 s:

```text
[0:v]fps=30,setpts=PTS-STARTPTS,crop=405:720:700:0,
     scale=1080:1920:flags=lanczos,setsar=1[v0];
[1:v]fps=30,setpts=PTS-STARTPTS,crop=405:720:500:0,
     scale=1080:1920:flags=lanczos,setsar=1[v1];
[v0][v1]xfade=transition=fade:duration=0.25:offset=4.75[v]
```

- `offset = 5.00 − 0.25 = 4.75`
- total duration = `5.00 + 6.00 − 0.25 = 10.75`

### 4.2 Three parts

A = 5.0, B = 6.0, C = 7.0, each dissolve = 0.25:

```text
[v0][v1]xfade=transition=fade:duration=0.25:offset=4.75[x1];
[x1][v2]xfade=transition=fade:duration=0.25:offset=10.50[x2]
```

- after A+B: `10.75`
- second offset: `10.75 − 0.25 = 10.50`
- total: `10.75 + 7.00 − 0.25 = 17.50`

### 4.3 Matching audio

For every video dissolve, use an audio crossfade of the same duration:

```text
[a0][a1]acrossfade=d=0.25:c1=tri:c2=tri[a]
```

If you do not want an audio crossfade, do not use a video dissolve at that
join; use a hard cut with 20–30 ms audio fades.

### 4.4 Transition names

Useful `xfade` transitions:

```text
fade          cross-dissolve (default)
fadeblack     through black
fadewhite     through white
dissolve      noise dissolve
wipeleft      wipe left
wiperight     wipe right
slideleft     slide left
slideright    slide right
smoothleft    smooth slide
circleopen    circular reveal
circleclose   circular close
```

Keep it simple: `fade` or `fadeblack` for most edits. Wipes and slides feel
like a different genre; use them only if the source style supports it.

---

## 5. Dip to black / dip to white

A dip to black is a fade-out followed by a fade-in. It does not need extra
duration.

Part A = 5.0 s, part B = 6.0 s, fade = 0.2 s:

```text
[0:v]fps=30,setpts=PTS-STARTPTS,scale=1080:1920,
     fade=t=out:st=4.8:d=0.2[v0];
[1:v]fps=30,setpts=PTS-STARTPTS,scale=1080:1920,
     fade=t=in:st=0:d=0.2[v1];
[v0][v1]concat=n=2:v=1:a=0[v]
```

- Part A fades to black over its last 0.2 s.
- Part B fades in from black over its first 0.2 s.
- The hard cut at black reads as a dip.

For a held black gap, insert a black source:

```text
color=c=black:s=1080x1920:r=30:d=0.15[vblack];
[v0][vblack][v1]concat=n=3:v=1:a=0[v]
```

Audio:

```text
[a0]afade=t=out:st=4.8:d=0.2[a0f];
[a1]afade=t=in:st=0:d=0.2[a1f];
[a0f][a1f]concat=n=2:v=0:a=1[a]
```

Use `fade=t=out:color=white` / `fade=t=in:color=white` for a white flash-dip.
Use sparingly.

---

## 6. J-cut and L-cut

### J-cut — next audio starts before the visual cut

The viewer hears the next speaker before seeing them. This pulls attention
forward.

Example: visual A ends at 10.0 s; visual B starts at 10.0 s; audio B starts at
9.6 s and fades in over 0.4 s.

```text
[0:a]atrim=0:10,asetpts=PTS-STARTPTS[a0];
[1:a]atrim=9.6:20,asetpts=PTS-STARTPTS,
     adelay=9600|9600,volume=0.9[a1];
[a0][a1]amix=inputs=2:duration=longest:normalize=0[a]
```

- `adelay` is in milliseconds per channel.
- `normalize=0` prevents `amix` from lowering the voice. On older ffmpeg,
  omit it and compensate with volume.
- Add a short fade-in on `a1` to avoid a click.

### L-cut — previous audio continues over the next visual

The viewer sees the next shot while the previous speaker finishes. Reverse the
same idea: keep audio A running for 0.4 s over visual B.

```text
[0:a]atrim=0:10.4,asetpts=PTS-STARTPTS[a0];
[1:a]atrim=10.0:20,asetpts=PTS-STARTPTS,
     adelay=10400|10400[a1];
[a0][a1]amix=inputs=2:duration=longest:normalize=0[a]
```

Keep the overlap 0.2–0.5 s. Longer overlaps make the speakers talk over each
other.

---

## 7. Face zoom, push-in and punch-in

A face zoom is a deliberate visual emphasis. It varies the rhythm of a
talking-head and tells the viewer “this sentence matters”. Use it sparingly.

**Recommendation:** 1–2 zooms per short, roughly **6–10%**, held for
**1.5–3 s**, on a key phrase — not every sentence.

### 7.1 When to use

Use a face zoom on:

- the thesis sentence or the turn of the argument;
- the emotional peak or the punchline;
- a short quote you want the viewer to remember;
- a reaction shot where the listener’s face carries the beat (4–6% is enough).

Do **not** use a face zoom:

- on a shot that is already a close-up;
- while the speaker is moving fast or the camera is panning;
- across a camera cut — split first, then zoom one side;
- on a low-resolution source where 8% already looks soft;
- on every sentence, or as a substitute for a better cut.

### 7.2 How much and how long

| Type | Best for | Amount | Duration |
|---|---|---|---|
| Slow push-in | Building intensity over a paragraph | 4–6% | 3–6 s |
| Punch-in | One word or one sentence | 6–10% | 1.5–3 s |
| Real close-up cut | The source already has a tighter angle | n/a | 1.5–5 s |

Prefer a real close-up cut when the source has one. Digital zoom loses
sharpness; 1080p source usually tolerates 6–10%, 4K tolerates 15–20%.

### 7.3 Slow push-in

A slow 4–6% push over 3–6 s adds energy without a cut:

```text
[0:v]fps=30,setpts=PTS-STARTPTS,
     zoompan=z='min(zoom+0.0007,1.06)':d=1:s=1080x1920:fps=30,
     setsar=1[v]
```

`zoompan` can jitter on some footage. An alternative is to scale up and crop
with a time expression:

```text
[0:v]fps=30,setpts=PTS-STARTPTS,
     scale=1166:2074,crop=1080:1920:
       x='(iw-1080)/2':y='(ih-1920)/2'[v]
```

### 7.4 Punch-in on a word

Split the clip, scale one segment, then concat. Example: 6% punch from 5.0 to
7.0 s:

```text
[0:v]trim=0:5,setpts=PTS-STARTPTS,fps=30[v0];
[0:v]trim=5:7,setpts=PTS-STARTPTS,fps=30,
     scale=1145:2035,crop=1080:1920[v1];
[0:v]trim=7:10,setpts=PTS-STARTPTS,fps=30[v2];
[v0][v1][v2]concat=n=3:v=1:a=0[v]
```

- 6–10% is enough. 20% looks like a mistake unless it is a comedy beat.
- Keep the audio continuous; do not cut the audio at the punch.
- Use punch-ins on key words, not every sentence.

### 7.5 Smooth face zoom helper

For a zoom that ramps in, holds, and ramps out, use:

```bash
python3 scripts/apply_face_zoom.py \
  --input renders/my-short/my-short.master_nosubs.mp4 \
  --output renders/my-short/my-short.zoom.master_nosubs.mp4 \
  --start 12.0 --end 15.0 \
  --zoom 1.08 \
  --ramp 0.3 \
  --center-x 0.5 --center-y 0.42
```

Then burn captions onto the zoomed master.

- Apply it to the **no-subs master**, not to a video with burned captions; the
  captions would scale and clip.
- `--center-y 0.42` keeps the eyes in the upper third; adjust per shot.
- The helper uses smoothstep for the ramp, so there is no snap.
- Check frames at the start, peak, and end of the zoom.

### 7.6 Quality rules

- Keep the eyes in the upper third; do not crop the forehead or chin.
- Leave 10–15% margin around the face.
- Ramp in/out over 0.25–0.4 s; no snap zoom.
- Keep audio continuous; do not cut audio at the zoom boundary.
- Check captions still sit below the face and inside the safe area.
- If the face is already large in frame, use a reaction shot or a cut instead
  of more zoom.
- Do not use a zoom to hide a bad cut or a missing word.

---

## 8. Text and quote cards

Use cards at natural chapter breaks, not to hide a bad cut and never to invent
words the speaker did not say.

### 8.1 Black card with drawtext

```bash
ffmpeg -y -f lavfi -i "color=c=black:s=1080x1920:r=30:d=1.6" \
  -vf "drawtext=fontfile=fonts/Roboto-Bold.ttf:text='QUOTE':\
fontcolor=white:fontsize=80:x=(w-text_w)/2:y=(h-text_h)/2" \
  -c:v libx264 -crf 18 -pix_fmt yuv420p card.mp4
```

Then fade it in/out and concat:

```text
[0:v]fade=t=in:st=0:d=0.15,fade=t=out:st=1.45:d=0.15[vcard];
[v0][vcard][v1]concat=n=3:v=1:a=0[v]
```

For styled captions, render the card text with the same ASS generator and a
1.6 s ASS file instead of `drawtext`.

### 8.2 Audio under a card

- Keep 0.3–0.5 s of room tone or a low drone.
- Or use silence; do not leave a loud music sting unless it is intentional.
- Fade the voice out before the card and in after it.

---

## 9. Music and ducking (optional)

Voice first. If you add music:

```text
[music]volume=0.18,afade=t=in:st=0:d=0.5[m];
[voice][m]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[a]
```

- Keep music 15–20 dB below the voice.
- Duck under the voice with `sidechaincompress` or a simple volume envelope.
- Do not use music with vocals under a talking-head short.
- Check licensing.

---

## 10. Sync and duration rules

- Every `xfade` shortens the video by its duration.
- Every `acrossfade` shortens the audio by its duration.
- Keep the video and audio totals within 0.15 s.
- If only one side crossfades, extend that side’s last chunk by the crossfade
  duration or trim the other side.
- Use `build_vertical_master.py --duration-source shortest|video|audio` only
  when you intentionally want one side to define the length.
- After any effect, run `qa_short.py` and `verify_cuts.py` again.

---

## 11. Reaction cuts and cutaways

A reaction cut is a hard cut to a listener or another participant while the
audio continues. It is not a transition effect; it is an edit choice.

Use it when:

- the speaker is off-camera;
- a listener’s reaction carries the emotional beat;
- the speaker says something that lands better on a reaction;
- the short needs a break from a long talking-head;
- you need to cover a jump cut or a missing speaker angle.

Rules:

- Keep reaction shots roughly **1.5–5 s**. Return to the speaker when they
  speak again or when the reaction stops carrying the scene.
- Cut on a pause, sentence boundary, or a clear reaction beat.
- Keep the audio continuous. If the audio is from one continuous source
  interval, do not cut it just because the video changes.
- Choose an engaged listener. Avoid phone-checking, looking away, or eyes
  closed.
- Do not ping-pong between speaker and listener every sentence.
- A reaction shot must not hide a bad audio cut or a missing word. Fix the
  audio first.
- Captions continue over the reaction; the sentence must remain readable.

The EDL can use a different source interval for the reaction video while the
audio stays on the speaker’s continuous interval:

```json
{
  "video_parts": [
    {
      "label": "SPEAKER",
      "in": "00:10:00.000",
      "out": "00:10:06.000",
      "crop": { "x": 700 }
    },
    {
      "label": "REACTION",
      "in": "00:10:06.000",
      "out": "00:10:10.000",
      "crop": { "x": 300 }
    }
  ],
  "audio_chunks": [
    {
      "label": "A",
      "in": "00:10:00.000",
      "out": "00:10:10.000",
      "gain_db": 4.5
    }
  ]
}
```

If the reaction comes from a different source interval and the audio also
jumps, use a separate audio chunk with 20–30 ms fades or an `acrossfade`.
See `examples/edl.reaction.example.json`.

---

## 12. Smooth crop moves when the speaker walks/moves

A static crop will eventually cut a moving speaker. A per-frame face tracker
will jitter. The right approach is a **smoothed, constrained camera path**.

### 12.1 Automatic (default)

Track the speaker and rewrite the EDL crops in one step:

```bash
python3 scripts/track_faces.py \
  --edl workspace/projects/<episode>/shorts/<slug>/<slug>.edl.json \
  --out-edl workspace/projects/<episode>/shorts/<slug>/<slug>.tracked.edl.json \
  --csv-dir workspace/projects/<episode>/shorts/<slug>/tracks \
  --debug-dir workspace/tmp/<episode>/tracks
```

This detects faces with OpenCV **YuNet** (~230 KB ONNX, CPU, ~5–12 ms/frame),
associates them across frames into track IDs, picks the subject, flags hard
camera cuts, and writes dense velocity-limited keyframes. `--debug-dir` writes
annotated contact sheets (face boxes + the crop window) so the result can be
eyeballed before rendering.

**Parameters are measured from the footage** (`--preset auto`, default). Per
part the tracker reports and uses:

| Measurement | Chooses |
|---|---|
| median face width | margin = `0.5 × face + 10 % of crop`, clamped 10–40 % |
| p95 face speed | hold band, smoothing time constant τ, speed limit |
| travel + speed | shot class: `static` / `drift` / `moving` / `dynamic` |
| `static` shot | locked crop, two keyframes, zero camera motion |

**Hold band (the "only move when needed" rule).** The crop does not move at
all while the face stays within `hold × crop_width` of the crop centre; 1–2 px
head bobs are ignored instead of being chased. When the face pushes past the
band the target pulls it back to the band edge, so the camera glides only as
far as necessary.

```
h  = clamp(0.16 - 0.20 * v95/W, 0.04, 0.14)     # hold, fraction of crop width
τ  = clamp(min(h, 0.5*margin) * W / v95, 0.12, 0.35)   # seconds
```

with `W` the crop width and `v95` the p95 face speed in px/s. A seated talk
gets a wide band (camera almost locked); a walking speaker gets a narrow one.
`τ` guarantees the move settles before the face traverses another band and
that the lag stays under half the margin — so it never reads as laggy.

Force a class with `--preset talking-head | lecture | dynamic | static`, or
override `--margin`, `--smoothness` (seconds) and `--max-speed` (px/s).

With more than one person in frame, the default `--anchor existing` reads the
part's existing `crop.x` from the EDL and follows the face nearest that point,
so a re-render keeps the editor's subject choice. `--anchor dominant` ignores
the existing crop and follows the most-detected face (use it for fresh EDLs).
Parts with only an `x_expr` pan have no single anchor and use `dominant`.

Then render the tracked EDL as usual:

```bash
python3 scripts/build_vertical_master.py --edl .../<slug>.tracked.edl.json
```

`build_vertical_master.py` splits any track longer than ~90 keyframes into
contiguous chunks automatically (FFmpeg's expression parser fails at 99 nested
`if()`s) and snaps the chunk boundaries to whole frames, so the join is
invisible and the video keeps the audio duration.

### 12.2 Manual CSV + planner

1. Sample the face centre (and, ideally, the width) in source pixels,
   0.25–0.5 s apart:
   ```text
   t,face_center_x,face_width
   0.0,700,180
   0.5,690,182
   1.0,655,178
   1.5,620,176
   ```
   The third column is optional; without it the face is assumed to be ~22 % of
   the crop width.
2. Generate keyframes with the **qp** planner (default):
   ```bash
   python3 scripts/make_crop_track.py \
     --csv face_track.csv \
     --crop-width 1216 \
     --source-width 3840 \
     --out crop_track.json
   ```
   It measures the track, then solves
   `min Σ(x_t − target_t)² + λΣ(x_t − x_{t−1})²` subject to a per-frame box
   derived from the face margin and `|Δx| ≤ max_speed/fps`. The box wins over
   the speed limit, so the face never leaves the margin. Output is dense
   (15 fps) **linear** keyframes.

   Knobs (all optional): `--preset`, `--margin`, `--smoothness` (seconds),
   `--max-speed` (px/s). `--smoothness` is the tracking time constant, so it
   behaves the same at 15, 30 or 60 fps; the internal λ is `(τ × fps)²`.

3. Paste the `crop` object into the matching `video_parts[]` entry:
   ```json
   {
     "crop": {
       "keyframes": [
         { "t": 0.0, "x": 700.0 },
         { "t": 4.0, "x": 500.0 },
         { "t": 9.0, "x": 480.0 }
       ],
       "easing": "linear"
     }
   }
   ```

### 12.3 Legacy planner (optional)

```bash
python3 scripts/make_crop_track.py \
  --csv face_track.csv --crop-width 405 --source-width 1280 \
  --planner legacy --smoothing 5 --dead-zone 0.03 --max-speed 110 \
  --out crop_track.json
```

Moving average → dead zone → speed limit → sparse keyframes with
`smoothstep`. Still the right choice for a single deliberate "move, then hold"
beat, or when numpy is unavailable.

### 12.4 Rules

- **Let the planner measure, not guess.** A static shot should produce a
  static crop; a walking speaker needs a longer time constant than a talking
  head. `--preset auto` does this from face size and speed.
- **Easing must match the sampling.** Dense keyframes (qp, 15 fps) use
  `linear`; sparse hand-made keyframes use `smoothstep`. Smoothstep on dense
  keyframes pulses (zero velocity at every sample); linear on sparse keyframes
  jerks at every keyframe.
- **Do not animate across a camera cut** — `track_faces.py` detects cuts and
  starts a fresh path; a manual track must set a new `crop` per shot.
- **Margin 10–15%** between the face and the crop edge.
- **Do not chase** a speaker who leaves the frame. Cut to a reaction shot or a
  wider shot.
- **Check frames** at every keyframe and between them. A mathematically smooth
  path can still look wrong. Use `--debug-dir` and a contact sheet of the final.

### 12.5 Manual expression

For a simple two-point move from x=700 to x=500 over 4 s:

```text
crop=405:720:x='700+(-200)*((t/4)*(t/4)*(3-2*(t/4)))':y=0
```

`u = t/4`, and `u²(3−2u)` is the smoothstep curve. It starts and ends with zero
velocity. For multiple moves, use keyframes; the assembler generates the nested
`if()` expression.

### 12.6 When to cut instead

Use a hard cut or a reaction shot instead of a crop move when:

- the speaker crosses a camera cut;
- the speaker leaves the frame;
- the move would look like a camera whip (check the crop speed);
- the background changes so much that a pan looks like a mistake;
- the move would cross a caption or the face would leave the safe area.

---

## 13. Effect checklist

- [ ] The cut is clean before the effect is added.
- [ ] The effect is 0.12–0.3 s (dissolve/dip) or 0.02–0.03 s (audio fade).
- [ ] Audio and video transitions have matching durations.
- [ ] No word is clipped by the transition.
- [ ] No transition on a camera cut inside the same shot.
- [ ] One effect per join.
- [ ] Frames checked at start/middle/end of the effect.
- [ ] Audio checked at the join for clicks or dropouts.
- [ ] The effect does not cover a face, caption, or safe area.
- [ ] Reaction shots return to the speaker and do not ping-pong every sentence.
- [ ] A moving crop stays within its face margin and never animates across a
      cut; dense paths use `linear`, sparse ones `smoothstep`; frames checked.
- [ ] The final duration still fits the 30–90 s target.
