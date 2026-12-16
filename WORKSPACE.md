# Local Exercise Workspace

The **tracked core** is the pipeline: docs, scripts, examples, templates,
fonts, `requirements.txt` and `transcribe.sh`.

The **workspace** is local-only and ignored by git. Put source media, SRTs,
EDLs, renders, QA frames and scratch files there. Nothing under `workspace/`
is committed.

---

## Create the workspace

```bash
mkdir -p workspace/{source,srt,renders,tmp}
```

Simple one-off layout:

```text
workspace/
├── source/          # source videos, symlinked or copied (ignored)
├── srt/             # source/translated SRTs (ignored)
├── renders/         # one folder per short (ignored)
│   └── <slug>/
│       ├── <slug>.edl.json
│       ├── <slug>.master_nosubs.mp4
│       ├── <slug>_vertical.mp4
│       ├── captions...
│       └── README.md
└── tmp/             # scratch wavs, frames, test crops (ignored)
```

For a series of shorts from one video, use the episode-grouped structure
below instead. The simple layout is fine for a one-off exercise.

To avoid copying large media, symlink it:

```bash
ln -s "/path/to/source.mp4" workspace/source/source.mp4
ln -s "/path/to/episode.srt" workspace/srt/episode.srt
```

---

## First exercise

If you are starting from a raw MP4 without a timestamped transcript, use
[`templates/initial_prompt.md`](templates/initial_prompt.md) first. It
transcribes when needed and returns ranked moments. Scaffold a short only
after you approve the content and refinements are done; then continue with the
generation steps below.

From the pipeline root:

```bash
python3 scripts/new_short.py \
  --slug demo \
  --title "Demo short" \
  --source workspace/source/source.mp4 \
  --srt workspace/srt/episode.srt \
  --out-root workspace/renders
```

Then:

1. Edit `workspace/renders/demo/demo.edl.json`.
2. Protect joins, cap long internal pauses, rebuild the word SRT, then verify:
   ```bash
   python3 scripts/trim_internal_pauses.py \
     --edl workspace/renders/demo/demo.edl.json \
     --srt workspace/srt/episode.srt \
     --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write
   python3 scripts/pad_cut_bounds.py \
     --edl workspace/renders/demo/demo.edl.json \
     --srt workspace/srt/episode.srt \
     --max-pad 0.05 --start-pad 0 --end-pad 0.05 --guard 0.02 --write
   python3 scripts/build_words_from_edl.py \
     --edl workspace/renders/demo/demo.edl.json \
     --srt workspace/srt/episode.srt \
     --out workspace/renders/demo/demo.words.srt
   python3 scripts/verify_cuts.py \
     --video workspace/source/source.mp4 \
     --times start,15.0,end
   ```
3. Build the master:
   ```bash
   python3 scripts/build_vertical_master.py \
     --edl workspace/renders/demo/demo.edl.json
   ```
4. Build captions:
   ```bash
   python3 scripts/build_caption_srt.py \
     --srt workspace/srt/episode.srt \
     --edl workspace/renders/demo/demo.edl.json \
     --out-prefix workspace/renders/demo/demo
   ```
   Then `make_2word_srt.py` and `make_shorts_ass.py`.
5. Burn and QA:
   ```bash
   ffmpeg -y -i workspace/renders/demo/demo.master_nosubs.mp4 \
     -vf "ass=workspace/renders/demo/demo.highlight.ass:fontsdir=fonts" \
     -c:v libx264 -crf 18 -preset medium -pix_fmt yuv420p \
     -c:a copy -shortest -movflags +faststart \
     workspace/renders/demo/demo_vertical.mp4

   python3 scripts/qa_short.py \
     --video workspace/renders/demo/demo_vertical.mp4 \
     --master workspace/renders/demo/demo.master_nosubs.mp4
   python3 scripts/analyze_pacing.py \
     --video workspace/renders/demo/demo_vertical.mp4 \
     --words workspace/renders/demo/demo.words.srt
   ```

---

## Many shorts from one video — recommended structure

When one long video produces several shorts (5, 10, 20+), group everything by
**episode**, not by file type. This keeps the workspace readable and makes it
obvious which short is ready, which is still being edited, and which was
rejected.

### Tree

```text
workspace/
├── README.md
├── sources/
│   └── <episode-slug>/
│       ├── video.mkv              # symlink or copy (ignored)
│       ├── subtitles.srt          # source/translated SRT (ignored)
│       ├── english.srt            # optional original-language SRT
│       ├── youtube.<lang>.srt     # YouTube captions, wording reference (ignored)
│       ├── youtube.<lang>.md      # deduped readable copy (ignored)
│       └── source.md              # source notes: duration, fps, audio track
├── projects/
│   └── <episode-slug>/
│       ├── analysis.md            # whole-source thesis, argument map, teaching, arc
│       ├── episode.md             # speakers, camera map, recurring crop notes
│       ├── moments.md             # every candidate, including runner-ups
│       ├── index.md               # selected set + dashboard + status + final links
│       ├── shorts/
│       │   ├── 01_<short-slug>/
│       │   │   ├── 01_<short-slug>.edl.json
│       │   │   ├── 01_<short-slug>.master_nosubs.mp4
│       │   │   ├── 01_<short-slug>.words.srt
│       │   │   ├── 01_<short-slug>.2line.srt
│       │   │   ├── 01_<short-slug>.2line.optimized.srt
│       │   │   ├── 01_<short-slug>.highlight.ass
│       │   │   ├── 01_<short-slug>_vertical.mp4
│       │   │   ├── contact.jpg
│       │   │   ├── contact_master.jpg
│       │   │   └── README.md
│       │   └── 02_<short-slug>/
│       ├── review/                # cross-short contact sheets, review notes
│       └── archive/               # rejected or superseded versions
├── tmp/
│   └── <episode-slug>/
│       ├── wav/                   # cut-check and transcription windows
│       ├── frames/                # crop tests, QA stills
│       └── tests/                 # test renders
└── published/
    └── <episode-slug>/
        └── 01_<short-slug>.mp4 -> ../../projects/.../01_<short-slug>_vertical.mp4
```

`youtube.<lang>.srt` is the raw caption track; `youtube.<lang>.md` is a deduped
reading copy. Both are wording references only; Whisper `video.srt` remains the
timing source. See README §4.1.1 for the `yt-dlp` command.

### Naming

- **Episode slug:** lowercase, hyphens, no spaces:
  `my-episode`.
- **Short folder:** two-digit order + short slug:
  `01_my-short`, `02_another-short`.
- **Files inside the short folder:** same prefix as the folder:
  `01_my-short.edl.json`, `01_my-short_vertical.mp4`.
- **Archive:** date + short slug + version:
  `archive/2026-01-01_01_my-short_v1/`.
- Do not rename a short after editing starts. If you must, update `index.md`
  and keep the old folder in `archive/`.

### Dashboard files

| File | Purpose |
|---|---|
| `analysis.md` | Whole-source thesis, argument map, core teaching, emotional arc, audience role, key illustrations, sensitive lines, implications for shorts. |
| `episode.md` | Source path, duration, fps, audio track, language, speakers, camera map, recurring crop notes. |
| `moments.md` | **Every** candidate with in/out, duration, hook, message role and status. Runner-ups stay here; the selected set is promoted to `index.md`. |
| `index.md` | The selected top-impact set: every short, source in/out, duration, status, final file, notes. |
| `shorts/<NN_slug>/README.md` | EDL, crop choices, caption commands, QA, known issues for that short. |

### Status flow

```text
idea → timed → cut → captioned → QA → ready → published
                                      ↘ rejected → archive/
```

- **idea** — a moment worth trying.
- **timed** — source in/out and duration are fixed, padded into the
  neighbouring pause without crossing into the adjacent subtitle line.
- **cut** — vertical master exists and passes boundary checks.
- **captioned** — ASS exists and is burned.
- **QA** — visual, audio and cut-boundary checks pass.
- **ready** — approved for publishing.
- **published** — live; final link recorded.
- **rejected** — moved to `archive/` with a reason.

Update `index.md` after every stage. Do not rely on filenames alone.

### Rules

1. One source video = one `sources/<episode>/` folder and one
   `projects/<episode>/` folder.
2. Never mix shorts from different episodes in the same folder.
3. One short = one folder. Keep the final, master, ASS, SRTs, contact sheet and
   README together.
4. Never put media in the tracked pipeline root. Media belongs in `sources/`,
   `shorts/`, `tmp/` or `published/`.
5. Use numeric prefixes for order, but let `index.md` be the source of truth.
6. Keep `tmp/<episode>/` disposable. Delete it when the episode is done.
7. `published/` is a view, not a second copy: symlink the approved final where
   possible.
8. Rejected or superseded versions go to `archive/`; do not silently overwrite
   a final.
9. Keep `review/` for cross-short checks (contact sheet of all finals, final
   review notes).
10. Run `git status` only to check the tracked core; the workspace is ignored
    and should never appear.
11. Keep every candidate in `moments.md`. The selected top-impact set goes in
    `index.md`; runner-ups stay in `moments.md` with `hold` status.

### Scaffold the episode structure

```bash
EP=my-episode
mkdir -p \
  "workspace/sources/$EP" \
  "workspace/projects/$EP"/{shorts,review,archive} \
  "workspace/tmp/$EP"/{wav,frames,tests} \
  "workspace/published/$EP"

cp templates/analysis.md       "workspace/projects/$EP/analysis.md"
cp templates/episode_notes.md  "workspace/projects/$EP/episode.md"
cp templates/moments.md        "workspace/projects/$EP/moments.md"
cp templates/episode_index.md  "workspace/projects/$EP/index.md"
```

Then create a short inside the episode:

```bash
python3 scripts/new_short.py \
  --slug 01_my-short \
  --title "Short title" \
  --source "workspace/sources/$EP/video.mkv" \
  --srt "workspace/sources/$EP/subtitles.srt" \
  --out-root "workspace/projects/$EP/shorts"
```

The short lands at:

```text
workspace/projects/$EP/shorts/01_my-short/
```

Update `index.md` with its source in/out, duration, status and final file.

### Templates

- `templates/episode_notes.md` — source/speaker/camera notes.
- `templates/moments.md` — candidate moments table.
- `templates/episode_index.md` — short dashboard.
- `templates/short_README.md` — per-short EDL and QA notes.
- `templates/reference_analysis.md` — reference Shorts pacing and breath study.

---

## What is tracked

- `README.md`, `MEMORY.md`, `CAPTION_STYLE.md`, `TRANSITIONS.md`, `FRAMING.md`
- `scripts/`, `examples/`, `languages/`, `templates/`
- `fonts/` (Roboto + Noto Arabic/Devanagari/Thai + licences)
- `requirements.txt`, `transcribe.sh`
- `.gitignore`, `.gitattributes`, `WORKSPACE.md`

## What is ignored

- `workspace/`, `renders/`, `dist/`, `tmp/`
- media extensions (`.mp4`, `.mkv`, `.wav`, …)
- generated captions/transcripts (`.ass`, `.srt`, `.vtt`, `.tsv`)
- Python caches and virtual environments, including a `venv` symlink
- editor/OS files, logs, archives, local secrets

Check before committing:

```bash
git status --short
git check-ignore -v workspace/source/source.mp4
```

If `git status` shows a media file, stop and add an ignore rule instead of
committing it.
