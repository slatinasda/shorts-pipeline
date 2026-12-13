#!/usr/bin/env python3
"""Cap long internal pauses in an EDL to the reference Shorts profile.

Reference Shorts keep natural breaths of roughly 0.2-0.3 s between words. They
do not leave 0.5-2.0 s of dead air. This script reads consecutive word cues
inside each video/audio interval. When the gap between two words is at least
``--min-pause`` seconds, it cuts the middle of the gap and leaves ``--keep``
seconds of room tone on each side (default 0.10 s, about 0.20 s total).

The result matches the measured reference profile: a natural micro-pause after
a cut, never a long silence. Words are not cut, and matching video parts are
split too. Crop keyframes are rebased to each new piece so the framing stays on
the same source frames.

This is for pauses *inside* a selected piece. Gaps between separately assembled
source ranges are handled by the EDL join itself, not by this script.

Example:
    python3 scripts/trim_internal_pauses.py \
        --edl renders/my-short/my-short.tracked.edl.json \
        --srt episode.srt \
        --min-pause 0.40 --keep 0.10 --min-cut 0.02 --write

Use the default (no ``--write``) for a dry run.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
from pathlib import Path
from typing import Any

EPS = 1e-6


def parse_time(value: Any, field: str = "time") -> float:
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
    if not path.exists():
        raise SystemExit(f"SRT not found: {path}")
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = [line for line in block.split("\n") if line.strip()]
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
        if text:
            cues.append({"start": start, "end": end, "text": text})
    if not cues:
        raise SystemExit(f"No cues found in {path}")
    return cues


def load_edl(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"EDL not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit("EDL root must be a JSON object")
    return data


def crop_x_at(keyframes: list[dict[str, Any]], t: float) -> float:
    """Interpolate the crop x position at part-relative time ``t``."""
    if not keyframes:
        return 0.0
    first_t = parse_time(keyframes[0].get("t"), "crop.keyframes.t")
    if t <= first_t:
        return float(keyframes[0].get("x", 0.0))
    for previous, following in zip(keyframes, keyframes[1:]):
        t0 = parse_time(previous.get("t"), "crop.keyframes.t")
        t1 = parse_time(following.get("t"), "crop.keyframes.t")
        if t <= t1:
            x0 = float(previous.get("x", 0.0))
            x1 = float(following.get("x", 0.0))
            span = t1 - t0
            return x1 if span <= EPS else x0 + (x1 - x0) * (t - t0) / span
    return float(keyframes[-1].get("x", 0.0))


def rebase_crop(
    item: dict[str, Any],
    old_start: float,
    new_start: float,
    new_end: float,
    report: list[str],
) -> None:
    """Slice a moving crop for one new sub-interval.

    Crop keyframe ``t`` is relative to the old part start. After a split, the
    new part starts at ``new_start``, so every retained keyframe moves earlier
    by that offset and the two new edges get interpolated values.
    """
    crop = item.get("crop")
    if not isinstance(crop, dict):
        return
    keyframes = crop.get("keyframes")
    if not keyframes:
        return
    if crop.get("x_expr"):
        report.append(
            f"    WARNING {item.get('label', '?')}: crop uses clip-relative "
            "x_expr; split the path manually"
        )
        return

    offset = new_start - old_start
    duration = new_end - new_start
    relative_end = new_end - old_start
    points: list[tuple[float, float]] = []
    for keyframe in keyframes:
        if not isinstance(keyframe, dict) or "t" not in keyframe:
            continue
        key_t = parse_time(keyframe["t"], "crop.keyframes.t") - offset
        if -EPS <= key_t <= duration + EPS:
            points.append(
                (
                    min(max(key_t, 0.0), duration),
                    float(keyframe.get("x", 0.0)),
                )
            )
    points.append((0.0, crop_x_at(keyframes, offset)))
    points.append((duration, crop_x_at(keyframes, relative_end)))
    points.sort(key=lambda point: point[0])

    merged: list[tuple[float, float]] = []
    for point_t, point_x in points:
        if merged and abs(point_t - merged[-1][0]) < 0.001:
            merged[-1] = (point_t, point_x)
        else:
            merged.append((point_t, point_x))
    if len(merged) < 2:
        merged = [(0.0, merged[0][1]), (duration, merged[0][1])]

    item["crop"] = copy.deepcopy(crop)
    item["crop"]["keyframes"] = [
        {"t": round(point_t, 3), "x": round(point_x, 3)}
        for point_t, point_x in merged
    ]


def split_interval(
    start: float,
    end: float,
    cues: list[dict[str, Any]],
    min_pause: float,
    keep: float,
    min_cut: float,
) -> list[tuple[float, float]]:
    """Return new sub-intervals after removing long internal gaps."""
    inside = [cue for cue in cues if cue["end"] > start + EPS and cue["start"] < end - EPS]
    if len(inside) < 2:
        return [(start, end)]

    cuts: list[tuple[float, float]] = []
    for previous, following in zip(inside, inside[1:]):
        gap = following["start"] - previous["end"]
        if gap < min_pause:
            continue
        cut_start = previous["end"] + keep
        cut_end = following["start"] - keep
        if cut_start <= start + 0.01 or cut_end >= end - 0.01:
            continue
        if cut_end - cut_start < min_cut:
            continue
        cuts.append((cut_start, cut_end))

    if not cuts:
        return [(start, end)]

    cuts.sort()
    # Drop nested/overlapping proposals, keeping the first.
    merged: list[tuple[float, float]] = []
    for cut_start, cut_end in cuts:
        if merged and cut_start < merged[-1][1]:
            continue
        merged.append((cut_start, cut_end))

    intervals = []
    cursor = start
    for cut_start, cut_end in merged:
        if cut_start > cursor + 0.01:
            intervals.append((cursor, cut_start))
        cursor = cut_end
    if cursor < end - 0.01:
        intervals.append((cursor, end))
    return intervals


def trim_items(
    items: list[dict[str, Any]],
    cues: list[dict[str, Any]],
    kind: str,
    min_pause: float,
    keep: float,
    min_cut: float,
    report: list[str],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in items:
        start = parse_time(item.get("in"), f"{kind}.in")
        end = parse_time(item.get("out"), f"{kind}.out")
        join = item.get("join") or {"type": "cut"}
        join_type = str(join.get("type", "cut")).lower()
        pieces = split_interval(start, end, cues, min_pause, keep, min_cut)
        if len(pieces) == 1:
            result.append(item)
            continue

        if join_type != "cut":
            report.append(
                f"  SKIP {kind} {item.get('label', '?')}: non-cut join "
                f"{join_type!r}; split it manually"
            )
            result.append(item)
            continue

        total_cut = (end - start) - sum(piece_end - piece_start for piece_start, piece_end in pieces)
        report.append(
            f"  {kind} {item.get('label', '?')}: {fmt_time(start)}–{fmt_time(end)} -> "
            f"{len(pieces)} pieces, removed {total_cut:.3f}s"
        )
        for index, (piece_start, piece_end) in enumerate(pieces):
            piece = copy.deepcopy(item)
            piece["in"] = fmt_time(piece_start)
            piece["out"] = fmt_time(piece_end)
            piece["join"] = join if index == 0 else {"type": "cut"}
            if kind == "video":
                rebase_crop(piece, start, piece_start, piece_end, report)
            result.append(piece)
            report.append(
                f"    {fmt_time(piece_start)}–{fmt_time(piece_end)} "
                f"({piece_end - piece_start:.3f}s)"
            )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cut long internal silence pauses out of an EDL."
    )
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument("--srt", type=Path, required=True)
    parser.add_argument(
        "--min-pause",
        type=float,
        default=0.40,
        help="Only cut gaps at least this long (default: 0.40s).",
    )
    parser.add_argument(
        "--keep",
        type=float,
        default=0.10,
        help="Room tone left on each side of the cut (default: 0.10s, "
        "so the resulting pause is about 0.20s).",
    )
    parser.add_argument(
        "--min-cut",
        type=float,
        default=0.02,
        help="Do not make a cut shorter than this (default: 0.02s).",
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
    args = parser.parse_args()

    if args.min_pause < 0 or args.keep < 0 or args.min_cut < 0:
        raise SystemExit("Pause, keep, and min-cut values must be >= 0")

    edl_path = args.edl.resolve()
    edl = load_edl(edl_path)
    cues = parse_srt(args.srt)

    audio_chunks = edl.get("audio_chunks") or []
    video_parts = edl.get("video_parts") or []
    if not audio_chunks:
        raise SystemExit("EDL must contain at least one audio_chunks entry")

    report: list[str] = []
    old_audio_duration = sum(
        parse_time(chunk.get("out")) - parse_time(chunk.get("in"))
        for chunk in audio_chunks
    )

    print(f"EDL: {edl_path}")
    print(f"SRT: {args.srt} ({len(cues)} cues)")
    print(
        f"Rule: cut gaps >= {args.min_pause:.3f}s, keep {args.keep:.3f}s "
        f"on each side (about {2 * args.keep:.2f}s total), "
        "matching the reference Shorts profile"
    )

    new_chunks = trim_items(
        audio_chunks, cues, "audio", args.min_pause, args.keep, args.min_cut, report
    )
    new_parts = trim_items(
        video_parts, cues, "video", args.min_pause, args.keep, args.min_cut, report
    )

    new_audio_duration = sum(
        parse_time(chunk.get("out")) - parse_time(chunk.get("in"))
        for chunk in new_chunks
    )
    print("\n".join(report) if report else "No internal pauses found.")
    print(
        f"\nAudio duration: {old_audio_duration:.3f}s -> "
        f"{new_audio_duration:.3f}s "
        f"(removed {old_audio_duration - new_audio_duration:.3f}s)"
    )

    if not report:
        print("Nothing to write.")
        return

    for index, chunk in enumerate(new_chunks, 1):
        chunk["label"] = f"A{index}"
    for index, part in enumerate(new_parts, 1):
        part["label"] = f"V{index}"
    edl["audio_chunks"] = new_chunks
    if video_parts:
        edl["video_parts"] = new_parts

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
        print("\nDry run: EDL unchanged. Use --write to apply the cuts.")


if __name__ == "__main__":
    main()
