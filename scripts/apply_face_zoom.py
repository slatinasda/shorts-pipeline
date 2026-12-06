#!/usr/bin/env python3
"""Apply a smooth face zoom / punch-in to a time range of a clean master.

Apply this to the **no-subs master**, then burn captions. If you apply it to a
video with burned ASS, the captions will zoom too and may clip.

Example:
    python3 scripts/apply_face_zoom.py \
        --input renders/my-short/my-short.master_nosubs.mp4 \
        --output renders/my-short/my-short.zoom.master_nosubs.mp4 \
        --start 12.0 --end 15.0 \
        --zoom 1.08 --ramp 0.3 \
        --center-x 0.5 --center-y 0.42

The zoom ramps in over ``--ramp`` seconds, holds, then ramps out. Audio is
re-encoded to AAC and kept in sync.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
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


def probe(path: Path) -> tuple[int, int, float, float]:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate:format=duration",
        "-of",
        "json",
    ]
    result = subprocess.run(command + [str(path)], capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"ffprobe failed:\n{result.stderr}")
    import json

    data = json.loads(result.stdout)
    stream = data["streams"][0]
    width = int(stream["width"])
    height = int(stream["height"])
    rate = stream.get("r_frame_rate", "30/1")
    try:
        numerator, denominator = rate.split("/")
        fps = float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    duration = float(data.get("format", {}).get("duration", 0.0))
    return width, height, fps, duration


def smoothstep(u: str) -> str:
    return f"({u}*{u}*(3-2*{u}))"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Apply a smooth face zoom/punch-in to a clean master."
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start", required=True, help="Zoom start, clip-relative.")
    parser.add_argument("--end", required=True, help="Zoom end, clip-relative.")
    parser.add_argument("--zoom", type=float, default=1.08, help="Peak zoom (1.08 = 8%%).")
    parser.add_argument(
        "--ramp",
        type=float,
        default=0.3,
        help="Ramp-in/out duration in seconds (default 0.3).",
    )
    parser.add_argument(
        "--center-x",
        type=float,
        default=0.5,
        help="Zoom center X as a fraction of width (default 0.5).",
    )
    parser.add_argument(
        "--center-y",
        type=float,
        default=0.45,
        help="Zoom center Y as a fraction of height (default 0.45, eyes/face).",
    )
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--preset", default="medium")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not args.input.exists():
        raise SystemExit(f"Input not found: {args.input}")
    if args.zoom < 1.0:
        raise SystemExit("--zoom must be >= 1.0")

    width, height, fps, duration = probe(args.input)
    start = max(0.0, parse_time(args.start))
    end = min(duration, parse_time(args.end))
    if end <= start:
        raise SystemExit("--end must be after --start")
    segment = end - start
    ramp = max(0.0, min(args.ramp, segment / 2))
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)

    if ramp > 0:
        t = f"(on/{fps:.6f})"
        u_in = f"({t}/{ramp:.6f})"
        u_out = f"(({t}-({segment:.6f}-{ramp:.6f}))/{ramp:.6f})"
        zoom_expr = (
            f"if(lt({t},{ramp:.6f}),1+({args.zoom - 1:.6f})*{smoothstep(u_in)},"
            f"if(lt({t},{segment - ramp:.6f}),{args.zoom:.6f},"
            f"if(lt({t},{segment:.6f}),"
            f"1+({args.zoom - 1:.6f})*(1-{smoothstep(u_out)}),1)))"
        )
    else:
        zoom_expr = f"{args.zoom:.6f}"

    x_expr = f"iw*{args.center_x:.6f}-(iw/zoom/2)"
    y_expr = f"ih*{args.center_y:.6f}-(ih/zoom/2)"
    zoompan = (
        f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':"
        f"d=1:s={width}x{height}:fps={fps:.6f}"
    )

    filters = []
    labels = []
    if start > 0.01:
        filters.append(
            f"[0:v]trim=start=0:end={start:.6f},setpts=PTS-STARTPTS,"
            f"fps={fps:.6f},scale={width}:{height}:flags=lanczos,setsar=1[v0]"
        )
        labels.append("[v0]")
    filters.append(
        f"[0:v]trim=start={start:.6f}:end={end:.6f},setpts=PTS-STARTPTS,"
        f"fps={fps:.6f},{zoompan},setsar=1[v1]"
    )
    labels.append("[v1]")
    if end < duration - 0.01:
        filters.append(
            f"[0:v]trim=start={end:.6f},setpts=PTS-STARTPTS,"
            f"fps={fps:.6f},scale={width}:{height}:flags=lanczos,setsar=1[v2]"
        )
        labels.append("[v2]")

    if len(labels) > 1:
        filters.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[v]")
    else:
        filters.append(f"{labels[0]}null[v]")

    command = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "warning",
        "-i",
        str(args.input),
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[v]",
        "-map",
        "0:a:0?",
        "-c:v",
        "libx264",
        "-crf",
        str(args.crf),
        "-preset",
        str(args.preset),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output),
    ]

    print(
        f"Input: {width}x{height} @ {fps:.3f} fps, {duration:.3f}s\n"
        f"Zoom: {start:.3f}–{end:.3f}s, peak {args.zoom:.3f}x, ramp {ramp:.3f}s\n"
        f"Center: ({args.center_x:.3f}, {args.center_y:.3f})\n"
    )
    print(shlex.join(command))
    if args.dry_run:
        print("Dry run: not rendering.")
        return
    result = subprocess.run(command)
    if result.returncode != 0:
        raise SystemExit(f"ffmpeg failed with exit code {result.returncode}")
    print(f"Done: {output}")


if __name__ == "__main__":
    main()
