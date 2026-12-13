#!/usr/bin/env python3
"""Move an EDL's first cut later to start on a stronger hook.

This trims the beginning of the first audio chunk and matching first video
part. If the video part uses moving-crop keyframes, the keyframes are rebased
and the new t=0 position is interpolated, so the framing stays on the same
source frames.

Example:
    python3 scripts/trim_edl_start.py \
        --edl renders/my-short/my-short.tracked.edl.json \
        --new-start 00:29:38.430 \
        --write

Use the default (no ``--write``) for a dry run.
"""

from __future__ import annotations

import argparse
import json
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


def crop_x_at(keyframes: list[dict[str, Any]], t: float) -> float:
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


def trim_items(
    items: list[dict[str, Any]], new_start: float, kind: str, report: list[str]
) -> None:
    """Drop leading items and trim the item that contains ``new_start``."""
    if not items:
        raise SystemExit(f"EDL must contain at least one {kind} entry")
    keep_index = next(
        (
            index
            for index, item in enumerate(items)
            if parse_time(item.get("out"), f"{kind}.out") > new_start + EPS
        ),
        None,
    )
    if keep_index is None:
        raise SystemExit(
            f"New start {fmt_time(new_start)} is past the last {kind} out"
        )

    dropped = items[:keep_index]
    first = items[keep_index]
    old_start = parse_time(first.get("in"), f"{kind}.in")
    end = parse_time(first.get("out"), f"{kind}.out")

    if new_start < old_start - EPS:
        # The requested point sits in a gap before this item. Snap to its
        # existing in-point; the gap is removed with the dropped items.
        new_start = old_start
    delta = max(0.0, new_start - old_start)

    if kind == "video" and delta > EPS:
        crop = first.get("crop") or {}
        keyframes = crop.get("keyframes") or []
        if keyframes:
            if crop.get("x_expr"):
                report.append(
                    "  WARNING: crop uses clip-relative x_expr; "
                    "adjust the path manually"
                )
            points: list[tuple[float, float]] = []
            for keyframe in keyframes:
                key_t = parse_time(keyframe["t"], "crop.keyframes.t") - delta
                if key_t >= -EPS:
                    points.append((max(0.0, key_t), float(keyframe["x"])))
            points.append((0.0, crop_x_at(keyframes, delta)))
            points.sort(key=lambda point: point[0])
            merged: list[tuple[float, float]] = []
            for point_t, point_x in points:
                if merged and abs(point_t - merged[-1][0]) < 0.001:
                    merged[-1] = (point_t, point_x)
                else:
                    merged.append((point_t, point_x))
            if len(merged) < 2:
                merged = [(0.0, merged[0][1]), (end - new_start, merged[0][1])]
            first["crop"]["keyframes"] = [
                {"t": round(point_t, 3), "x": round(point_x, 3)}
                for point_t, point_x in merged
            ]
            report.append(
                f"  video crop: dropped {delta:.3f}s, "
                f"{len(merged)} keyframes remain"
            )
        elif crop.get("x_expr"):
            report.append(
                "  WARNING: crop uses clip-relative x_expr; "
                "adjust the path manually"
            )

    if delta > EPS:
        first["in"] = fmt_time(new_start)
        report.append(
            f"  {kind} {first.get('label', '?')}: "
            f"{fmt_time(old_start)} -> {fmt_time(new_start)} "
            f"(-{delta:.3f}s)"
        )
    if dropped:
        report.append(
            f"  {kind}: dropped {len(dropped)} leading piece(s) before "
            f"{first.get('label', '?')}"
        )
    first["join"] = {"type": "cut"}
    items[:] = items[keep_index:]


def trim_start(edl: dict[str, Any], new_start: float, report: list[str]) -> bool:
    chunks = edl.get("audio_chunks") or []
    parts = edl.get("video_parts") or []
    trim_items(chunks, new_start, "audio", report)
    trim_items(parts, new_start, "video", report)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Trim the first cut to start on a later, stronger hook."
    )
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument(
        "--new-start",
        required=True,
        help="New source in-point (HH:MM:SS.mmm or seconds).",
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    edl_path = args.edl.resolve()
    if not edl_path.exists():
        raise SystemExit(f"EDL not found: {edl_path}")
    try:
        edl = json.loads(edl_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {edl_path}: {exc}") from exc

    new_start = parse_time(args.new_start, "--new-start")
    old_total = sum(
        parse_time(chunk["out"]) - parse_time(chunk["in"])
        for chunk in edl.get("audio_chunks") or []
    )

    report: list[str] = []
    trim_start(edl, new_start, report)
    new_total = sum(
        parse_time(chunk["out"]) - parse_time(chunk["in"])
        for chunk in edl.get("audio_chunks") or []
    )

    print(f"EDL: {edl_path}")
    print(f"New start: {fmt_time(new_start)}")
    print("\n".join(report))
    print(
        f"Duration: {old_total:.3f}s -> {new_total:.3f}s "
        f"(removed {old_total - new_total:.3f}s)"
    )

    destination = args.output
    if destination is None and args.write:
        destination = edl_path
    if destination is not None:
        destination = destination.resolve()
        destination.write_text(
            json.dumps(edl, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {destination}")
    else:
        print("Dry run: EDL unchanged. Use --write to apply.")


if __name__ == "__main__":
    main()
