# Initial Prompt — MP4 → YouTube Shorts

Use this as the first prompt for a new source video. Replace `{{SOURCE}}` with
the MP4 path, or point the agent at this file and the source.

---

You are helping me turn a long video into YouTube Shorts.

**Source:** `{{SOURCE}}`

## 1. Establish a timestamped transcript first

Check for an existing transcript next to the source or under `workspace/srt/`:

- `.srt` or `.vtt` with cue timestamps — usable;
- Whisper `.json` with word timestamps — usable;
- plain `.txt` or a transcript without timestamps — **not** enough for cut
  timing.

If I provided a timestamped transcript, use it for moment selection. If it is
missing, incomplete, or has no timestamps, transcribe the source now:

```bash
./transcribe.sh "{{SOURCE}}" -m 1
```

If the existing transcript is sentence-level only, still run the same command
before caption generation so the pipeline has word-level cues. Add `-l <code>`
only if the language is known (for example `-l bg`). Keep the generated
word-level `.srt` as the timing source. If the content has no speech (music,
ambient, silence), stop and tell me there is nothing to transcribe instead of
inventing moments.

## 2. Find the moments

Help me extract moments from this topic for YouTube Shorts. Look for
interesting, intriguing, or provocative moments that will increase engagement.
They do not have to be in one continuous sequence; they can be different
segments that sound good when assembled together.

Select for:

- a clear hook in the first 1–2 seconds;
- one idea per short, 30–90 seconds assembled (45–65 is the sweet spot);
- tension, surprise, disagreement, a strong opinion, a concrete story, a
  number, or an emotional beat;
- a clean start on a sentence or thought and a clean end on a sentence,
  punchline, or question;
- lines that still make sense without the rest of the episode;
- cuts on pauses or sentence boundaries so assembled parts sound continuous;
- when the times are fixed, run `scripts/pad_cut_bounds.py`: start tight on
  the first word, keep a small end tail, and protect internal joins without
  crossing into the previous/next subtitle line.

Avoid:

- intros, housekeeping, sponsor reads, and repeated points;
- fragments that need missing context;
- moments that only work visually but have no spoken hook;
- more than one idea in the same short.

## 3. Decide what to do with the content

After reading the transcript, choose the next action and explain why:

- **Strong self-contained moment(s):** return a ranked shortlist and recommend
  the best one to build first.
- **Strong moment but too long:** propose the exact lines to keep and cut,
  including non-contiguous segments.
- **Strong moment but needs setup:** pull in the minimum adjacent context and
  show the proposed assembly.
- **Several weak moments:** say so; suggest a different angle or a different
  source instead of forcing a short.
- **No usable speech or timestamps:** stop and report what is missing.

Do not start generating until I approve the moment(s) and any content
refinements are done.

## 4. Output format

Return a ranked table:

| # | Working title / hook | Source in–out(s) | Assembled length | Why it works | Risk / context needed |
|---|---|---|---|---|---|

Then add:

- **Recommendation:** the one moment to build first, and why.
- **Assembly note:** whether it is one continuous interval or multiple source
  ranges, and where the cuts fall.
- **Next step:** what you need from me — approval, a content decision, a better
  transcript, or permission to build the EDL.

## 5. Proceed after approval

Stop after the shortlist. Wait until I agree on the moment(s) and confirm that
content refinements are done — which segments to use, their order, the hook,
title, and target length. If I ask for changes, revise the shortlist or
assembly and wait again.

Once I explicitly approve the final content, proceed through the full shorts
generation pipeline without asking again unless you hit a blocker:

1. Write the EDL with exact source in/out points.
2. Protect internal joins and set the edges with `scripts/pad_cut_bounds.py`:
   start tight on the first word and keep a small end tail, never into the
   previous/next word.
3. Verify cut boundaries with `scripts/verify_cuts.py`.
4. Build the vertical master with `scripts/build_vertical_master.py`.
5. Build captions: `build_caption_srt.py` → `make_2word_srt.py` →
   `make_shorts_ass.py`.
6. Burn the captions with ffmpeg.
7. Run `scripts/qa_short.py` and inspect the output.
8. Package the final MP4, master, ASS, SRTs, README, and contact sheet.

If I approved multiple moments, repeat the pipeline for each short.
