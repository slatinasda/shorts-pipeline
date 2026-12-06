#!/usr/bin/env python3
"""Generic QA helper for a rendered Short.

- Prints ffprobe stream/format info.
- Generates a 1 fps contact sheet for the final and (optionally) the master.
- Extracts QA frames at useful times.
- Measures audio mean/peak with volumedetect.
- Warns when video/audio durations differ or audio is outside the target range.

Example:
    python3 scripts/qa_short.py \
        --video renders/my-short/my-short_vertical.mp4 \
        --master renders/my-short/my-short.master_nosubs.mp4 \
        --times 0.5,3,12,30
"""

from __future__ import annotations

import argparse
import math
import re
import subprocess
from pathlib import Path


def run(command: list[str], check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise SystemExit(
            f"Command failed ({result.returncode}): {' '.join(command)}\n{result.stderr}"
        )
    return result


def probe(path: Path) -> dict[str, str]:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration,size:stream=index,codec_type,codec_name,width,height,"
        "r_frame_rate,sample_rate,channels,duration",
        "-of",
        "json",
        str(path),
    ]
    result = run(command)
    import json

    data = json.loads(result.stdout)
    info: dict[str, str] = {
        "duration": data.get("format", {}).get("duration", "0"),
        "size": data.get("format", {}).get("size", "0"),
    }
    for stream in data.get("streams", []):
        kind = stream.get("codec_type", "?")
        prefix = "video" if kind == "video" else "audio" if kind == "audio" else kind
        if prefix not in info:
            for key in (
                "codec_name",
                "width",
                "height",
                "r_frame_rate",
                "sample_rate",
                "channels",
                "duration",
            ):
                if key in stream:
                    info[f"{prefix}_{key}"] = str(stream[key])
    return info


def contact_sheet(video: Path, output: Path, cols: int = 8, fps: float = 1.0) -> None:
    info = probe(video)
    duration = float(info["duration"])
    frames = max(1, math.ceil(duration * fps))
    rows = max(1, math.ceil(frames / cols))
    command = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(video),
        "-vf",
        f"fps={fps},scale=216:-1,tile={cols}x{rows}",
        "-frames:v",
        "1",
        str(output),
    ]
    run(command)
    print(f"Wrote {output} ({cols}x{rows} tiles)")


def qa_frame(video: Path, seconds: float, output: Path) -> None:
    command = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(video),
        "-ss",
        f"{seconds:.3f}",
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(output),
    ]
    run(command)
    print(f"Wrote {output}")


def audio_levels(video: Path) -> tuple[float | None, float | None]:
    command = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(video),
        "-map",
        "0:a:0",
        "-af",
        "volumedetect",
        "-f",
        "null",
        "-",
    ]
    result = run(command, check=False)
    text = result.stderr
    mean = re.search(r"mean_volume:\s*(-?[\d.]+)\s*dB", text)
    peak = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", text)
    return (
        float(mean.group(1)) if mean else None,
        float(peak.group(1)) if peak else None,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="QA a rendered Short.")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--master", type=Path)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--cols", type=int, default=8)
    parser.add_argument("--fps", type=float, default=1.0)
    parser.add_argument(
        "--times",
        default="",
        help="Comma-separated clip-relative times for extra QA frames.",
    )
    args = parser.parse_args()

    if not args.video.exists():
        raise SystemExit(f"Video not found: {args.video}")
    out_dir = args.out_dir or args.video.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    info = probe(args.video)
    duration = float(info["duration"])
    print("Final:")
    for key in sorted(info):
        print(f"  {key}: {info[key]}")

    video_duration = float(info.get("video_duration", duration))
    audio_duration = float(info.get("audio_duration", duration))
    if abs(video_duration - audio_duration) > 0.2:
        print(
            f"WARNING: video/audio duration mismatch: "
            f"{video_duration:.3f}s vs {audio_duration:.3f}s"
        )
    else:
        print(f"Duration check: video {video_duration:.3f}s, audio {audio_duration:.3f}s")

    contact_sheet(args.video, out_dir / "contact.jpg", args.cols, args.fps)
    if args.master and args.master.exists():
        master_info = probe(args.master)
        print("\nMaster:")
        for key in sorted(master_info):
            print(f"  {key}: {master_info[key]}")
        contact_sheet(
            args.master, out_dir / "contact_master.jpg", args.cols, args.fps
        )

    times = [0.5, duration * 0.25, duration * 0.5, duration * 0.75, max(0.0, duration - 0.2)]
    if args.times:
        times += [float(value.strip()) for value in args.times.split(",") if value.strip()]
    seen = set()
    for index, seconds in enumerate(times, 1):
        seconds = max(0.0, min(seconds, max(0.0, duration - 0.05)))
        key = round(seconds, 3)
        if key in seen:
            continue
        seen.add(key)
        qa_frame(args.video, seconds, out_dir / f"qa_{index:02d}_{seconds:.1f}s.jpg")

    mean, peak = audio_levels(args.video)
    print("\nAudio:")
    print(f"  mean: {mean if mean is not None else 'n/a'} dB")
    print(f"  peak: {peak if peak is not None else 'n/a'} dB")
    if mean is not None and not (-18.0 <= mean <= -14.0):
        print("  WARNING: mean is outside the usual -18…-14 dB target")
    if peak is not None and peak > -1.0:
        print("  WARNING: peak is above -1.0 dB; lower the gain or limiter")

    print("\nQA checklist:")
    print("  [ ] speaker or engaged participant visible (reaction shots allowed)")
    print("  [ ] no banner-only, empty-chair or table-only frames")
    print("  [ ] captions max 2 lines, 2 words per line where possible")
    print("  [ ] active highlight works and does not reflow")
    print("  [ ] face zooms are 6–10%, 1.5–3 s, on a key phrase, captions stable")
    print("  [ ] text clear of eyes/face and bottom 400 px")
    print("  [ ] cuts verified with Whisper at start/end/joins")
    print("  [ ] no freeze or silent tail")


if __name__ == "__main__":
    main()
