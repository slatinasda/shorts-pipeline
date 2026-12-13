#!/usr/bin/env python3
"""Build a 9:16 vertical master from a JSON EDL.

The EDL separates *visual parts* (source intervals + crop) from *audio chunks*
(source intervals + gain/fades). This matches real edits: several camera cuts
can share one continuous audio interval, and assembled audio chunks can have
their own crossfades.

Example:
    python3 scripts/build_vertical_master.py \
        --edl renders/my-short/my-short.edl.json

The script prints the ffmpeg command and stores it next to the output as
``<output>.cmd.txt``. Use ``--dry-run`` to inspect without rendering.
"""

from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Time and probe helpers
# ---------------------------------------------------------------------------


def parse_time(value: Any, field: str = "time") -> float:
    """Parse seconds, MM:SS.mmm or HH:MM:SS.mmm into seconds."""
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


def probe_source(path: Path) -> dict[str, Any]:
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
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"ffprobe failed for {path}:\n{result.stderr}")
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": stream.get("r_frame_rate", "0/0"),
        "duration": float(data.get("format", {}).get("duration", 0.0)),
    }


def probe_duration(path: Path) -> float:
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
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"ffprobe failed for {path}:\n{result.stderr}")
    return float(result.stdout.strip())


def probe_stream_durations(path: Path) -> tuple[float | None, float | None]:
    """Return the actual encoded video and audio stream durations."""
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type,duration",
        "-of",
        "json",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        return None, None
    try:
        streams = json.loads(result.stdout).get("streams") or []
    except json.JSONDecodeError:
        return None, None
    video = audio = None
    for stream in streams:
        try:
            duration = float(stream.get("duration", 0.0))
        except (TypeError, ValueError):
            continue
        if stream.get("codec_type") == "video":
            video = duration
        elif stream.get("codec_type") == "audio":
            audio = duration
    return video, audio


# ---------------------------------------------------------------------------
# EDL validation
# ---------------------------------------------------------------------------


def load_edl(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"EDL not found: {path}")
    try:
        edl = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(edl, dict):
        raise SystemExit("EDL root must be a JSON object")
    return edl


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def normalize_parts(edl: dict[str, Any], source: Path) -> tuple[dict, list, list]:
    info = probe_source(source)
    source_duration = info["duration"]

    video_parts = edl.get("video_parts") or []
    audio_chunks = edl.get("audio_chunks") or []
    require(bool(video_parts), "EDL must contain at least one video_parts entry")
    require(bool(audio_chunks), "EDL must contain at least one audio_chunks entry")

    default_crop_w = round(info["height"] * 9 / 16)
    default_crop_h = info["height"]

    parts = []
    for index, raw in enumerate(video_parts, 1):
        require(isinstance(raw, dict), f"video_parts[{index}] must be an object")
        start = parse_time(raw.get("in"), f"video_parts[{index}].in")
        end = parse_time(raw.get("out"), f"video_parts[{index}].out")
        require(end > start, f"video_parts[{index}]: out must be after in")
        require(
            start >= 0 and end <= source_duration + 0.05,
            f"video_parts[{index}] is outside the source duration",
        )
        crop = raw.get("crop") or {}
        require(isinstance(crop, dict), f"video_parts[{index}].crop must be an object")
        crop_w = int(crop.get("width", default_crop_w))
        crop_h = int(crop.get("height", default_crop_h))
        crop_y = int(crop.get("y", 0))
        require(
            0 < crop_w <= info["width"],
            f"video_parts[{index}]: crop width {crop_w} exceeds source width",
        )
        require(
            0 < crop_h <= info["height"],
            f"video_parts[{index}]: crop height {crop_h} exceeds source height",
        )
        require(
            0 <= crop_y <= info["height"] - crop_h,
            f"video_parts[{index}]: crop y is outside the source height",
        )
        x_expr = crop.get("x_expr")
        keyframes_raw = crop.get("keyframes")
        keyframes = None
        if x_expr is not None and keyframes_raw is not None:
            raise SystemExit(
                f"video_parts[{index}].crop: use either x_expr or keyframes, not both"
            )
        if keyframes_raw is not None:
            require(
                isinstance(keyframes_raw, list) and len(keyframes_raw) >= 2,
                f"video_parts[{index}].crop.keyframes must be a list of at least 2 points",
            )
            parsed_keyframes = []
            for kf_index, kf in enumerate(keyframes_raw, 1):
                require(
                    isinstance(kf, dict) and "t" in kf and "x" in kf,
                    f"video_parts[{index}].crop.keyframes[{kf_index}] "
                    "must contain t and x",
                )
                kf_t = parse_time(
                    kf["t"], f"video_parts[{index}].crop.keyframes[{kf_index}].t"
                )
                kf_x = float(kf["x"])
                require(
                    0 <= kf_x <= info["width"] - crop_w,
                    f"video_parts[{index}].crop.keyframes[{kf_index}].x "
                    f"must be between 0 and {info['width'] - crop_w}",
                )
                parsed_keyframes.append((kf_t, kf_x))
            parsed_keyframes.sort(key=lambda item: item[0])
            for prev, curr in zip(parsed_keyframes, parsed_keyframes[1:]):
                require(
                    curr[0] > prev[0],
                    f"video_parts[{index}].crop.keyframes must have increasing t",
                )
            keyframes = parsed_keyframes
            x = keyframes[0][1]
        else:
            x = crop.get("x", 0)
            if x_expr is None:
                x = int(x)
                max_x = info["width"] - crop_w
                x = max(0, min(x, max_x))
        parts.append(
            {
                "index": index,
                "label": raw.get("label", f"V{index}"),
                "in": start,
                "out": end,
                "duration": end - start,
                "crop_w": crop_w,
                "crop_h": crop_h,
                "crop_x": x,
                "crop_x_expr": x_expr,
                "crop_keyframes": keyframes,
                "crop_easing": crop.get("easing", "smoothstep"),
                "crop_y": crop_y,
                "join": raw.get("join") or {"type": "cut"},
            }
        )

    default_audio_track = int(edl.get("audio_track", 0))
    chunks = []
    for index, raw in enumerate(audio_chunks, 1):
        require(isinstance(raw, dict), f"audio_chunks[{index}] must be an object")
        start = parse_time(raw.get("in"), f"audio_chunks[{index}].in")
        end = parse_time(raw.get("out"), f"audio_chunks[{index}].out")
        require(end > start, f"audio_chunks[{index}]: out must be after in")
        require(
            start >= 0 and end <= source_duration + 0.05,
            f"audio_chunks[{index}] is outside the source duration",
        )
        chunks.append(
            {
                "index": index,
                "label": raw.get("label", f"A{index}"),
                "in": start,
                "out": end,
                "duration": end - start,
                "gain_db": float(raw.get("gain_db", 0.0)),
                "limiter": float(raw.get("limiter", 0.95)),
                "fade_in": float(raw.get("fade_in", 0.02)),
                "fade_out": float(raw.get("fade_out", 0.02)),
                "audio_track": int(raw.get("audio_track", default_audio_track)),
                "extra_filter": raw.get("extra_filter", ""),
                "join": raw.get("join") or {"type": "cut"},
            }
        )

    return info, parts, chunks


# FFmpeg's expression parser fails with 99 or more nested if() calls, so a
# crop keyframe track can hold at most ~90 segments per filter chain. Dense
# (15 fps) planner output routinely exceeds that; split the part into
# contiguous chunks whose keyframes meet at a shared, interpolated boundary
# value. Boundaries are snapped to the output frame grid so chunk durations
# are whole frames and the concatenated video keeps the audio duration.
MAX_KEYFRAME_SEGMENTS = 90


def _crop_x_at(keyframes: list[tuple[float, float]], t: float) -> float:
    if t <= keyframes[0][0]:
        return keyframes[0][1]
    for (t0, x0), (t1, x1) in zip(keyframes, keyframes[1:]):
        if t <= t1:
            span = t1 - t0
            return x1 if span <= 0 else x0 + (x1 - x0) * (t - t0) / span
    return keyframes[-1][1]


def split_dense_parts(
    parts: list[dict], fps: float = 30.0, limit: int = MAX_KEYFRAME_SEGMENTS
) -> list[dict]:
    result: list[dict] = []
    for part in parts:
        keyframes = list(part["crop_keyframes"] or [])
        if not keyframes or len(keyframes) <= limit:
            result.append(part)
            continue

        if keyframes[0][0] > 0:
            keyframes.insert(0, (0.0, keyframes[0][1]))
        total = part["duration"]

        # Pick boundary keyframes so each chunk stays inside the nesting limit.
        boundaries: list[int] = []
        index = 0
        while index + limit - 1 < len(keyframes) - 1:
            index += limit - 1
            boundaries.append(index)

        cuts = [0.0]
        for boundary in boundaries:
            snapped = round(keyframes[boundary][0] * fps) / fps
            cuts.append(min(max(snapped, cuts[-1] + 1.0 / fps), total - 1.0 / fps))
        cuts.append(total)

        for position, (start, end) in enumerate(zip(cuts, cuts[1:])):
            chunk_keys = [(0.0, _crop_x_at(keyframes, start))]
            chunk_keys += [(t - start, x) for t, x in keyframes if start + 1e-6 < t < end - 1e-6]
            chunk_keys.append((end - start, _crop_x_at(keyframes, end)))

            chunk = dict(part)
            chunk["in"] = part["in"] + start
            chunk["duration"] = end - start
            chunk["out"] = chunk["in"] + chunk["duration"]
            chunk["crop_keyframes"] = chunk_keys
            chunk["crop_x_expr"] = None
            chunk["join"] = part["join"] if position == 0 else {"type": "cut"}
            result.append(chunk)

    for index, part in enumerate(result, 1):
        part["index"] = index
    return result


# ---------------------------------------------------------------------------
# Filter graph
# ---------------------------------------------------------------------------


def keyframe_expr(
    keyframes: list[tuple[float, float]], easing: str = "smoothstep"
) -> str:
    """Turn (t, x) keyframes into an ffmpeg crop x expression.

    ``t`` is clip-relative seconds. The expression is continuous, holds the
    first value before the first keyframe and the last value after the last.
    ``smoothstep`` has zero velocity at each keyframe, which avoids visible
    jerks when the speaker changes direction.
    """
    easing = easing.lower()
    if easing not in {"linear", "smoothstep", "ease_in_out"}:
        raise SystemExit(
            f"Unsupported crop easing {easing!r}; use linear or smoothstep"
        )

    pieces: list[tuple[float, str]] = []
    for (t0, x0), (t1, x1) in zip(keyframes, keyframes[1:]):
        span = max(t1 - t0, 0.001)
        u = f"((t-{t0:.3f})/{span:.3f})"
        if easing == "linear":
            curve = u
        else:
            # smoothstep: 3u^2 - 2u^3, zero velocity at both ends
            curve = f"({u}*{u}*(3-2*{u}))"
        piece = f"{x0:.3f}+({x1 - x0:.3f})*{curve}"
        pieces.append((t1, piece))

    expr = f"{keyframes[-1][1]:.3f}"
    for t1, piece in reversed(pieces):
        expr = f"if(lt(t,{t1:.3f}),{piece},{expr})"

    first_t, first_x = keyframes[0]
    if first_t > 0.001:
        expr = f"if(lt(t,{first_t:.3f}),{first_x:.3f},{expr})"
    return expr


def build_video_filters(
    parts: list[dict], info: dict, edl: dict
) -> tuple[str, str, float]:
    video_cfg = edl.get("video") or {}
    format_cfg = edl.get("format") or {}
    fps = int(format_cfg.get("fps", 30))
    out_w = int(format_cfg.get("width", 1080))
    out_h = int(format_cfg.get("height", 1920))
    unsharp = video_cfg.get("unsharp", "5:5:0.5:5:5:0")
    eq = video_cfg.get("eq", "contrast=1.04:saturation=1.03")

    filters: list[str] = []
    for part in parts:
        index = part["index"] - 1
        chain = [
            f"fps={fps}",
            "setpts=PTS-STARTPTS",
        ]
        if part["crop_x_expr"]:
            chain.append(
                f"crop={part['crop_w']}:{part['crop_h']}:"
                f"x='{part['crop_x_expr']}':y={part['crop_y']}"
            )
        elif part["crop_keyframes"]:
            expr = keyframe_expr(part["crop_keyframes"], part["crop_easing"])
            chain.append(
                f"crop={part['crop_w']}:{part['crop_h']}:"
                f"x='{expr}':y={part['crop_y']}"
            )
        else:
            chain.append(
                f"crop={part['crop_w']}:{part['crop_h']}:"
                f"{part['crop_x']}:{part['crop_y']}"
            )
        chain.append(f"scale={out_w}:{out_h}:flags=lanczos")
        if unsharp:
            chain.append(f"unsharp={unsharp}")
        chain.append("setsar=1")
        filters.append(f"[{index}:v]{','.join(chain)}[v{index}]")

    current = "[v0]"
    current_duration = parts[0]["duration"]
    for part in parts[1:]:
        index = part["index"] - 1
        join = part["join"]
        join_type = str(join.get("type", "cut")).lower()
        if join_type == "cut":
            out = f"[vc{index}]"
            filters.append(f"{current}[v{index}]concat=n=2:v=1:a=0{out}")
            current = out
            current_duration += part["duration"]
        elif join_type == "xfade":
            transition = join.get("transition", "fade")
            duration = float(join.get("duration", 0.25))
            require(
                0 < duration < min(current_duration, part["duration"]),
                f"video part {part['label']}: xfade duration must be shorter "
                "than both adjacent parts",
            )
            offset = current_duration - duration
            out = f"[vx{index}]"
            filters.append(
                f"{current}[v{index}]xfade=transition={transition}:"
                f"duration={duration:.6f}:offset={offset:.6f}{out}"
            )
            current = out
            current_duration += part["duration"] - duration
        else:
            raise SystemExit(
                f"video part {part['label']}: unsupported join type {join_type!r}"
            )

    if eq:
        filters.append(f"{current}eq={eq}[v]")
    else:
        filters.append(f"{current}null[v]")
    return ";".join(filters), "[v]", current_duration


def build_audio_filters(
    chunks: list[dict], info: dict, edl: dict, video_part_count: int | None = None
) -> tuple[str, str, float]:
    format_cfg = edl.get("format") or {}
    sample_rate = int(format_cfg.get("sample_rate", 48000))
    if video_part_count is None:
        video_part_count = len(edl.get("video_parts") or [])

    filters: list[str] = []
    for position, chunk in enumerate(chunks):
        input_index = video_part_count + chunk["index"] - 1
        join_type = str(chunk["join"].get("type", "cut")).lower()
        next_join_type = ""
        if position + 1 < len(chunks):
            next_join_type = str(
                chunks[position + 1]["join"].get("type", "cut")
            ).lower()
        # A crossfade already provides its own fade; avoid doubling it.
        fade_in = 0.0 if join_type == "acrossfade" else chunk["fade_in"]
        fade_out = 0.0 if next_join_type == "acrossfade" else chunk["fade_out"]

        chain = [
            "asetpts=PTS-STARTPTS",
        ]
        if abs(chunk["gain_db"]) > 0.001:
            chain.append(f"volume={chunk['gain_db']}dB")
        if chunk["limiter"] > 0:
            # level=false keeps the requested ceiling; the default auto-level
            # would raise the output back to 0 dBFS.
            chain.append(f"alimiter=limit={chunk['limiter']}:level=false")
        chain.append(f"aresample={sample_rate}")
        if fade_in > 0:
            chain.append(f"afade=t=in:st=0:d={fade_in:.6f}")
        if fade_out > 0:
            fade_start = max(0.0, chunk["duration"] - fade_out)
            chain.append(
                f"afade=t=out:st={fade_start:.6f}:d={fade_out:.6f}"
            )
        if chunk["extra_filter"]:
            chain.append(chunk["extra_filter"])
        filters.append(
            f"[{input_index}:a:{chunk['audio_track']}]{','.join(chain)}[a{chunk['index'] - 1}]"
        )

    current = "[a0]"
    current_duration = chunks[0]["duration"]
    for chunk in chunks[1:]:
        index = chunk["index"] - 1
        join = chunk["join"]
        join_type = str(join.get("type", "cut")).lower()
        if join_type == "cut":
            out = f"[ac{index}]"
            filters.append(f"{current}[a{index}]concat=n=2:v=0:a=1{out}")
            current = out
            current_duration += chunk["duration"]
        elif join_type == "acrossfade":
            duration = float(join.get("duration", 0.12))
            require(
                0 < duration < min(current_duration, chunk["duration"]),
                f"audio chunk {chunk['label']}: acrossfade duration must be "
                "shorter than both adjacent chunks",
            )
            out = f"[ax{index}]"
            filters.append(
                f"{current}[a{index}]acrossfade=d={duration:.6f}:c1=tri:c2=tri{out}"
            )
            current = out
            current_duration += chunk["duration"] - duration
        else:
            raise SystemExit(
                f"audio chunk {chunk['label']}: unsupported join type {join_type!r}"
            )

    filters.append(f"{current}anull[a]")
    return ";".join(filters), "[a]", current_duration


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a 9:16 vertical master from a JSON EDL."
    )
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--duration-source",
        choices=["warn", "shortest", "video", "audio"],
        default="audio",
        help="Which stream sets the output duration (default: audio). Audio is "
        "the timing source; per-part frame rounding can make video a few frames "
        "longer and leave a silent tail.",
    )
    parser.add_argument("--tolerance", type=float, default=0.15)
    args = parser.parse_args()

    edl_path = args.edl.resolve()
    edl = load_edl(edl_path)
    root = edl_path.parent

    source_value = edl.get("source")
    if not source_value:
        raise SystemExit("EDL must contain a 'source' path")
    source = Path(source_value)
    if not source.is_absolute():
        source = (root / source).resolve()
    if not source.exists():
        raise SystemExit(f"Source not found: {source}")

    output_value = edl.get("output")
    if not output_value:
        raise SystemExit("EDL must contain an 'output' path")
    output = Path(output_value)
    if not output.is_absolute():
        output = (root / output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    info, parts, chunks = normalize_parts(edl, source)
    parts = split_dense_parts(parts, fps=float((edl.get("format") or {}).get("fps", 30)))
    video_filters, video_label, video_duration = build_video_filters(parts, info, edl)
    audio_filters, audio_label, audio_duration = build_audio_filters(
        chunks, info, edl, video_part_count=len(parts)
    )

    if abs(video_duration - audio_duration) > args.tolerance:
        message = (
            f"Duration mismatch: video {video_duration:.3f}s, "
            f"audio {audio_duration:.3f}s (tolerance {args.tolerance}s)"
        )
        if args.duration_source == "warn":
            print(f"WARNING: {message}", file=sys.stderr)
        elif args.duration_source == "shortest":
            print(f"NOTE: {message}; using -shortest", file=sys.stderr)
        else:
            target = video_duration if args.duration_source == "video" else audio_duration
            print(f"NOTE: {message}; trimming to {target:.3f}s", file=sys.stderr)
    else:
        print(
            f"Durations match: video {video_duration:.3f}s, "
            f"audio {audio_duration:.3f}s"
        )

    format_cfg = edl.get("format") or {}
    fps = int(format_cfg.get("fps", 30))
    out_w = int(format_cfg.get("width", 1080))
    out_h = int(format_cfg.get("height", 1920))
    crf = int(format_cfg.get("crf", 18))
    preset = format_cfg.get("preset", "medium")
    pix_fmt = format_cfg.get("pix_fmt", "yuv420p")
    audio_bitrate = format_cfg.get("audio_bitrate", "192k")

    command: list[str] = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning"]
    for part in parts:
        command += [
            "-ss",
            f"{part['in']:.3f}",
            "-t",
            f"{part['duration']:.3f}",
            "-i",
            str(source),
        ]
    for chunk in chunks:
        command += [
            "-ss",
            f"{chunk['in']:.3f}",
            "-t",
            f"{chunk['duration']:.3f}",
            "-i",
            str(source),
        ]

    filter_complex = video_filters + ";" + audio_filters
    command += [
        "-filter_complex",
        filter_complex,
        "-map",
        video_label,
        "-map",
        audio_label,
        "-c:v",
        "libx264",
        "-crf",
        str(crf),
        "-preset",
        str(preset),
        "-pix_fmt",
        str(pix_fmt),
        "-c:a",
        "aac",
        "-b:a",
        str(audio_bitrate),
        "-movflags",
        "+faststart",
    ]
    if args.duration_source == "shortest":
        command.append("-shortest")
    elif args.duration_source == "video":
        command += ["-t", f"{video_duration:.3f}"]
    elif args.duration_source == "audio":
        command += ["-t", f"{audio_duration:.3f}"]
    command.append(str(output))

    print("\nEDL summary")
    print(f"  source: {source}")
    print(f"  output: {output}")
    print(f"  source frame: {info['width']}x{info['height']} @ {info['fps']}")
    print(f"  output frame: {out_w}x{out_h} @ {fps}")
    print("\n  video parts:")
    for part in parts:
        if part["crop_x_expr"]:
            crop = part["crop_x_expr"]
        elif part["crop_keyframes"]:
            crop = f"keyframes({len(part['crop_keyframes'])}, {part['crop_easing']})"
        else:
            crop = part["crop_x"]
        print(
            f"    {part['label']:>4}  {fmt_time(part['in'])}–{fmt_time(part['out'])}"
            f"  {part['duration']:7.3f}s  crop x={crop}  join={part['join'].get('type', 'cut')}"
        )
    print("\n  audio chunks:")
    for chunk in chunks:
        print(
            f"    {chunk['label']:>4}  {fmt_time(chunk['in'])}–{fmt_time(chunk['out'])}"
            f"  {chunk['duration']:7.3f}s  gain={chunk['gain_db']:+.1f}dB"
            f"  join={chunk['join'].get('type', 'cut')}"
        )

    command_text = shlex.join(command)
    print("\nffmpeg command:\n" + command_text + "\n")
    (output.parent / f"{output.name}.cmd.txt").write_text(
        command_text + "\n", encoding="utf-8"
    )
    print(f"Wrote {output.parent / (output.name + '.cmd.txt')}")

    if args.dry_run:
        print("Dry run: not rendering.")
        return

    print("Rendering…")
    result = subprocess.run(command)
    if result.returncode != 0:
        raise SystemExit(f"ffmpeg failed with exit code {result.returncode}")

    rendered_duration = probe_duration(output)
    video_actual, audio_actual = probe_stream_durations(output)
    print(f"Done: {output} ({rendered_duration:.3f}s)")
    if video_actual is not None and audio_actual is not None:
        drift = video_actual - audio_actual
        print(
            f"Streams: video {video_actual:.3f}s, audio {audio_actual:.3f}s "
            f"(video-audio {drift:+.3f}s)"
        )
        if abs(drift) > 0.05:
            print(
                "WARNING: video and audio stream durations differ by more than "
                "0.05s; check for a trailing freeze or cut audio.",
                file=sys.stderr,
            )


if __name__ == "__main__":
    main()
