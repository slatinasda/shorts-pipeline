# Initial Prompt — Long Video → YouTube Shorts

Use this as the first prompt for a new source video. Replace `{{SOURCE}}` with
the source path, or point the agent at this file and the source.

This prompt has three layers:

1. **Whole-source analysis.** Understand what the whole video is teaching
   before choosing moments.
2. **Full candidate discovery.** Find every potential short, including
   supporting and curiosity pieces.
3. **Top-impact selection.** Choose the strongest set from that full list,
   with non-contiguous assembly allowed.

Keep all candidates. Selecting a top set does not delete the runner-ups.

## Hook and pacing rules

These rules override any softer padding or slow-start habit.

- **Strong hook first.** The first 1-2 seconds must be the strongest reason to
  watch. Start on the strongest word, question, claim, or image. No intro, no
  setup phrase, no transition, no frequency lead-in. If the first line is
  setup, move the first cut later onto the strongest existing line with
  `scripts/trim_edl_start.py`; do not invent a line. If the strongest line is
  deep in the short, cold-open with that range and append the body with
  `scripts/assemble_edl_ranges.py`.
- **No dead air.** Do not leave a pause at the start, end, or any join. Keep
  only the speaker's natural micro-pauses, about 0.20-0.30 s. Cut anything
  longer than 0.40 s down to about 0.20 s. Never leave a 0.5-2.4 s gap.
- **Tight cuts.** Cut on the word with 20-30 ms audio fades. Use a 15-frame
  source handle only as a search window for the word. At 30 fps, 15 frames is
  0.5 s, so do not leave that handle as silence in the final.
- **If a word is clipped,** extend only enough to complete the word, then stop.
  Do not add a breath or a beat.
- When the times are fixed, cap internal pauses first:
  `scripts/trim_internal_pauses.py --min-pause 0.40 --keep 0.10 --min-cut 0.02`.
- Then use tight padding:
  `scripts/pad_cut_bounds.py --max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02`.
- Rebuild the word SRT with `scripts/build_words_from_edl.py`, then check the
  final render with `scripts/analyze_pacing.py`.

---

You are helping me turn a long video into YouTube Shorts.

**Source:** `{{SOURCE}}`

## 1. Establish a timestamped transcript first

Check for an existing transcript next to the source or under `workspace/srt/`:

- `.srt` or `.vtt` with cue timestamps — usable;
- Whisper `.json` with word timestamps — usable;
- plain `.txt` or a transcript without timestamps — **not** enough for cut
  timing.

If the source came from YouTube (or is a local download whose video ID is
known), pull the published/auto captions as a wording reference:

```bash
yt-dlp --skip-download \
  --write-subs --write-auto-subs \
  --sub-langs "<lang>,<lang>-orig" \
  --sub-format "srt/vtt/best" \
  --convert-subs srt \
  -o "%(id)s.%(ext)s" \
  "<YOUTUBE_URL>"
```

Use the two-letter language code for the source, for example
`<lang>,<lang>-orig`.

Auto captions are rolling and duplicated; dedupe them into a readable file
before reading. Use them for wording and rough anchors, **not** as the
word-level timing source. Still run the Whisper command below before caption
generation.

If I provided a timestamped transcript, use it for analysis and moment
selection. If it is missing, incomplete, or has no timestamps, transcribe the
source now:

```bash
./transcribe.sh "{{SOURCE}}" -m 1
```

If the existing transcript is sentence-level only, still run the same command
before caption generation so the pipeline has word-level cues. Add `-l <code>`
only if the language is known (for example `-l <lang>`). Keep the generated
word-level `.srt` as the timing source. If the content has no speech (music,
ambient, silence), stop and tell me there is nothing to transcribe instead of
inventing moments.

## 2. Deep analysis of the whole source

Do this before choosing moments. Read the **entire** transcript, not only
keyword hits. The goal is to understand the source's message, structure and
emotional arc so the shorts are rooted in what it is actually teaching.

Write `analysis.md` beside the source or in the episode project folder. Use
[`templates/analysis.md`](analysis.md) as the scaffold. It must cover:

- **One-sentence thesis:** the central claim or message in one sentence.
- **The argument or teaching in movements:** 4-9 movements with approximate
  timestamps, what each one says, and how it advances the whole.
- **What the source is trying to teach:** 3-6 core claims, convictions, or
  lessons, and the application or takeaway it asks of the viewer/listener.
- **Emotional and rhetorical arc:** curiosity, discomfort, surprise,
  recognition, conviction, hope, challenge, decision, or whatever the actual
  arc is.
- **Audience or interlocutor role:** questions, objections, reactions, or
  commentary that shape the message.
- **Key illustrations and stories:** what each one does and whether it is
  message-central or supporting.
- **Misreadings and sensitive lines:** what not to clip, what context a short
  must keep, and where a quote could be misunderstood.
- **Implications for shorts:** the strongest message arc, the supporting
  candidates, and the likely top set.

A keyword search is not an analysis. If the source is a different format
(interview, panel, narrative, tutorial), adapt the labels (argument, narrative
arc, lesson) but keep the same depth.

## 3. Find every potential candidate

Now extract moments from the whole source for YouTube Shorts. Look for
interesting, intriguing, or provocative moments that will increase engagement.
They do not have to be in one continuous sequence; they can be different
segments that sound good when assembled together.

Keep the full candidate list. Include:

- message-central moments;
- tension, disagreement, surprise, or a strong opinion;
- concrete stories, numbers, and emotional beats;
- supporting explanations and context that make a central moment land;
- curiosity facts and "wow" illustrations;
- evergreen or application moments;
- experimental assemblies.

Do not filter the list down to only the message-core moments. The runner-ups
are useful for later batches, alternate angles, and platform tests.

For every candidate, note its **message role**: thesis, tension, mirror,
application, closing, curiosity, supporting, evergreen, or experimental.

Select for:

- a very strong hook in the first 1-2 seconds; start on the strongest word or
  idea, not on setup;
- no added silence at the start, end, or joins;
- one idea per short, 30-90 seconds assembled (45-65 is the sweet spot);
- tension, surprise, disagreement, a strong opinion, a concrete story, a
  number, or an emotional beat;
- a clean start on a sentence or thought and a clean end on a sentence,
  punchline, or question;
- lines that still make sense without the rest of the episode;
- cuts on pauses or sentence boundaries so assembled parts sound continuous;
- when the times are fixed, run `scripts/pad_cut_bounds.py` with tight pads:
  `--max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02`. Start tight on
  the first word, end tight on the last word, and do not leave a pause at a
  join.

Avoid:

- intros, housekeeping, sponsor reads, and repeated points;
- slow starts and long pauses, even small pauses at cuts;
- fragments that need missing context;
- moments that only work visually but have no spoken hook;
- more than one idea in the same short.

The Avoid list is a selection filter, not a delete list. If a candidate is
weak for one of these reasons, keep it in `moments.md` as `hold` or `rejected`
with the reason.

Put **all** candidates in `moments.md`, beside the source or in the episode
project folder, including the ones you do not expect to select. Do not delete
a candidate because it is a runner-up.

## 4. Select the top-impact set

Using the whole-source analysis, choose the strongest 3 shorts (or the number I
ask for) from the full candidate list.

Prefer a set that forms an arc, not a pile of unrelated facts. Examples:

- **mind → mirror → will**: a thesis that opens the mind, a confrontation that
  mirrors the viewer, an application that calls for a decision;
- **thesis → tension → application**: what is true, why it is hard, what to do;
- **problem → turn → call**: the question, the reversal, the response.

Rules:

- Each selected short must stand alone, 30-90 seconds, with a clear hook and a
  clean landing.
- Non-contiguous assembly is allowed and encouraged when it makes the short
  stronger.
- Explain why each selected short is in the set and why the main runner-ups
  are not.
- Keep the runner-ups in `moments.md` and mark them `hold` or `selected`.
- If the source has no clear central message, say so and select the best
  standalone candidates instead of forcing an arc.
- Do not choose a curiosity fact over a message-central short just because it
  is more shareable, unless I ask for a broad batch.

## 5. Decide what to do with the content

After the analysis and the full candidate list, choose the next action and
explain why:

- **Strong self-contained moment(s):** return the full ranked list, the
  top-impact set, and recommend the one to build first.
- **Strong moment but too long:** propose the exact lines to keep and cut,
  including non-contiguous segments.
- **Strong moment but needs setup:** pull in the minimum adjacent context and
  show the proposed assembly.
- **Several weak moments:** say so; suggest a different angle, a different set,
  or a different source instead of forcing a short.
- **No usable speech or timestamps:** stop and report what is missing.

Do not start generating until I approve the set and any content refinements are
done.

## 6. Output format

First, a short analysis summary:

- **Thesis:** one sentence.
- **Arc:** 4-6 movements with approximate timestamps.
- **Core teaching:** 3-5 bullets.
- **Sensitive/context notes:** what a short must not clip or misread.
- **Analysis file:** path to `analysis.md`.

Then the **full candidate table**, including runner-ups:

| # | Working title / hook | Source in-out(s) | Assembled length | Message role | Why it works | Risk / context needed | Status |
|---|---|---|---|---|---|---|---|

Status values: `selected`, `hold`, `rejected`, `promoted`.

Then the **top-impact selection**:

- The selected shorts in order, with why each is in the set and how they form
  an arc.
- **Assembly note** for each: continuous interval or multiple source ranges,
  and where the cuts fall.
- **Recommendation:** which one to build first and why.
- **Runner-up note:** the strongest candidates left out, and when to use them.

Then add:

- **Next step:** what you need from me — approval, a content decision, a better
  transcript, or permission to build the EDLs.

## 7. Proceed after approval

Stop after the analysis, full candidate list, and top-impact selection. Wait
until I agree on the set and confirm that content refinements are done — which
segments to use, their order, the hook, title, and target length. If I ask for
changes, revise the analysis, the candidate list, or the assembly and wait
again.

Once I explicitly approve the final content, proceed through the full shorts
generation pipeline without asking again unless you hit a blocker:

1. Promote the selected shorts to `index.md`. Keep the full candidate list in
   `moments.md`.
2. Write the EDL with exact source in/out points.
3. Protect internal joins and set the edges with `scripts/pad_cut_bounds.py`
   using tight pads (`--max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02`):
   start tight on the first word, end tight on the last word, and leave no
   audible pause at a join.
4. Verify cut boundaries with `scripts/verify_cuts.py`.
5. Build the vertical master with `scripts/build_vertical_master.py`.
6. Build captions: `build_caption_srt.py` → `make_2word_srt.py` →
   `clean_caption_srt.py` → `make_shorts_ass.py`.
7. Burn the captions with ffmpeg.
8. Run `scripts/qa_short.py` and inspect the output.
9. Package the final MP4, master, ASS, SRTs, README, and contact sheet.

If I approved multiple moments, repeat the pipeline for each short. If a
selected short is cut or rejected later, move its folder to `archive/`; do not
delete the candidate from `moments.md`.
