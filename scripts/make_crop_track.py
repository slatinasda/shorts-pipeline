#!/usr/bin/env python3
"""Turn sampled face positions into smooth, EDL-ready crop keyframes.

Input CSV: two or three columns, no header required:

    t,face_center_x[,face_width]
    0.0,700,180
    0.5,690,182
    1.0,660,178
    ...

`t` is clip-relative seconds, `face_center_x` is the face centre and
`face_width` the face box width, both in source pixels. The third column is
optional; when present the planner adapts the crop margin to the face size.

Two planners are available:

``--planner qp`` (default)
    Solves a constrained least-squares camera path (per-frame, dense):

        minimise  sum (x_t - target_t)^2 + lam * sum (x_t - x_t-1)^2
        subject to  lo_t <= x_t <= hi_t            (frame + face margin)
                    |x_t - x_t-1| <= max_speed / fps

    ``lo_t``/``hi_t`` are derived from the face box so the face can never
    leave a safety margin, while the smoothing weight controls how tightly
    the crop chases the target. Output is dense (``--dense-fps``) linear
    keyframes, which give continuous motion instead of the ease-in/ease-out
    pulse that smoothstep produces on a walking speaker.

    Parameters can be set by hand or chosen automatically from the footage
    (``--preset auto``, the default): face size sets the margin, measured
    face speed sets the smoothing time constant and the speed limit, and a
    locked-off shot becomes a static crop. Presets ``talking-head``,
    ``lecture``, ``dynamic`` and ``static`` override the auto choice.

``--planner legacy``
    moving average -> dead zone -> speed limit -> sparse keyframes. Good for
    discrete "move, then hold" camera moves, or when no numpy is available.

Examples:
    # auto params from the footage (default)
    python3 scripts/make_crop_track.py \
        --csv face_track.csv --crop-width 1216 --source-width 3840 \
        --out crop_track.json

    # force the lecture preset
    python3 scripts/make_crop_track.py \
        --csv face_track.csv --crop-width 1216 --source-width 3840 \
        --preset lecture --out crop_track.json

    # legacy planner
    python3 scripts/make_crop_track.py \
        --csv face_track.csv --crop-width 405 --source-width 1280 \
        --planner legacy --smoothing 5 --dead-zone 0.03 \
        --max-speed 110 --out crop_track.json

Paste the resulting `crop` object into the matching `video_parts[]` entry.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

#: Preset parameters for the constrained planner.
#:
#: ``margin`` is the fraction of crop width kept clear between face and edge
#: (auto: 0.5 x face width + 10% of the crop). ``smoothness`` is the smoothing
#: time constant in *seconds* (auto: derived from measured face speed).
#: ``vmax_frac`` is the crop speed limit in crop widths per second.
PRESETS: dict[str, dict[str, float]] = {
    "talking-head": {"margin": 0.20, "smoothness": 0.32, "vmax_frac": 0.15, "hold": 0.12},
    "lecture": {"margin": 0.15, "smoothness": 0.19, "vmax_frac": 0.38, "hold": 0.06},
    "dynamic": {"margin": 0.12, "smoothness": 0.14, "vmax_frac": 0.70, "hold": 0.03},
    "static": {"force_static": 1.0},
}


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


def parse_csv(path: Path) -> list[tuple[float, float, float | None]]:
    rows: list[tuple[float, float, float | None]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 2:
            raise SystemExit(f"{path}:{line_number}: expected at least two columns")
        try:
            t = parse_time(parts[0])
            face_x = float(parts[1])
        except ValueError:
            # Skip a header row anywhere near the top.
            header_names = {"t", "time", "timestamp", "seconds"}
            if parts[0].strip().lower() in header_names:
                continue
            raise SystemExit(f"{path}:{line_number}: invalid number")
        width = None
        if len(parts) >= 3 and parts[2]:
            try:
                width = float(parts[2])
            except ValueError:
                header_names = {"face_width", "width", "w", "face_w"}
                if parts[2].strip().lower() not in header_names:
                    raise SystemExit(f"{path}:{line_number}: invalid face width")
        rows.append((t, face_x, width))
    if len(rows) < 2:
        raise SystemExit("Need at least two samples")
    rows.sort(key=lambda item: item[0])
    for (t0, _, _), (t1, _, _) in zip(rows, rows[1:]):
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


# ---------------------------------------------------------------------------
# Track profiling: measure the footage, then choose parameters
# ---------------------------------------------------------------------------


def _percentile(values: np.ndarray, q: float) -> float:
    return float(np.percentile(values, q)) if len(values) else 0.0


def profile_track(
    rows: list[tuple[float, float, float | None]],
    crop_width: int,
    dense_fps: float = 15.0,
) -> dict:
    """Measure how the subject moves and recommend planner parameters.

    Everything here is derived from the detector output, so it adapts to a
    locked-off talking head, a speaker pacing the stage, or handheld footage
    without any per-video tuning.
    """
    times = np.array([row[0] for row in rows], dtype=float)
    face = np.array([row[1] for row in rows], dtype=float)
    widths = np.array([row[2] if row[2] is not None else np.nan for row in rows], dtype=float)

    duration = float(times[-1] - times[0])
    sample_rate = (len(times) - 1) / duration if duration > 0 else 8.0

    if np.isfinite(widths).any():
        face_width = float(np.nanmedian(widths))
        width_source = "measured"
    else:
        # No width column: assume the face is ~22% of a 9:16 crop.
        face_width = 0.22 * crop_width
        width_source = "assumed"

    # Speed over a ~0.4 s window: filters landmark jitter but keeps real moves.
    k = max(1, int(round(0.4 * sample_rate)))
    if len(face) > k:
        dt = times[k:] - times[:-k]
        dx = face[k:] - face[:-k]
        valid = dt > 0
        speed = np.abs(dx[valid] / dt[valid]) if valid.any() else np.array([0.0])
    else:
        speed = np.array([0.0])

    p50 = _percentile(speed, 50)
    p90 = _percentile(speed, 90)
    p95 = _percentile(speed, 95)
    travel = float(face.max() - face.min())
    p95_frac = p95 / crop_width
    travel_frac = travel / crop_width

    if travel_frac < 0.06 and p95_frac < 0.10:
        # The subject never leaves the safe centre: a locked crop is correct.
        kind = "static"
    elif p95_frac < 0.10:
        kind = "drift"
    elif p95_frac < 0.45:
        kind = "moving"
    else:
        kind = "dynamic"

    # Margin: half a face plus 10% of the crop, so a close-up gets more room
    # and a wide shot does not over-constrain the path.
    margin = min(0.40, max(0.10, 0.5 * face_width / crop_width + 0.10))

    # Hold band: the crop stays still while the face moves less than this
    # fraction of the crop width. Kills 1-2 px head-bob chasing, which reads as
    # shimmer/blur on an upscaled crop. Adaptive: seated/slow footage gets a
    # wide band (camera mostly locked), fast footage a narrow one (stay close).
    hold = min(0.14, max(0.04, 0.16 - 0.20 * p95_frac))

    # Optimal time constant. Inside the hold band there is no motion at all;
    # when a move triggers it should settle before the face traverses another
    # band and before it uses up half the margin:
    #     tau <= min(hold, 0.5*margin) * crop_width / speed
    budget = min(hold, 0.5 * margin) * crop_width
    tau = min(0.35, max(0.12, budget / max(p95, 1.0)))

    # Speed limit: slightly below the subject's own peak speed, clamped to a
    # sane camera-move range (0.20 .. 0.70 crop widths per second). The box
    # constraint still overrides it if the subject is about to leave frame.
    vmax_frac = min(0.70, max(0.20, 0.9 * p95_frac))

    return {
        "kind": kind,
        "face_width": face_width,
        "width_source": width_source,
        "speed_p50": p50,
        "speed_p90": p90,
        "speed_p95": p95,
        "speed_p95_frac": p95_frac,
        "travel": travel,
        "travel_frac": travel_frac,
        "margin": margin,
        "hold": hold,
        "tau": tau,
        "lam": (tau * dense_fps) ** 2,
        "max_speed": vmax_frac * crop_width,
        "max_speed_frac": vmax_frac,
        "static": kind == "static",
    }


def resolve_params(
    profile: dict,
    crop_width: int,
    *,
    preset: str = "auto",
    margin: float | None = None,
    smoothness: float | None = None,
    hold: float | None = None,
    max_speed: float | None = None,
    lam: float | None = None,
    dense_fps: float = 15.0,
) -> dict:
    """Combine the measured profile, a preset, and explicit overrides."""
    params = dict(profile)
    params["preset"] = preset
    if preset in PRESETS:
        override = PRESETS[preset]
        if "margin" in override:
            params["margin"] = override["margin"]
        if "smoothness" in override:
            params["tau"] = override["smoothness"]
        if "hold" in override:
            params["hold"] = override["hold"]
        if "vmax_frac" in override:
            params["max_speed"] = override["vmax_frac"] * crop_width
            params["max_speed_frac"] = override["vmax_frac"]
        if override.get("force_static"):
            params["static"] = True
            params["kind"] = "static"
    elif preset != "auto":
        raise SystemExit(f"Unknown preset {preset!r}; use auto, {', '.join(PRESETS)}")

    if margin is not None:
        params["margin"] = margin
    if smoothness is not None:
        params["tau"] = smoothness
    if hold is not None:
        params["hold"] = hold
    if max_speed is not None:
        params["max_speed"] = max_speed
        params["max_speed_frac"] = max_speed / crop_width
    params["lam"] = lam if lam is not None else (params["tau"] * dense_fps) ** 2
    return params


# ---------------------------------------------------------------------------
# Constrained planner
# ---------------------------------------------------------------------------


def _thomas(lower: np.ndarray, diag: np.ndarray, upper: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    """Solve a tridiagonal system in O(n) without pulling in scipy."""
    n = len(diag)
    if n == 1:
        return rhs / diag
    d = diag.astype(float).copy()
    r = rhs.astype(float).copy()
    c = upper.astype(float)
    b = lower.astype(float)
    for i in range(1, n):
        factor = b[i - 1] / d[i - 1]
        d[i] -= factor * c[i - 1]
        r[i] -= factor * r[i - 1]
    x = np.empty(n, dtype=float)
    x[-1] = r[-1] / d[-1]
    for i in range(n - 2, -1, -1):
        x[i] = (r[i] - c[i] * x[i + 1]) / d[i]
    return x


def plan_crop_x(
    target: np.ndarray,
    lo: np.ndarray,
    hi: np.ndarray,
    *,
    fps: float,
    max_speed: float,
    lam: float = 10.0,
    iters: int = 40,
    weight: np.ndarray | None = None,
) -> np.ndarray:
    """Constrained, velocity-limited 1-D camera path.

    Solves ``(W + lam * D'D) x = W target`` then alternates projection onto the
    box constraints and the ``|dx| <= max_speed/fps`` Lipschitz constraint.
    The final projection is the box, so the subject never leaves the margin.
    """
    target = np.asarray(target, dtype=float)
    lo = np.asarray(lo, dtype=float)
    hi = np.asarray(hi, dtype=float)
    n = len(target)
    if n == 0:
        return target.copy()
    if n == 1:
        return np.clip(target, lo, hi)

    w = np.ones(n) if weight is None else np.asarray(weight, dtype=float)
    diag = w.copy()
    diag[0] += lam
    diag[-1] += lam
    diag[1:-1] += 2.0 * lam
    off = np.full(n - 1, -lam, dtype=float)

    x = _thomas(off, diag, off, w * target)

    step = (max_speed / fps) if max_speed > 0 else math.inf
    for _ in range(max(1, iters)):
        if math.isfinite(step):
            x[1:] = np.minimum(x[1:], x[:-1] + step)
            x[1:] = np.maximum(x[1:], x[:-1] - step)
            x[:-1] = np.minimum(x[:-1], x[1:] + step)
            x[:-1] = np.maximum(x[:-1], x[1:] - step)
        x = np.clip(x, lo, hi)
    return x


def _compress(times: np.ndarray, values: np.ndarray, eps: float) -> list[tuple[float, float]]:
    """Drop points that lie within ``eps`` of the segment joining neighbours."""
    points = [(float(times[i]), float(values[i])) for i in range(len(times))]
    if len(points) <= 2:
        return points
    out = [points[0]]
    for index in range(1, len(points) - 1):
        t0, x0 = out[-1]
        t1, x1 = points[index]
        t2, x2 = points[index + 1]
        if t2 > t0:
            line_x = x0 + (x2 - x0) * (t1 - t0) / (t2 - t0)
        else:
            line_x = x0
        if abs(line_x - x1) > eps:
            out.append(points[index])
    out.append(points[-1])
    return out


def _solve_segment(
    times: np.ndarray,
    face: np.ndarray,
    crop_width: int,
    source_width: int,
    *,
    margin: float,
    lam: float,
    max_speed: float,
    dense_fps: float,
    iters: int,
    dead: float = 0.0,
    weight: np.ndarray | None = None,
) -> np.ndarray:
    max_x = float(source_width - crop_width)
    target = np.clip(face - crop_width / 2.0, 0.0, max_x)
    clear = margin * crop_width
    lo = np.maximum(face - crop_width + clear, 0.0)
    hi = np.minimum(face - clear, max_x)
    empty = lo > hi
    if np.any(empty):
        # Margin wider than the crop: fall back to centring on those frames.
        lo[empty] = target[empty]
        hi[empty] = target[empty]
    x = plan_crop_x(
        target,
        lo,
        hi,
        fps=dense_fps,
        max_speed=max_speed,
        lam=lam,
        iters=iters,
        weight=weight,
    )
    if dead > 0:
        # Hold band in offset space: while the face is within `dead` px of the
        # current crop centre there is no force at all, so the crop stays put.
        # Only when the face pushes past the band does the target pull it back
        # to the band edge. Solved iteratively (the band depends on the path).
        for _ in range(3):
            error = target - x
            adjust = np.sign(error) * np.maximum(0.0, np.abs(error) - dead)
            x = plan_crop_x(
                x + adjust,
                lo,
                hi,
                fps=dense_fps,
                max_speed=max_speed,
                lam=lam,
                iters=iters,
                weight=weight,
            )
    return x


def build_crop_plan(
    rows: list[tuple[float, float, float | None]],
    crop_width: int,
    source_width: int,
    *,
    profile: dict | None = None,
    params: dict | None = None,
    preset: str = "auto",
    margin: float | None = None,
    smoothness: float | None = None,
    hold: float | None = None,
    max_speed: float | None = None,
    dense_fps: float = 15.0,
    iters: int = 40,
    cuts: list[float] | tuple[float, ...] = (),
    eps: float = 0.6,
    lam: float | None = None,
) -> dict:
    """Build dense, continuous crop keyframes from face samples.

    With ``preset="auto"`` the planner measures the track and chooses the
    margin, smoothing and speed limit itself. Pass ``params`` (from
    ``resolve_params``) to reuse an already-resolved decision.
    """
    if crop_width <= 0 or crop_width >= source_width:
        raise SystemExit("crop width must be between 0 and the source width")

    src_times = np.array([row[0] for row in rows], dtype=float)
    src_face = np.array([row[1] for row in rows], dtype=float)
    duration = float(src_times[-1] - src_times[0])
    if duration <= 0:
        raise SystemExit("Samples must span a positive duration")

    dense_fps = max(1.0, float(dense_fps))
    n = max(2, int(round(duration * dense_fps)) + 1)
    times = src_times[0] + np.linspace(0.0, duration, n)
    face = np.interp(times, src_times, src_face)

    if profile is None:
        profile = profile_track(rows, crop_width, dense_fps)
    if params is None:
        params = resolve_params(
            profile,
            crop_width,
            preset=preset,
            margin=margin,
            smoothness=smoothness,
            hold=hold,
            max_speed=max_speed,
            lam=lam,
            dense_fps=dense_fps,
        )
    max_x = float(source_width - crop_width)

    # Split at cuts (clip-relative seconds) so the crop never pans across one.
    boundaries = [0]
    for cut in sorted(cuts):
        index = int(np.searchsorted(times, cut))
        if 0 < index < n - 1 and index != boundaries[-1]:
            boundaries.append(index)
    boundaries.append(n - 1)
    segments = list(zip(boundaries, boundaries[1:]))

    path = np.empty(n, dtype=float)
    if params.get("static"):
        # Locked-off shot: one crop per shot, chosen from the median position.
        for start, end in segments:
            if end <= start:
                continue
            centred = float(np.median(face[start:end + 1])) - crop_width / 2.0
            value = min(max(round(centred / 2.0) * 2.0, 0.0), max_x)
            path[start:end + 1] = value
    else:
        for start, end in segments:
            if end <= start:
                continue
            seg = slice(start, end + 1)
            path[seg] = _solve_segment(
                times[seg],
                face[seg],
                crop_width,
                source_width,
                margin=params["margin"],
                lam=params["lam"],
                max_speed=params["max_speed"],
                dense_fps=dense_fps,
                iters=iters,
                dead=params.get("hold", 0.0) * crop_width,
            )
        # Even offsets keep 4:2:0 chroma aligned and avoid sub-pixel shimmer.
        path = np.round(path / 2.0) * 2.0
        path = np.clip(path, 0.0, max_x)

    compressed = _compress(times, path, eps)
    keyframes = [
        {"t": round(t - src_times[0], 3), "x": round(x, 1)} for t, x in compressed
    ]
    if len(keyframes) < 2:
        keyframes = [
            {"t": 0.0, "x": keyframes[0]["x"]},
            {"t": round(duration, 3), "x": keyframes[-1]["x"]},
        ]
    return {"keyframes": keyframes, "easing": "linear"}


def build_crop_plan_legacy(
    rows: list[tuple[float, float, float | None]], args: argparse.Namespace
) -> dict:
    """The original smoothing / dead-zone / speed-limit planner."""
    max_x = max(0, args.source_width - args.crop_width)
    desired = []
    for _, face_x, _ in rows:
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
    for (t, _, _), x in zip(rows, output_x):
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

    return {
        "keyframes": keyframes,
        "easing": args.easing,
        "_path": output_x,
        "_max_x": max_x,
    }


def format_profile(profile: dict, params: dict) -> str:
    return (
        f"Motion: {params['kind']} "
        f"(p95 {profile['speed_p95_frac']:.2f} crop/s, "
        f"travel {profile['travel_frac']:.2f} crop, "
        f"face {profile['face_width']:.0f}px {profile['width_source']})\n"
        f"Plan: margin {params['margin']:.3f}, hold {params['hold']:.3f}, "
        f"smoothness {params['tau']:.2f}s (lambda {params['lam']:.1f}), "
        f"vmax {params['max_speed_frac']:.2f} crop/s"
        + (", static lock" if params.get("static") else "")
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build smooth EDL crop keyframes from face-position samples."
    )
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--crop-width", type=int, default=405)
    parser.add_argument("--source-width", type=int, default=1280)
    parser.add_argument(
        "--planner",
        choices=["qp", "legacy"],
        default="qp",
        help="qp = constrained, velocity-limited path (default); "
        "legacy = moving average + dead zone.",
    )
    parser.add_argument(
        "--preset",
        choices=["auto", "talking-head", "lecture", "dynamic", "static"],
        default="auto",
        help="Parameter preset for the qp planner (default: auto, measured from the track).",
    )
    parser.add_argument(
        "--margin",
        type=float,
        default=None,
        help="[qp] Fraction of crop width kept clear around the face (default: auto).",
    )
    parser.add_argument(
        "--smoothness",
        type=float,
        default=None,
        help="[qp] Smoothing time constant in seconds (default: auto).",
    )
    parser.add_argument(
        "--hold",
        type=float,
        default=None,
        help="[qp] Hold band as a fraction of crop width; the crop does not "
        "move while the face stays inside it (default: auto, 0.08).",
    )
    parser.add_argument(
        "--max-speed",
        type=float,
        default=None,
        help="[qp/legacy] Maximum crop speed in source px/s. Default: qp auto, legacy 120.",
    )
    parser.add_argument(
        "--smoothing",
        type=int,
        default=5,
        help="[legacy] Moving-average window in samples (1 disables smoothing).",
    )
    parser.add_argument(
        "--dead-zone",
        type=float,
        default=0.03,
        help="[legacy] Hold the crop until the face moves more than this fraction of source width.",
    )
    parser.add_argument(
        "--min-step",
        type=float,
        default=2.0,
        help="[legacy] Only emit a new keyframe when x changes by more than this many pixels.",
    )
    parser.add_argument(
        "--min-interval",
        type=float,
        default=0.25,
        help="[legacy] Minimum seconds between emitted keyframes.",
    )
    parser.add_argument(
        "--easing",
        choices=["smoothstep", "linear"],
        default="smoothstep",
        help="[legacy] Keyframe easing.",
    )
    parser.add_argument(
        "--lam",
        type=float,
        default=None,
        help="[qp] Advanced: override the smoothing weight directly.",
    )
    parser.add_argument(
        "--dense-fps",
        type=float,
        default=15.0,
        help="[qp] Keyframes per second in the output path.",
    )
    parser.add_argument(
        "--iters",
        type=int,
        default=40,
        help="[qp] Projection iterations.",
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    rows = parse_csv(args.csv)

    if args.planner == "qp":
        profile = profile_track(rows, args.crop_width, args.dense_fps)
        params = resolve_params(
            profile,
            args.crop_width,
            preset=args.preset,
            margin=args.margin,
            smoothness=args.smoothness,
            hold=args.hold,
            max_speed=args.max_speed,
            lam=args.lam,
            dense_fps=args.dense_fps,
        )
        crop = build_crop_plan(
            rows,
            args.crop_width,
            args.source_width,
            profile=profile,
            params=params,
            dense_fps=args.dense_fps,
            iters=args.iters,
        )
        print(f"Samples: {len(rows)}")
        print(format_profile(profile, params))
        print(f"Keyframes: {len(crop['keyframes'])} (linear, {args.dense_fps:g} fps grid)")
        xs = [kf["x"] for kf in crop["keyframes"]]
        print(f"Crop x range: {min(xs):.0f}…{max(xs):.0f} px")
    else:
        if args.max_speed is None:
            args.max_speed = 120.0
        crop = build_crop_plan_legacy(rows, args)
        output_x = crop.pop("_path")
        max_x = crop.pop("_max_x")
        speeds = [
            abs(output_x[i] - output_x[i - 1]) / max(rows[i][0] - rows[i - 1][0], 0.001)
            for i in range(1, len(rows))
        ]
        print(f"Samples: {len(rows)}")
        print(f"Keyframes: {len(crop['keyframes'])}")
        print(f"Crop x range: {min(output_x):.0f}…{max(output_x):.0f} px "
              f"(max {max_x} px)")
        print(f"Peak requested speed: {max(speeds) if speeds else 0:.1f} px/s")
        if args.max_speed > 0 and speeds and max(speeds) > args.max_speed * 1.05:
            print(
                "NOTE: smoothing/rate limiting reduced the peak. Check the crop "
                "frames before rendering."
            )

    payload = {"crop": crop}
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)
    print("Paste the `crop` object into the matching video_parts[] entry.")


if __name__ == "__main__":
    main()
