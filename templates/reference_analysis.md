# Reference Shorts: pacing analysis

Reference files:

| File | Duration | Words | Lead | Tail | Median gap | p90 gap | Max gap | Pause time | Speech rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| | | | | | | | | | |

Method:

- `ffprobe` for duration, frame rate, and stream layout.
- Whisper word timestamps in the source language.
- Word gaps measured from the end of one word to the start of the next.
- Audio decoded to 16 kHz mono; per-gap RMS, FFT spectral centroid, spectral
  flatness, and low/mid/high band energy measured in the middle of each gap.
- `silencedetect` and spectrogram images used as a cross-check.

Findings:

- Leading silence:
- Typical internal gap:
- Longest normal gap:
- Pause share of runtime:
- Speech rate:
- Do the gaps contain breath, room tone, music, or near silence?

Target profile:

| Metric | Target | Hard limit |
|---|---:|---:|
| Leading silence | 0.00-0.10 s | 0.15 s |
| Trailing silence | 0.00-0.10 s | 0.20 s |
| Typical internal gap | 0.20-0.30 s | - |
| 90th-percentile gap | <= 0.45 s | 0.50 s |
| Longest internal gap | <= 0.40 s | 0.45 s |
| Pause share of runtime | <= 12% | 15% |
| Speech rate | >= 2.4 w/s | 2.0 w/s |

Pipeline enforcement:

1. `scripts/trim_internal_pauses.py --min-pause 0.40 --keep 0.10 --min-cut 0.02`
   caps long internal gaps at about 0.20 s.
2. `scripts/build_words_from_edl.py` rebuilds the word SRT, or
   `scripts/remap_words_srt.py` preserves manual wording fixes.
3. `scripts/analyze_pacing.py` gates the release on the targets above.
