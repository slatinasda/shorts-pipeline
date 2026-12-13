#!/usr/bin/env python3
"""Assemble a new EDL from ordered source ranges.

This is for rearranging a Short: put a controversial cold open first, then jump
back to the main body. Each range is cut from the existing EDL, so audio gains,
fades, and moving-crop keyframes are preserved. Ranges must not overlap; every
source second should appear at most once.

Example:
    python3 scripts/assemble_edl_ranges.py \
        --edl renders/my-short/my-short.tracked.edl.json \
        --range 00:30:05.450-00:30:19.460 \
        --range 00:29:47.790-00:30:05.450 \
        --output renders/my-short/my-short.reordered.edl.json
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


def slice_crop(
    crop: dict[str, Any],
    part_start: float,
    sub_start: float,
    sub_end: float,
    report: list[str],
) -> dict[str, Any]:
    result = json.loads(json.dumps(crop))
    keyframes = crop.get("keyframes") or []
    if not keyframes:
        return result

    if crop.get("x_expr"):
        report.append(
            "  WARNING: crop uses clip-relative x_expr; verify the path manually"
        )
    delta = sub_start - part_start
    duration = sub_end - sub_start
    points: list[tuple[float, float]] = []
    for keyframe in keyframes:
        key_t = parse_time(keyframe.get("t"), "crop.keyframes.t") - delta
        if -EPS <= key_t <= duration + EPS:
            points.append((min(max(key_t, 0.0), duration), float(keyframe.get("x", 0.0))))
    points.append((0.0, crop_x_at(keyframes, delta)))
    points.append((duration, crop_x_at(keyframes, delta + duration)))
    points.sort(key=lambda point: point[0])

    merged: list[tuple[float, float]] = []
    for point_t, point_x in points:
        if merged and abs(point_t - merged[-1][0]) < 0.001:
            merged[-1] = (point_t, point_x)
        else:
            merged.append((point_t, point_x))
    if len(merged) < 2:
        merged = [(0.0, merged[0][1]), (duration, merged[0][1])]
    result["keyframes"] = [
        {"t": round(point_t, 3), "x": round(point_x, 3)}
        for point_t, point_x in merged
    ]
    return result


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


def assemble(
    edl: dict[str, Any], ranges: list[tuple[float, float]], report: list[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    audio = edl.get("audio_chunks") or []
    video = edl.get("video_parts") or []
    if not audio or not video:
        raise SystemExit("EDL must contain audio_chunks and video_parts")

    new_audio: list[dict[str, Any]] = []
    new_video: list[dict[str, Any]] = []
    for start, end in ranges:
        a_count = v_count = 0
        for chunk in audio:
            chunk_start = parse_time(chunk.get("in"), "audio.in")
            chunk_end = parse_time(chunk.get("out"), "audio.out")
            sub_start = max(start, chunk_start)
            sub_end = min(end, chunk_end)
            if sub_end - sub_start <= 0.01:
                continue
            piece = json.loads(json.dumps(chunk))
            piece["in"] = fmt_time(sub_start)
            piece["out"] = fmt_time(sub_end)
            piece["join"] = {"type": "cut"}
            new_audio.append(piece)
            a_count += 1
        for part in video:
            part_start = parse_time(part.get("in"), "video.in")
            part_end = parse_time(part.get("out"), "video.out")
            sub_start = max(start, part_start)
            sub_end = min(end, part_end)
            if sub_end - sub_start <= 0.01:
                continue
            piece = json.loads(json.dumps(part))
            piece["in"] = fmt_time(sub_start)
            piece["out"] = fmt_time(sub_end)
            piece["join"] = {"type": "cut"}
            if isinstance(piece.get("crop"), dict):
                piece["crop"] = slice_crop(
                    piece["crop"], part_start, sub_start, sub_end, report
                )
            new_video.append(piece)
            v_count += 1
        report.append(
            f"  range {fmt_time(start)}-{fmt_time(end)}: "
            f"{a_count} audio piece(s), {v_count} video piece(s)"
        )

    for index, chunk in enumerate(new_audio, 1):
        chunk["label"] = f"A{index}"
    for index, part in enumerate(new_video, 1):
        part["label"] = f"V{index}"

    audio_duration = sum(
        parse_time(chunk["out"]) - parse_time(chunk["in"]) for chunk in new_audio
    )
    video_duration = sum(
        parse_time(part["out"]) - parse_time(part["in"]) for part in new_video
    )
    if abs(audio_duration - video_duration) > 0.02:
        raise SystemExit(
            f"Audio/video duration mismatch: {audio_duration:.3f}s vs "
            f"{video_duration:.3f}s. Adjust the range boundaries."
        )
    report.append(
        f"  total: audio {audio_duration:.3f}s, video {video_duration:.3f}s"
    )
    return new_audio, new_video


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Assemble a new EDL from ordered source ranges."
    )
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument(
        "--range",
        action="append",
        required=True,
        metavar="START-END",
        help="Source range, for example 00:30:05.450-00:30:19.460. Repeat in order.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    ranges: list[tuple[float, float]] = []
    for raw in args.range:
        parts = raw.split("-")
        if len(parts) != 2:
            raise SystemExit(f"Invalid range {raw!r}; use START-END")
        start = parse_time(parts[0].strip(), "range start")
        end = parse_time(parts[1].strip(), "range end")
        if end <= start:
            raise SystemExit(f"Range end must be after start: {raw!r}")
        ranges.append((start, end))

    edl = load_edl(args.edl)
    report: list[str] = []
    audio, video = assemble(edl, ranges, report)
    edl["audio_chunks"] = audio
    edl["video_parts"] = video
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(edl, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"EDL: {args.edl}")
    print("\n".join(report))
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
