#!/usr/bin/env python3
"""Verify cut boundaries in a rendered Short with local Whisper.

For each requested point, extract a short audio window and transcribe it with
``transcribe.sh`` (or any Whisper command that accepts ``-l`` and ``-m``).
Whisper auto-detects the language unless ``--language`` is given.
Run this after the final render, before publishing.

Examples:
    python3 scripts/verify_cuts.py \
        --video renders/my-short/my-short_vertical.mp4 \
        --times start,15.8,37.0,end

    python3 scripts/verify_cuts.py \
        --video renders/my-short/my-short_vertical.mp4 \
        --times 12.5,28.0 --window 2.5
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"ffprobe failed:\n{result.stderr}")
    return float(result.stdout.strip())


def parse_points(raw: str, duration: float) -> list[tuple[str, float]]:
    points = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        if item.lower() == "start":
            points.append(("start", 0.0))
        elif item.lower() == "end":
            points.append(("end", max(0.0, duration - 5.0)))
        else:
            points.append((item, float(item)))
    if not points:
        raise SystemExit("No verification points supplied")
    return points


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Short cut boundaries.")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument(
        "--times",
        default="start,end",
        help="Comma-separated times: seconds, 'start', or 'end'.",
    )
    parser.add_argument("--window", type=float, default=2.5)
    parser.add_argument(
        "--language",
        default=None,
        help="Language code for Whisper; omit to auto-detect.",
    )
    parser.add_argument("--model", default="turbo")
    parser.add_argument(
        "--whisper",
        type=Path,
        default=Path("./transcribe.sh"),
        help="Path to the Whisper wrapper (default: ./transcribe.sh).",
    )
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not args.video.exists():
        raise SystemExit(f"Video not found: {args.video}")
    whisper_path = args.whisper.resolve()
    if not whisper_path.exists():
        raise SystemExit(
            f"Whisper helper not found: {whisper_path}\n"
            "Run from the pipeline root or pass --whisper /path/to/transcribe.sh"
        )

    duration = probe_duration(args.video)
    out_dir = args.out_dir or args.video.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    points = parse_points(args.times, duration)

    print(f"Video: {args.video} ({duration:.3f}s)")
    for label, point in points:
        if label in {"start", "end"}:
            start = point
            clip_duration = min(5.0, max(0.0, duration - start))
        else:
            start = max(0.0, point - args.window)
            clip_duration = min(args.window * 2, max(0.0, duration - start))
        if clip_duration <= 0:
            print(f"Skipping {label}: empty window")
            continue

        safe_label = label.replace(":", "_").replace(".", "_")
        wav = out_dir / f"cut_{safe_label}.wav"
        extract = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(args.video),
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{clip_duration:.3f}",
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(wav),
        ]
        print(f"\n[{label}] {start:.3f}–{start + clip_duration:.3f}s")
        print("  " + " ".join(extract))
        if not args.dry_run:
            subprocess.run(extract, check=True)

        whisper_command = [str(whisper_path), str(wav)]
        if args.language:
            whisper_command += ["-l", args.language]
        whisper_command += ["-m", "1"]
        print("  " + " ".join(whisper_command))
        if args.dry_run:
            continue

        with tempfile.TemporaryDirectory(prefix="cutcheck_") as temp_dir:
            temp_path = Path(temp_dir)
            temp_wav = temp_path / wav.name
            shutil.copy2(wav, temp_wav)
            whisper_args = [str(whisper_path), str(temp_wav)]
            if args.language:
                whisper_args += ["-l", args.language]
            whisper_args += ["-m", "1"]
            result = subprocess.run(
                whisper_args,
                cwd=temp_dir,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                print("  Whisper failed:")
                print(
                    "  "
                    + (result.stderr or result.stdout).strip().replace("\n", "\n  ")
                )
                continue
            transcript = ""
            text_file = temp_path / f"{temp_wav.stem}.txt"
            srt_file = temp_path / f"{temp_wav.stem}.srt"
            if text_file.exists():
                transcript = text_file.read_text(encoding="utf-8").strip()
            elif srt_file.exists():
                lines = srt_file.read_text(encoding="utf-8").splitlines()
                transcript = " ".join(
                    line
                    for line in lines
                    if line and "-->" not in line and not line.isdigit()
                )
            else:
                transcript = (result.stdout or "").strip()
            (out_dir / f"cut_{safe_label}.txt").write_text(
                transcript + "\n", encoding="utf-8"
            )
            print("  transcript:")
            for line in transcript.splitlines():
                print(f"    {line}")
            print(f"  saved: {out_dir / f'cut_{safe_label}.txt'}")


if __name__ == "__main__":
    main()
