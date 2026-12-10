#!/usr/bin/env python3
"""Track the speaker's face and rebuild an EDL's crop keyframes.

Pipeline
--------
1. Decode each ``video_parts[]`` interval at a low resolution (``--detect-width``)
   and a sparse frame rate (``--sample-fps``). Full 4K is never decoded for
   detection; coordinates are mapped back to source pixels.
2. Detect faces with OpenCV **YuNet** (``face_detection_yunet_2023mar.onnx``,
   ~230 KB, CPU, ~5-12 ms/frame at 1280 px). No GPU, no neural-editing suite.
3. Associate detections across frames (greedy IoU + centre distance) into
   stable track IDs and pick the subject: the track with the most hits, or the
   one closest to ``--prefer-x``.
4. Flag hard camera cuts from frame-to-frame difference so the crop never pans
   across a cut.
5. Hand the ``(t, face_center_x)`` samples to the constrained planner in
   ``make_crop_track.py`` and write dense, velocity-limited keyframes back into
   the EDL.

Usage
-----
    python3 scripts/track_faces.py \
        --edl workspace/projects/ep6-why-jesus-died/shorts/03_bog_ima_muskuli/03_bog_ima_muskuli.edl.json \
        --out-edl .../03_bog_ima_muskuli.tracked.edl.json \
        --debug-dir workspace/tmp/ep6/tracks

Requirements: ``pip install opencv-python-headless numpy`` (numpy is also
needed by the qp planner). The YuNet model is downloaded on first run into
``scripts/models/`` (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from make_crop_track import (  # noqa: E402
    build_crop_plan,
    format_profile,
    parse_time,
    profile_track,
    resolve_params,
)

MODEL_URL = (
    "https://huggingface.co/opencv/face_detection_yunet/resolve/main/"
    "face_detection_yunet_2023mar.onnx"
)
DEFAULT_MODEL = HERE / "models" / "face_detection_yunet_2023mar.onnx"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def probe(path: Path) -> dict:
    command = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate:format=duration",
        "-of", "json", str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"ffprobe failed for {path}:\n{result.stderr}")
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    rate = stream.get("r_frame_rate", "30/1")
    try:
        num, den = rate.split("/")
        fps = float(num) / float(den)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": fps,
        "duration": float(data.get("format", {}).get("duration", 0.0) or 0.0),
    }


def ensure_model(path: Path) -> Path:
    if path.exists() and path.stat().st_size > 10_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading YuNet model -> {path}")
    tmp = path.with_suffix(path.suffix + ".part")
    urllib.request.urlretrieve(MODEL_URL, tmp)
    if tmp.stat().st_size < 10_000:
        tmp.unlink(missing_ok=True)
        raise SystemExit("Model download failed (got a placeholder, not the ONNX weights)")
    tmp.replace(path)
    return path


def scaled_size(src_w: int, src_h: int, width: int) -> tuple[int, int]:
    height = max(2, int(round(src_h * width / src_w)))
    if height % 2:
        height += 1
    return width, height


def iter_frames(video: Path, start: float, end: float, width: int, height: int, fps: float):
    """Yield ``(t_relative, bgr_frame)`` decoded at a reduced size."""
    duration = max(end - start, 0.05)
    command = [
        "ffmpeg", "-v", "error", "-nostdin",
        "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(video),
        "-vf", f"fps={fps:g},scale={width}:{height}:flags=bilinear",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_bytes = width * height * 3
    t = 0.0
    try:
        while True:
            buffer = proc.stdout.read(frame_bytes)
            if len(buffer) < frame_bytes:
                break
            frame = np.frombuffer(buffer, dtype=np.uint8).reshape(height, width, 3)
            yield t, frame
            t += 1.0 / fps
    finally:
        proc.stdout.close()
        proc.wait()


def iou(a, b) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1 = max(ax, bx)
    y1 = max(ay, by)
    x2 = min(ax + aw, bx + bw)
    y2 = min(ay + ah, by + bh)
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


@dataclass
class Track:
    track_id: int
    box: tuple[float, float, float, float]
    samples: list[tuple[float, float, float]] = field(default_factory=list)  # (t, cx, area)
    hits: int = 0
    last_t: float = -1e9

    def update(self, box, t: float, scale_x: float = 1.0) -> None:
        self.box = box
        self.hits += 1
        self.last_t = t
        x, y, w, h = box
        # Samples are stored in *source* pixels so the planner and --prefer-x
        # operate in the same coordinate system as the EDL crop.
        self.samples.append((t, (x + w / 2.0) * scale_x, float(w) * scale_x))

    @property
    def median_cx(self) -> float:
        return float(np.median([s[1] for s in self.samples])) if self.samples else 0.0

    @property
    def median_width(self) -> float:
        return float(np.median([s[2] for s in self.samples])) if self.samples else 0.0


def track_segment(
    video: Path,
    start: float,
    end: float,
    *,
    model: Path,
    detect_width: int,
    sample_fps: float,
    src_w: int,
    src_h: int,
    score_thresh: float,
    nms_thresh: float,
    debug: bool,
):
    width, height = scaled_size(src_w, src_h, detect_width)
    detector = cv2.FaceDetectorYN.create(
        str(model), "", (width, height), score_thresh, nms_thresh, 5000
    )
    scale_x = src_w / width
    scale_y = src_h / height

    tracks: list[Track] = []
    next_id = 0
    diffs: list[float] = []
    prev_gray = None
    debug_frames: list[tuple[float, np.ndarray, list]] = []
    next_debug_t = 0.0

    for t, frame in iter_frames(video, start, end, width, height, sample_fps):
        _, faces = detector.detect(frame)
        detections = []
        if faces is not None:
            for face in faces:
                x, y, w, h = (float(v) for v in face[:4])
                detections.append((x, y, w, h))

        # --- camera cut signal ---------------------------------------------
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (160, 90), interpolation=cv2.INTER_AREA)
        if prev_gray is not None:
            diffs.append(float(np.mean(np.abs(small.astype(np.float32) - prev_gray))))
        prev_gray = small.astype(np.float32)

        # --- association ---------------------------------------------------
        active = [tr for tr in tracks if t - tr.last_t <= 1.2]
        pairs = []
        for tr in active:
            tx, ty, tw, th = tr.box
            tcx = tx + tw / 2.0
            for index, det in enumerate(detections):
                dx, dy, dw, dh = det
                dcx = dx + dw / 2.0
                overlap = iou(tr.box, det)
                dist = abs(dcx - tcx) / (0.5 * (tw + dw) + 1e-6)
                if overlap > 0.02 or dist < 2.0:
                    pairs.append((overlap - 0.25 * dist, tr, index))
        pairs.sort(key=lambda item: item[0], reverse=True)

        used_tracks: set[int] = set()
        used_faces: set[int] = set()
        for _, tr, index in pairs:
            if id(tr) in used_tracks or index in used_faces:
                continue
            tr.update(detections[index], t, scale_x)
            used_tracks.add(id(tr))
            used_faces.add(index)
        for index, det in enumerate(detections):
            if index in used_faces:
                continue
            track = Track(next_id, det)
            next_id += 1
            track.update(det, t, scale_x)
            tracks.append(track)

        if debug and t >= next_debug_t:
            debug_frames.append((t, frame.copy(), detections, [tr for tr in active]))
            next_debug_t += 1.0

    cuts: list[float] = []
    if len(diffs) >= 3:
        baseline = float(np.median(diffs))
        threshold = max(15.0, baseline * 4.0)
        for index, diff in enumerate(diffs):
            if diff > threshold:
                cuts.append(round((index + 1) / sample_fps, 3))

    return {
        "tracks": tracks,
        "cuts": cuts,
        "diffs": diffs,
        "debug_frames": debug_frames,
        "scale_x": scale_x,
        "scale_y": scale_y,
        "detect_size": (width, height),
        "duration": end - start,
    }


def choose_subject(
    tracks: list[Track],
    prefer_x: float | None,
    duration: float,
    tolerance: float = 500.0,
) -> tuple[Track | None, str]:
    if not tracks:
        return None, "no faces detected"
    max_hits = max(tr.hits for tr in tracks)
    min_hits = max(3, int(0.15 * max_hits), int(duration))  # ~1 hit/s
    candidates = [tr for tr in tracks if tr.hits >= min_hits] or [tr for tr in tracks if tr.hits == max_hits]

    if prefer_x is not None:
        strong = [tr for tr in candidates if tr.hits >= 0.4 * max_hits] or candidates
        best = min(strong, key=lambda tr: abs(tr.median_cx - prefer_x))
        if abs(best.median_cx - prefer_x) <= tolerance:
            return best, f"closest to anchor ({best.median_cx:.0f}px)"

    best = max(candidates, key=lambda tr: (tr.hits, tr.median_width))
    return best, f"most hits ({best.hits})"


def build_rows(
    track: Track, duration: float, sample_fps: float
) -> tuple[list[tuple[float, float, float]], float]:
    times = np.array([s[0] for s in track.samples], dtype=float)
    centres = np.array([s[1] for s in track.samples], dtype=float)
    widths = np.array([s[2] for s in track.samples], dtype=float)
    n = max(2, int(round(duration * sample_fps)) + 1)
    grid = np.linspace(0.0, duration, n)
    values = np.interp(grid, times, centres)
    face_w = np.interp(grid, times, widths)
    longest_gap = float(np.max(np.diff(times))) if len(times) > 1 else duration
    return [(float(t), float(x), float(w)) for t, x, w in zip(grid, values, face_w)], longest_gap


def write_debug_sheet(
    path: Path,
    frames: list,
    crop_width: int,
    crop_x_at,
    scale_x: float,
) -> None:
    if not frames:
        return
    tiles = []
    for t, frame, detections, _tracks in frames:
        tile = frame.copy()
        crop_x = crop_x_at(t)
        left = int(round(crop_x / scale_x))
        right = int(round((crop_x + crop_width) / scale_x))
        cv2.rectangle(tile, (left, 0), (right, tile.shape[0] - 1), (0, 220, 255), 2)
        for det in detections:
            x, y, w, h = (int(round(v)) for v in det)
            cv2.rectangle(tile, (x, y), (x + w, y + h), (0, 255, 0), 1)
        cv2.putText(tile, f"t={t:5.1f}s x={crop_x:6.0f}", (8, 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        tiles.append(tile)
    cols = 4
    rows = math.ceil(len(tiles) / cols)
    th, tw = tiles[0].shape[:2]
    canvas = np.zeros((rows * th, cols * tw, 3), dtype=np.uint8)
    for index, tile in enumerate(tiles):
        r, c = divmod(index, cols)
        canvas[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = tile
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 88])


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Track faces and rebuild EDL crop keyframes.")
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument("--out-edl", type=Path, help="Where to write the tracked EDL.")
    parser.add_argument("--inplace", action="store_true", help="Rewrite the input EDL.")
    parser.add_argument("--video", type=Path, help="Override the EDL source path.")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--detect-width", type=int, default=1280)
    parser.add_argument("--sample-fps", type=float, default=8.0)
    parser.add_argument("--score", type=float, default=0.6)
    parser.add_argument("--nms", type=float, default=0.3)
    parser.add_argument("--prefer-x", type=float, help="Anchor the subject near this source x.")
    parser.add_argument("--anchor", choices=["existing", "dominant"], default="existing",
                        help="Pick the subject near the EDL's existing crop (default) "
                        "or by most detections (dominant).")
    parser.add_argument("--parts", help="Comma-separated labels to process (default: all).")
    parser.add_argument("--csv-dir", type=Path, help="Where to write per-part face CSVs.")
    parser.add_argument("--debug-dir", type=Path, help="Write annotated contact sheets here.")
    parser.add_argument("--preset", choices=["auto", "talking-head", "lecture", "dynamic", "static"],
                        default="auto", help="Planner preset (default: auto, measured from the footage).")
    parser.add_argument("--margin", type=float, default=None,
                        help="Override the auto face margin (fraction of crop width).")
    parser.add_argument("--smoothness", type=float, default=None,
                        help="Override the auto smoothing time constant, seconds.")
    parser.add_argument("--hold", type=float, default=None,
                        help="Override the hold band (fraction of crop width).")
    parser.add_argument("--lam", type=float, default=None,
                        help="Advanced: override the smoothing weight directly.")
    parser.add_argument("--max-speed", type=float, default=0.0,
                        help="Override max crop speed in source px/s (0 = auto).")
    parser.add_argument("--dense-fps", type=float, default=15.0)
    args = parser.parse_args()

    edl_path = args.edl.resolve()
    if not edl_path.exists():
        raise SystemExit(f"EDL not found: {edl_path}")
    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    root = edl_path.parent

    video = args.video or Path(edl.get("source", ""))
    if not video.is_absolute():
        video = (root / video).resolve()
    if not video.exists():
        raise SystemExit(f"Source not found: {video}")

    info = probe(video)
    model = ensure_model(args.model)

    default_crop_w = int(round(info["height"] * 9 / 16))
    default_crop_h = int(info["height"])

    csv_dir = args.csv_dir or (root / "tracks")
    csv_dir.mkdir(parents=True, exist_ok=True)

    wanted = {label.strip() for label in args.parts.split(",")} if args.parts else None

    print(f"Source: {video} ({info['width']}x{info['height']} @ {info['fps']:.2f} fps)")
    print(f"Detect: {args.detect_width}px @ {args.sample_fps:g} fps, planner qp "
          f"(preset {args.preset})")
    print()

    changed = 0
    for index, part in enumerate(edl.get("video_parts", []), 1):
        label = part.get("label", f"part{index}")
        if wanted and label not in wanted:
            continue
        start = parse_time(part["in"])
        end = parse_time(part["out"])
        crop = part.get("crop") or {}
        crop_w = int(crop.get("width") or default_crop_w)
        crop_w = int(round(crop_w / 2)) * 2  # keep 4:2:0 chroma aligned
        crop_h = int(crop.get("height") or default_crop_h)

        result = track_segment(
            video, start, end,
            model=model,
            detect_width=args.detect_width,
            sample_fps=args.sample_fps,
            src_w=info["width"],
            src_h=info["height"],
            score_thresh=args.score,
            nms_thresh=args.nms,
            debug=args.debug_dir is not None,
        )

        prefer_x = args.prefer_x
        if prefer_x is None and args.anchor == "existing":
            existing_x = crop.get("x")
            if existing_x is not None:
                prefer_x = float(existing_x) + crop_w / 2.0
        tolerance = max(80.0, 0.35 * info["width"])
        subject, reason = choose_subject(
            result["tracks"], prefer_x, result["duration"], tolerance=tolerance
        )
        if subject is None or subject.hits < 3:
            print(f"{label:10s} {end - start:6.2f}s  SKIP — {reason}")
            continue

        rows, longest_gap = build_rows(subject, result["duration"], args.sample_fps)
        csv_path = csv_dir / f"{label}.csv"
        with csv_path.open("w", encoding="utf-8") as handle:
            handle.write("t,face_center_x,face_width\n")
            for t, x, w in rows:
                handle.write(f"{t:.4f},{x:.2f},{w:.1f}\n")

        profile = profile_track(rows, crop_w, args.dense_fps)
        params = resolve_params(
            profile,
            crop_w,
            preset=args.preset,
            margin=args.margin,
            smoothness=args.smoothness,
            hold=args.hold,
            max_speed=(args.max_speed or None),
            lam=args.lam,
            dense_fps=args.dense_fps,
        )
        plan = build_crop_plan(
            rows,
            crop_w,
            info["width"],
            profile=profile,
            params=params,
            dense_fps=args.dense_fps,
            cuts=result["cuts"],
        )

        new_crop = {"width": crop_w, "height": crop_h, "y": int(crop.get("y", 0))}
        new_crop.update(plan)
        part["crop"] = new_crop

        xs = [kf["x"] for kf in plan["keyframes"]]
        faces = [r[1] for r in rows]
        print(
            f"{label:10s} {end - start:6.2f}s  hits {subject.hits:3d}/{len(rows):3d}  "
            f"[{reason}]  "
            f"face x {min(faces):5.0f}…{max(faces):5.0f}  "
            f"crop x {min(xs):5.0f}…{max(xs):5.0f}  "
            f"gaps≤{longest_gap:4.2f}s  cuts {result['cuts'] or '—'}"
        )
        print("           " + format_profile(profile, params).replace("\n", "\n           "))

        if args.debug_dir:
            def crop_x_at(t: float, plan=plan) -> float:
                keys = plan["keyframes"]
                if t <= keys[0]["t"]:
                    return keys[0]["x"]
                for a, b in zip(keys, keys[1:]):
                    if t <= b["t"]:
                        span = max(b["t"] - a["t"], 1e-6)
                        u = (t - a["t"]) / span
                        return a["x"] + (b["x"] - a["x"]) * u
                return keys[-1]["x"]

            write_debug_sheet(
                args.debug_dir / f"sheet_{label}.jpg",
                result["debug_frames"],
                crop_w,
                crop_x_at,
                result["scale_x"],
            )

        changed += 1

    if not changed:
        raise SystemExit("No parts updated.")

    out_edl = edl_path if args.inplace else (args.out_edl or edl_path.with_name(
        edl_path.name.replace(".edl.json", ".tracked.edl.json")
    ))
    if not args.inplace:
        output = edl.get("output")
        if output:
            path = Path(output)
            edl["output"] = str(path.with_name(f"{path.stem}.tracked{path.suffix}"))
    out_edl.write_text(json.dumps(edl, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print()
    print(f"Wrote {out_edl}")
    print(f"Face CSVs: {csv_dir}")
    if args.debug_dir:
        print(f"Debug sheets: {args.debug_dir}")
    print("Next: python3 scripts/build_vertical_master.py --edl " + str(out_edl))


if __name__ == "__main__":
    main()
