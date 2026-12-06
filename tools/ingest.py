#!/usr/bin/env python3
"""Privacy-first image ingestion & EXIF/GPS scrubber for Industrial-OCR-Hell.

Usage:
    python tools/ingest.py --input data/raw_drop --output-dir data --prefix hell
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.schema import AnnotationRecord, load_annotations, save_annotations

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(manifest_path: Path) -> dict[str, dict[str, Any]]:
    if not manifest_path.exists():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def save_manifest(manifest_path: Path, manifest: dict[str, dict[str, Any]]) -> None:
    tmp_path = manifest_path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_path, manifest_path)


def next_sequence_number(
    existing_ids: set[str], images_dir: Path, prefix: str
) -> int:
    """Find next available integer index for `<prefix>_XXXX`."""
    pattern = re.compile(rf"^{re.escape(prefix)}_(\d+)$")
    max_num = 0
    for rec_id in existing_ids:
        m = pattern.match(rec_id)
        if m:
            max_num = max(max_num, int(m.group(1)))
    if images_dir.exists():
        for img_file in images_dir.iterdir():
            if img_file.is_file():
                m = pattern.match(img_file.stem)
                if m:
                    max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def scrub_and_standardize_image(
    src_path: Path,
    dst_path: Path,
    max_side: int = 1600,
    jpeg_quality: int = 88,
) -> tuple[int, int]:
    """Auto-orient via EXIF, resize to max_side, copy raw RGB pixels to strip 100% metadata."""
    with Image.open(src_path) as raw_img:
        oriented = ImageOps.exif_transpose(raw_img)
        rgb = oriented.convert("RGB")
        width, height = rgb.size
        longest = max(width, height)
        if longest > max_side:
            scale = max_side / float(longest)
            new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
            rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)

        # Construct a fresh pixel buffer with zero info/EXIF/GPS/ICC/XMP dictionaries
        clean = Image.frombytes("RGB", rgb.size, rgb.tobytes())
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        clean.save(
            dst_path,
            format="JPEG",
            quality=jpeg_quality,
            optimize=True,
        )
        return clean.size


def ingest_directory(
    input_dir: Path | str,
    output_dir: Path | str,
    prefix: str = "hell",
    max_side: int = 1600,
    jpeg_quality: int = 88,
) -> dict[str, Any]:
    """Idempotently scrub images from input_dir into output_dir/images and update annotations.jsonl."""
    in_dir = Path(input_dir)
    out_dir = Path(output_dir)
    images_dir = out_dir / "images"
    annotations_path = out_dir / "annotations.jsonl"
    manifest_path = out_dir / ".ingest_manifest.json"

    if not in_dir.exists():
        raise FileNotFoundError(f"Input directory does not exist: {in_dir}")

    images_dir.mkdir(parents=True, exist_ok=True)

    annotations = load_annotations(annotations_path, strict=False)
    ann_by_id: dict[str, AnnotationRecord] = {a.id: a for a in annotations}
    manifest = load_manifest(manifest_path)

    candidates = sorted(
        [
            p
            for p in in_dir.iterdir()
            if p.is_file()
            and not p.name.startswith(".")
            and p.suffix.lower() in SUPPORTED_EXTENSIONS
        ],
        key=lambda p: p.name.lower(),
    )

    ingested_ids: list[str] = []
    skipped_files: list[str] = []
    seq = next_sequence_number(set(ann_by_id.keys()), images_dir, prefix=prefix)

    annotations_modified = False

    for src_file in candidates:
        digest = sha256_file(src_file)
        existing_entry = manifest.get(digest)
        if existing_entry:
            rec_id = str(existing_entry.get("id", ""))
            rel_img_path = str(existing_entry.get("image_path", f"images/{rec_id}.jpg"))
            dst_img_path = out_dir / rel_img_path
            if rec_id and dst_img_path.exists() and rec_id in ann_by_id:
                skipped_files.append(src_file.name)
                continue
            # If the manifest knew this SHA-256, reuse its assigned ID for deterministic recovery
            if not rec_id:
                rec_id = f"{prefix}_{seq:04d}"
                seq += 1
        else:
            rec_id = f"{prefix}_{seq:04d}"
            seq += 1

        rel_img_path = f"images/{rec_id}.jpg"
        dst_img_path = out_dir / rel_img_path
        width, height = scrub_and_standardize_image(
            src_path=src_file,
            dst_path=dst_img_path,
            max_side=max_side,
            jpeg_quality=jpeg_quality,
        )

        if rec_id not in ann_by_id:
            skeleton = AnnotationRecord(
                id=rec_id,
                image_path=rel_img_path,
                category="other",
                hell_tags=[],
                difficulty=3,
                scene_note="",
                fields=[],
                raw_text="",
                labeled=False,
            )
            annotations.append(skeleton)
            ann_by_id[rec_id] = skeleton
            annotations_modified = True

        manifest[digest] = {
            "id": rec_id,
            "image_path": rel_img_path,
            "source_name": src_file.name,
            "width": width,
            "height": height,
        }
        ingested_ids.append(rec_id)

    if annotations_modified or not annotations_path.exists():
        save_annotations(annotations_path, annotations)
    save_manifest(manifest_path, manifest)

    return {
        "candidates_found": len(candidates),
        "ingested_count": len(ingested_ids),
        "skipped_count": len(skipped_files),
        "ingested_ids": ingested_ids,
        "skipped_files": skipped_files,
        "total_annotations": len(annotations),
        "annotations_path": str(annotations_path),
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Scrub EXIF/GPS metadata from raw photos and ingest into Industrial-OCR-Hell."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Input directory containing raw phone/camera images (e.g., data/raw_drop).",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        help="Target dataset directory containing images/ and annotations.jsonl (e.g., data).",
    )
    parser.add_argument(
        "--prefix",
        default="hell",
        help="Filename and ID prefix (default: hell -> hell_0001.jpg).",
    )
    parser.add_argument(
        "--max-side",
        type=int,
        default=1600,
        help="Maximum width/height in pixels after resizing (default: 1600).",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=88,
        help="JPEG re-encoding quality 1-95 (default: 88).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    summary = ingest_directory(
        input_dir=args.input,
        output_dir=args.output_dir,
        prefix=args.prefix,
        max_side=args.max_side,
        jpeg_quality=args.quality,
    )
    print(
        f"[ingest] Scanned {summary['candidates_found']} image(s) | "
        f"Newly ingested: {summary['ingested_count']} | "
        f"Skipped (idempotent): {summary['skipped_count']} | "
        f"Total records in {summary['annotations_path']}: {summary['total_annotations']}"
    )
    if summary["ingested_ids"]:
        print(f"[ingest] New IDs: {', '.join(summary['ingested_ids'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
