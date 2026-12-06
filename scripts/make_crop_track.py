#!/usr/bin/env python3
"""Turn sampled face positions into smooth, EDL-ready crop keyframes.

Input CSV: two columns, no header required:

    t,face_center_x
    0.0,700
    0.5,690
    1.0,660
    ...

`t` is clip-relative seconds (use 0 at the start of the video part that will
receive the crop). `face_center_x` is the face centre in source pixels.

The helper:

1. computes the desired crop x = face_x - crop_width/2;
2. clamps it to the source frame;
3. smooths it with a moving average;
4. applies a dead zone (ignore small movements) and a speed limit;
5. emits EDL keyframes with smoothstep interpolation.

Example:
    python3 scripts/make_crop_track.py \
        --csv face_track.csv \
        --crop-width 405 \
        --source-width 1280 \
        --smoothing 5 \
        --dead-zone 0.03 \
        --max-speed 110 \
        --out crop_track.json

Paste the resulting `crop` object into the matching `video_parts[]` entry.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def parse_time(value: str) -> float:
    text = value.strip().replace(",", ".")
    parts = text.split(":")
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(value)


def parse_csv(path: Path) -> list[tuple[float, float]]:
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 2:
            raise SystemExit(f"{path}:{line_number}: expected two columns")
        try:
            t = parse_time(parts[0])
            face_x = float(parts[1])
        except ValueError:
            # Skip a header row anywhere near the top.
            header_names = {"t", "time", "timestamp", "seconds"}
            if parts[0].strip().lower() in header_names:
                continue
            raise SystemExit(f"{path}:{line_number}: invalid number")
        rows.append((t, face_x))
    if len(rows) < 2:
        raise SystemExit("Need at least two samples")
    rows.sort(key=lambda item: item[0])
    for (t0, _), (t1, _) in zip(rows, rows[1:]):
        if t1 <= t0:
            raise SystemExit("Sample times must be strictly increasing")
    return rows


def moving_average(values: list[float], window: int) -> list[float]:
    if window <= 1:
        return values[:]
    radius = window // 2
    result = []
    for index in range(len(values)):
        start = max(0, index - radius)
        end = min(len(values), index + radius + 1)
        result.append(sum(values[start:end]) / (end - start))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build smooth EDL crop keyframes from face-position samples."
    )
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--crop-width", type=int, default=405)
    parser.add_argument("--source-width", type=int, default=1280)
    parser.add_argument(
        "--smoothing",
        type=int,
        default=5,
        help="Moving-average window in samples (1 disables smoothing).",
    )
    parser.add_argument(
        "--dead-zone",
        type=float,
        default=0.03,
        help="Hold the crop until the face moves more than this fraction of source width.",
    )
    parser.add_argument(
        "--max-speed",
        type=float,
        default=120.0,
        help="Maximum crop speed in source pixels/second (0 disables).",
    )
    parser.add_argument(
        "--min-step",
        type=float,
        default=2.0,
        help="Only emit a new keyframe when x changes by more than this many pixels.",
    )
    parser.add_argument(
        "--min-interval",
        type=float,
        default=0.25,
        help="Minimum seconds between emitted keyframes.",
    )
    parser.add_argument(
        "--easing",
        choices=["smoothstep", "linear"],
        default="smoothstep",
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    rows = parse_csv(args.csv)
    max_x = max(0, args.source_width - args.crop_width)
    desired = []
    for _, face_x in rows:
        x = face_x - args.crop_width / 2
        desired.append(max(0.0, min(float(max_x), x)))

    smoothed = moving_average(desired, args.smoothing)

    output_x: list[float] = [smoothed[0]]
    dead_zone_px = max(0.0, args.dead_zone * args.source_width)
    for index in range(1, len(rows)):
        dt = max(rows[index][0] - rows[index - 1][0], 0.001)
        previous = output_x[-1]
        target = smoothed[index]
        if abs(target - previous) < dead_zone_px:
            x = previous
        else:
            x = target
        if args.max_speed > 0:
            max_step = args.max_speed * dt
            if abs(x - previous) > max_step:
                x = previous + math.copysign(max_step, x - previous)
        output_x.append(max(0.0, min(float(max_x), x)))

    keyframes = []
    last_t = None
    last_x = None
    for (t, _), x in zip(rows, output_x):
        if last_t is None:
            keyframes.append({"t": round(t, 3), "x": round(x, 1)})
            last_t, last_x = t, x
            continue
        if t - last_t < args.min_interval and abs(x - last_x) < args.min_step:
            continue
        if abs(x - last_x) < args.min_step and t - last_t < 1.0:
            continue
        keyframes.append({"t": round(t, 3), "x": round(x, 1)})
        last_t, last_x = t, x
    if keyframes[-1]["t"] != round(rows[-1][0], 3):
        keyframes.append({"t": round(rows[-1][0], 3), "x": round(output_x[-1], 1)})

    crop = {"keyframes": keyframes, "easing": args.easing}
    payload = {"crop": crop}
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)

    speeds = [
        abs(output_x[i] - output_x[i - 1]) / max(rows[i][0] - rows[i - 1][0], 0.001)
        for i in range(1, len(rows))
    ]
    print(f"Samples: {len(rows)}")
    print(f"Keyframes: {len(keyframes)}")
    print(f"Crop x range: {min(output_x):.0f}…{max(output_x):.0f} px "
          f"(max {max_x} px)")
    print(f"Peak requested speed: {max(speeds) if speeds else 0:.1f} px/s")
    if args.max_speed > 0 and speeds and max(speeds) > args.max_speed * 1.05:
        print(
            "NOTE: smoothing/rate limiting reduced the peak. Check the crop "
            "frames before rendering."
        )
    print("Paste the `crop` object into the matching video_parts[] entry.")


if __name__ == "__main__":
    main()
