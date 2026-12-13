#!/usr/bin/env python3
"""Scaffold a new Short project folder.

Creates:

    renders/<slug>/
    ├── <slug>.edl.json       # copy of examples/edl.example.json with paths filled
    └── README.md             # copy of templates/short_README.md

Example:
    python3 scripts/new_short.py \
        --slug my-short \
        --title "My short title" \
        --source source.mp4 \
        --srt episode.srt
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def main() -> None:
    pipeline_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Scaffold a Short project.")
    parser.add_argument("--slug", required=True, help="Folder/output slug")
    parser.add_argument("--title", default="Untitled short")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--srt", type=Path)
    parser.add_argument("--out-root", type=Path, default=Path("renders"))
    args = parser.parse_args()

    source = args.source.resolve()
    if not source.exists():
        raise SystemExit(f"Source not found: {source}")
    out_dir = (Path.cwd() / args.out_root / args.slug).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    example_path = pipeline_root / "examples" / "edl.example.json"
    edl = json.loads(example_path.read_text(encoding="utf-8"))
    edl["source"] = os.path.relpath(source, out_dir)
    edl["output"] = f"{args.slug}.master_nosubs.mp4"
    for part in edl.get("video_parts", []):
        part["label"] = part.get("label", "part")
    edl_path = out_dir / f"{args.slug}.edl.json"
    edl_path.write_text(
        json.dumps(edl, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    template = (pipeline_root / "templates" / "short_README.md").read_text(
        encoding="utf-8"
    )
    srt_value = (
        os.path.relpath(args.srt.resolve(), out_dir) if args.srt else "episode.srt"
    )
    template = (
        template.replace("{{TITLE}}", args.title)
        .replace("{{SLUG}}", args.slug)
        .replace("{{SOURCE}}", os.path.relpath(source, out_dir))
        .replace("{{SRT}}", srt_value)
    )
    (out_dir / "README.md").write_text(template, encoding="utf-8")

    print(f"Created {out_dir}")
    print(f"  {edl_path.name}")
    print("  README.md")
    print("\nNext:")
    print(f"  1. Edit {edl_path}")
    print(
        "  2. Protect joins and set the edges with "
        "scripts/pad_cut_bounds.py"
    )
    print("  3. Verify the cut points with scripts/verify_cuts.py")
    print("  4. Build the master with scripts/build_vertical_master.py")
    print("  5. Build captions with scripts/build_caption_srt.py")


if __name__ == "__main__":
    main()
