#!/usr/bin/env python3
"""Pad EDL cut boundaries into the pauses around the selected subtitle lines.

Cue timings are approximate: a cue can start slightly after the first word or
end slightly before the last one. Cutting exactly on the cue edges therefore
risks clipping a word.

This script looks at the subtitle cue immediately *before* and *after* every
audio run and protects internal assembly joins by extending them up to
``--max-pad`` seconds into the pause. It stops ``--guard`` seconds before the
neighbouring cue so the previous/next word is never pulled into the clip.

The first boundary stays tight on the first word by default (``--start-pad 0``).
The final boundary keeps a small tail (``--end-pad 0.35`` by default), capped
before the next cue so the next word is never pulled in. Matching video part
boundaries are moved too, so the master keeps video and audio in sync.

Run it after writing the EDL and before ``verify_cuts.py`` / rendering:

    python3 scripts/pad_cut_bounds.py \
        --edl renders/my-short/my-short.edl.json \
        --srt episode.srt \
        --write

Use the default (no ``--write``) for a dry run that only prints the proposed
boundaries. ``--output`` writes the updated EDL somewhere else.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

EPS = 1e-6


# ---------------------------------------------------------------------------
# Time, SRT, and EDL helpers
# ---------------------------------------------------------------------------


def parse_time(value: Any, field: str = "time") -> float:
    """Parse seconds, MM:SS.mmm, or HH:MM:SS.mmm into seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", ".")
    parts = text.split(":")
    try:
        if len(parts) == 1:
            return float(parts[0])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError as exc:
        raise SystemExit(f"Invalid {field}: {value!r}") from exc
    raise SystemExit(f"Invalid {field}: {value!r}")


def fmt_time(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, rem = divmod(milliseconds, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def parse_srt(path: Path) -> list[dict[str, Any]]:
    """Read SRT cues as ``{number, start, end, text}`` sorted by start time."""
    if not path.exists():
        raise SystemExit(f"SRT not found: {path}")
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[dict[str, Any]] = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = [line for line in block.strip().split("\n") if line.strip()]
        if len(lines) < 2:
            continue
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue
        match = re.search(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*"
            r"(\d+):(\d+):(\d+)[,.](\d+)",
            lines[timing_index],
        )
        if not match:
            continue
        values = [int(value) for value in match.groups()]
        start = values[0] * 3600 + values[1] * 60 + values[2] + values[3] / 1000
        end = values[4] * 3600 + values[5] * 60 + values[6] + values[7] / 1000
        text = " ".join(lines[timing_index + 1 :]).strip()
        if not text:
            continue
        try:
            number = int(lines[0])
        except ValueError:
            number = len(cues) + 1
        cues.append({"number": number, "start": start, "end": end, "text": text})
    if not cues:
        raise SystemExit(f"No cues found in {path}")
    cues.sort(key=lambda cue: (cue["start"], cue["end"]))
    return cues


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"{path} must contain a JSON object")
    return data


def probe_duration(path: Path) -> float | None:
    if not path.exists():
        return None
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True)
    except FileNotFoundError:
        return None
    if result.returncode != 0:
        return None
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def resolve_source(edl: dict[str, Any], edl_path: Path) -> Path | None:
    value = edl.get("source")
    if not value:
        return None
    source = Path(value)
    if not source.is_absolute():
        source = (edl_path.parent / source).resolve()
    return source


# ---------------------------------------------------------------------------
# Audio runs and cut padding
# ---------------------------------------------------------------------------


def normalize_chunks(edl: dict[str, Any]) -> list[dict[str, Any]]:
    raw_chunks = edl.get("audio_chunks") or []
    if not raw_chunks:
        raise SystemExit("EDL must contain at least one audio_chunks entry")
    chunks = []
    for index, raw in enumerate(raw_chunks, 1):
        if not isinstance(raw, dict):
            raise SystemExit(f"audio_chunks[{index}] must be an object")
        start = parse_time(raw.get("in"), f"audio_chunks[{index}].in")
        end = parse_time(raw.get("out"), f"audio_chunks[{index}].out")
        if end <= start:
            raise SystemExit(f"audio_chunks[{index}]: out must be after in")
        chunks.append(
            {
                "index": index,
                "label": raw.get("label", f"A{index}"),
                "raw": raw,
                "in": start,
                "out": end,
                "join": raw.get("join") or {"type": "cut"},
            }
        )
    return chunks


def normalize_parts(edl: dict[str, Any]) -> list[dict[str, Any]]:
    parts = []
    for index, raw in enumerate(edl.get("video_parts") or [], 1):
        if not isinstance(raw, dict):
            raise SystemExit(f"video_parts[{index}] must be an object")
        start = parse_time(raw.get("in"), f"video_parts[{index}].in")
        end = parse_time(raw.get("out"), f"video_parts[{index}].out")
        if end <= start:
            raise SystemExit(f"video_parts[{index}]: out must be after in")
        parts.append(
            {
                "index": index,
                "label": raw.get("label", f"V{index}"),
                "raw": raw,
                "in": start,
                "out": end,
            }
        )
    return parts


def build_runs(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge touching audio chunks into continuous runs.

    A cut only exists at the edge of a run. Splitting a continuous audio piece
    into several chunks (for example at a visual cut) must not add padding in
    the middle, or the same audio would play twice.
    """
    runs: list[dict[str, Any]] = []
    for chunk in chunks:
        join_type = str((chunk.get("join") or {}).get("type", "cut")).lower()
        if (
            runs
            and join_type == "cut"
            and abs(chunk["in"] - runs[-1]["out"]) <= 0.01
        ):
            runs[-1]["chunks"].append(chunk)
            runs[-1]["out"] = chunk["out"]
        else:
            runs.append(
                {
                    "chunks": [chunk],
                    "label": chunk["label"],
                    "in": chunk["in"],
                    "out": chunk["out"],
                }
            )
    return runs


def overlapping_cues(
    cues: list[dict[str, Any]], start: float, end: float
) -> tuple[int, int] | None:
    """Return the first/last cue indexes that overlap ``[start, end]``."""
    selected = [
        index
        for index, cue in enumerate(cues)
        if cue["end"] > start + EPS and cue["start"] < end - EPS
    ]
    if not selected:
        return None
    return selected[0], selected[-1]


def compute_bounds(
    cues: list[dict[str, Any]],
    old_in: float,
    old_out: float,
    max_pad: float,
    start_pad: float,
    end_pad: float,
    tight_start: bool,
    tight_end: bool,
    guard: float,
    source_duration: float | None,
) -> dict[str, Any] | None:
    """Compute padded in/out plus a report for one continuous audio run."""
    window = overlapping_cues(cues, old_in, old_out)
    if window is None:
        return None
    first_index, last_index = window
    first = cues[first_index]
    last = cues[last_index]
    previous = cues[first_index - 1] if first_index > 0 else None
    following = cues[last_index + 1] if last_index + 1 < len(cues) else None

    # Start: tight edges snap directly onto the first word. Internal joins
    # extend into the pause up to ``start_pad`` and stop ``guard`` seconds
    # after the previous cue.
    warning_in = ""
    if tight_start:
        new_in = first["start"]
    else:
        desired_in = first["start"] - start_pad
        start_floor = previous["end"] + guard if previous is not None else 0.0
        target_in = max(desired_in, start_floor)
        if target_in > first["start"]:
            target_in = first["start"]
            warning_in = "previous cue is inside the guard band; no safe start padding"
        elif previous is not None and start_floor >= first["start"] - EPS:
            warning_in = "previous cue is inside the guard band; no safe start padding"
        elif previous is not None and old_in < start_floor - EPS:
            warning_in = (
                "existing in-point is inside the guard band; "
                "verify no previous-word audio"
            )
        new_in = max(0.0, min(old_in, target_in))

    # End: the final boundary keeps a small tail (default 0.35 s) but never
    # crosses the guard before the next cue. Internal joins extend only.
    warning_out = ""
    if tight_end:
        desired_out = last["end"] + end_pad
        ceiling = following["start"] - guard if following is not None else source_duration
        if ceiling is not None:
            desired_out = min(desired_out, ceiling)
        new_out = max(last["end"], desired_out)
        if following is not None and following["start"] - guard <= last["end"] + EPS:
            warning_out = "next cue is inside the guard band; no safe end tail"
    else:
        desired_out = last["end"] + end_pad
        if following is not None:
            safe_out = min(desired_out, following["start"] - guard)
            if following["start"] - guard <= last["end"] + EPS:
                warning_out = "next cue is inside the guard band; no safe end padding"
            elif old_out > following["start"] - guard + EPS:
                warning_out = (
                    "existing out-point is inside the guard band; "
                    "verify no next-word audio"
                )
        else:
            safe_out = desired_out
            if source_duration is not None:
                safe_out = min(safe_out, source_duration)
        new_out = max(old_out, safe_out, last["end"])
        if source_duration is not None and new_out > source_duration + EPS:
            warning_out = warning_out or "out-point is past the source duration"

    return {
        "first": first,
        "last": last,
        "previous": previous,
        "following": following,
        "selected_count": last_index - first_index + 1,
        "new_in": new_in,
        "new_out": new_out,
        "start_shift": old_in - new_in,
        "end_shift": new_out - old_out,
        "warning_in": warning_in,
        "warning_out": warning_out,
    }


# ---------------------------------------------------------------------------
# Apply changes
# ---------------------------------------------------------------------------


def shift_keyframes(raw: dict[str, Any], delta: float) -> bool:
    """Move crop keyframe times with an earlier part in-point.

    Keyframe ``t`` is part-relative. If the part starts earlier, every
    keyframe moves later by the same amount so it stays on the same source
    frame. Returns True when keyframes were changed.
    """
    crop = raw.get("crop") or {}
    keyframes = crop.get("keyframes")
    if not keyframes:
        return False
    changed = False
    for keyframe in keyframes:
        if not isinstance(keyframe, dict) or "t" not in keyframe:
            continue
        old_t = parse_time(keyframe["t"], "crop.keyframes.t")
        new_t = old_t + delta
        keyframe["t"] = (
            round(new_t, 3)
            if isinstance(keyframe["t"], (int, float))
            else fmt_time(new_t)
        )
        changed = True
    return changed


def apply_run(
    run: dict[str, Any],
    parts: list[dict[str, Any]],
    bounds: dict[str, Any],
    align_tolerance: float,
    adjust_video: bool,
    report: list[str],
) -> bool:
    """Write one run's padded bounds into its raw chunks and matching parts."""
    old_in = run["in"]
    old_out = run["out"]
    new_in = bounds["new_in"]
    new_out = bounds["new_out"]
    changed = False

    first_chunk = run["chunks"][0]
    last_chunk = run["chunks"][-1]
    if abs(new_in - first_chunk["in"]) > EPS:
        first_chunk["raw"]["in"] = fmt_time(new_in)
        first_chunk["in"] = new_in
        changed = True
    if abs(new_out - last_chunk["out"]) > EPS:
        last_chunk["raw"]["out"] = fmt_time(new_out)
        last_chunk["out"] = new_out
        changed = True

    if not adjust_video:
        return changed

    for part in parts:
        if abs(part["in"] - old_in) <= align_tolerance:
            if abs(new_in - part["in"]) > EPS:
                delta = part["in"] - new_in
                crop = part["raw"].get("crop") or {}
                if delta > EPS and crop.get("x_expr"):
                    report.append(
                        f"    WARNING {part['label']}: moving crop x_expr uses "
                        "clip-relative t; re-check the path after the earlier in-point"
                    )
                if delta > EPS:
                    shift_keyframes(part["raw"], delta)
                part["raw"]["in"] = fmt_time(new_in)
                report.append(
                    f"    video {part['label']} in  {fmt_time(part['in'])} -> "
                    f"{fmt_time(new_in)}"
                )
                part["in"] = new_in
                changed = True
        if abs(part["out"] - old_out) <= align_tolerance:
            if abs(new_out - part["out"]) > EPS:
                part["raw"]["out"] = fmt_time(new_out)
                report.append(
                    f"    video {part['label']} out {fmt_time(part['out'])} -> "
                    f"{fmt_time(new_out)}"
                )
                part["out"] = new_out
                changed = True
    return changed


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pad EDL cut boundaries into the pauses around subtitle cues."
    )
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument("--srt", type=Path, required=True)
    parser.add_argument(
        "--max-pad",
        type=float,
        default=1.0,
        help="Maximum extra time at internal assembly joins (default: 1.0s).",
    )
    parser.add_argument(
        "--start-pad",
        type=float,
        default=0.0,
        help="Extra time before the first word (default: 0.0, tight on the word).",
    )
    parser.add_argument(
        "--end-pad",
        type=float,
        default=0.35,
        help="Tail after the last word (default: 0.35s), capped before the next cue.",
    )
    parser.add_argument(
        "--guard",
        type=float,
        default=0.10,
        help="Safety gap kept from the previous/next cue (default: 0.10s).",
    )
    parser.add_argument(
        "--align-tolerance",
        type=float,
        default=0.10,
        help="Max difference when matching a video part to an audio boundary "
        "(default: 0.10s).",
    )
    parser.add_argument(
        "--no-video",
        action="store_true",
        help="Only change audio_chunks; leave video_parts alone.",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the updated EDL in place. Without this, only print the plan.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write the updated EDL to this path (implies --write).",
    )
    parser.add_argument(
        "--source-duration",
        type=float,
        help="Override the probed source duration used to cap the final out-point.",
    )
    args = parser.parse_args()

    if args.max_pad < 0:
        raise SystemExit("--max-pad must be >= 0")
    if args.start_pad < 0:
        raise SystemExit("--start-pad must be >= 0")
    if args.end_pad < 0:
        raise SystemExit("--end-pad must be >= 0")
    if args.guard < 0:
        raise SystemExit("--guard must be >= 0")
    if args.align_tolerance < 0:
        raise SystemExit("--align-tolerance must be >= 0")

    edl_path = args.edl.resolve()
    edl = load_json(edl_path)
    chunks = normalize_chunks(edl)
    parts = normalize_parts(edl)
    runs = build_runs(chunks)
    cues = parse_srt(args.srt)

    source = resolve_source(edl, edl_path)
    source_duration = args.source_duration
    if source_duration is None and source is not None:
        source_duration = probe_duration(source)

    print(f"EDL: {edl_path}")
    print(f"SRT: {args.srt} ({len(cues)} cues)")
    print(
        f"Pad: internal joins up to {args.max_pad:.3f}s, "
        f"start tight ({args.start_pad:.3f}s), "
        f"end tail {args.end_pad:.3f}s, "
        f"guard {args.guard:.3f}s from the neighbouring cue"
    )
    if source_duration is not None:
        print(f"Source duration: {source_duration:.3f}s")
    print(f"Audio runs: {len(runs)} across {len(chunks)} chunk(s)")

    report: list[str] = []
    changed_any = False
    for run_index, run in enumerate(runs):
        is_first = run_index == 0
        is_last = run_index == len(runs) - 1
        tight_start = is_first and args.start_pad <= EPS
        tight_end = is_last
        bounds = compute_bounds(
            cues,
            run["in"],
            run["out"],
            args.max_pad,
            args.start_pad if is_first else args.max_pad,
            args.end_pad if is_last else args.max_pad,
            tight_start,
            tight_end,
            args.guard,
            source_duration,
        )
        print(f"\nRun {run['label']} ({len(run['chunks'])} chunk(s))")
        if bounds is None:
            print("  no cues overlap this run; leaving it unchanged")
            continue

        first = bounds["first"]
        last = bounds["last"]
        previous = bounds["previous"]
        following = bounds["following"]
        print(
            f"  cues: {bounds['selected_count']} selected "
            f"(#{first['number']} {fmt_time(first['start'])} ... "
            f"#{last['number']} {fmt_time(last['end'])})"
        )
        print(f"  audio: {fmt_time(run['in'])}–{fmt_time(run['out'])}")
        if previous is not None:
            gap = first["start"] - previous["end"]
            print(
                f"  previous cue #{previous['number']} ends "
                f"{fmt_time(previous['end'])} (gap {gap:.3f}s)"
            )
        else:
            print("  previous cue: none (start of source)")
        if following is not None:
            gap = following["start"] - last["end"]
            print(
                f"  next cue #{following['number']} starts "
                f"{fmt_time(following['start'])} (gap {gap:.3f}s)"
            )
        else:
            print("  next cue: none (end of source)")

        print(
            f"  padded: {fmt_time(bounds['new_in'])}–{fmt_time(bounds['new_out'])} "
            f"(extended start {bounds['start_shift']:+.3f}s, "
            f"end {bounds['end_shift']:+.3f}s)"
        )
        if bounds["warning_in"]:
            print(f"  WARNING: {bounds['warning_in']}")
        if bounds["warning_out"]:
            print(f"  WARNING: {bounds['warning_out']}")

        run_report: list[str] = []
        if apply_run(
            run,
            parts,
            bounds,
            args.align_tolerance,
            not args.no_video,
            run_report,
        ):
            changed_any = True
        report.extend(run_report)
        for line in run_report:
            print(line)

        if not args.no_video:
            matched_start = any(
                abs(part["in"] - bounds["new_in"]) <= EPS for part in parts
            )
            matched_end = any(
                abs(part["out"] - bounds["new_out"]) <= EPS for part in parts
            )
            if not matched_start or not matched_end:
                print(
                    "  WARNING: no video part matched this run's boundary; "
                    "check video/audio durations before rendering"
                )

    if report:
        print("\nVideo changes:")
        for line in report:
            print(line)

    destination = args.output
    if destination is None and args.write:
        destination = edl_path
    if destination is not None:
        destination = destination.resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(edl, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"\nWrote {destination}")
    else:
        print(
            "\nDry run: EDL unchanged. Use --write to update it, "
            "or --output to write a copy."
        )
        if changed_any:
            print(
                "The printed values are the proposed boundaries; "
                "re-run with --write when they look right."
            )


if __name__ == "__main__":
    main()
