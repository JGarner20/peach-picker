#!/usr/bin/env python3
"""
contact_sheet.py

Takes a folder of cropped peach screenshots (the output of
peach_bottom_extractor.py) and lays them out as grid "contact sheets" --
big image files you can flip through quickly instead of opening files
one by one. Each thumbnail is labeled with its filename so you can find
the original easily if you spot a good one.

If a log.csv from peach_bottom_extractor.py is present in the input
folder, images are ordered by dimple_score (high to low) when that
column has values -- otherwise by filename.

Usage:
    python3 contact_sheet.py --input /path/to/crops --output /path/to/sheets

Options:
    --input       Folder containing the cropped .jpg images (+ optional log.csv)
    --output      Folder to save contact sheet images into
    --cols        Thumbnails per row (default 6)
    --rows        Thumbnails per sheet, i.e. rows per sheet (default 6 -> 36/sheet)
    --thumb-size  Thumbnail width/height in pixels, square (default 220)
"""

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

LABEL_HEIGHT = 22
MARGIN = 6


def load_order(input_dir, filenames):
    """Order filenames by dimple_score from log.csv if present and populated."""
    csv_path = input_dir / "log.csv"
    if not csv_path.exists():
        return sorted(filenames)

    scores = {}
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            fname = row.get("filename")
            raw = row.get("dimple_score", "")
            if fname:
                try:
                    scores[fname] = float(raw)
                except (TypeError, ValueError):
                    scores[fname] = None

    have_scores = any(v is not None for v in scores.values())
    if not have_scores:
        return sorted(filenames)

    # Files with a real score first (high to low), unscored/missing ones after.
    def key(fname):
        v = scores.get(fname)
        return (0, -v) if v is not None else (1, fname)

    return sorted(filenames, key=key)


def make_thumb(path, size):
    img = cv2.imread(str(path))
    if img is None:
        return None
    h, w = img.shape[:2]
    scale = size / max(h, w)
    resized = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))))
    canvas = np.full((size, size, 3), 40, dtype=np.uint8)  # dark gray padding
    y_off = (size - resized.shape[0]) // 2
    x_off = (size - resized.shape[1]) // 2
    canvas[y_off:y_off + resized.shape[0], x_off:x_off + resized.shape[1]] = resized
    return canvas


def add_label(thumb, text, size):
    labeled = np.full((size + LABEL_HEIGHT, size, 3), 20, dtype=np.uint8)
    labeled[:size] = thumb
    # Truncate long filenames so they fit.
    max_chars = 28
    if len(text) > max_chars:
        text = text[:max_chars - 3] + "..."
    cv2.putText(
        labeled, text, (4, size + 16),
        cv2.FONT_HERSHEY_SIMPLEX, 0.4, (230, 230, 230), 1, cv2.LINE_AA
    )
    return labeled


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="Folder of cropped images (+ optional log.csv)")
    ap.add_argument("--output", required=True, help="Folder to save contact sheets into")
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--rows", type=int, default=6)
    ap.add_argument("--thumb-size", type=int, default=220)
    args = ap.parse_args()

    in_dir = Path(args.input)
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    images = [p for p in in_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    if not images:
        print(f"No images found in {in_dir}")
        return

    filenames = [p.name for p in images]
    ordered = load_order(in_dir, filenames)
    name_to_path = {p.name: p for p in images}

    per_sheet = args.cols * args.rows
    cell_w = args.thumb_size
    cell_h = args.thumb_size + LABEL_HEIGHT
    sheet_w = cell_w * args.cols + MARGIN * (args.cols + 1)
    sheet_h = cell_h * args.rows + MARGIN * (args.rows + 1)

    sheet_num = 0
    for start in range(0, len(ordered), per_sheet):
        batch = ordered[start:start + per_sheet]
        sheet = np.full((sheet_h, sheet_w, 3), 15, dtype=np.uint8)

        for i, fname in enumerate(batch):
            r, c = divmod(i, args.cols)
            thumb = make_thumb(name_to_path[fname], args.thumb_size)
            if thumb is None:
                continue
            labeled = add_label(thumb, fname, args.thumb_size)
            y = MARGIN + r * (cell_h + MARGIN)
            x = MARGIN + c * (cell_w + MARGIN)
            sheet[y:y + cell_h, x:x + cell_w] = labeled

        sheet_num += 1
        out_path = out_dir / f"contact_sheet_{sheet_num:03d}.jpg"
        cv2.imwrite(str(out_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
        print(f"Saved {out_path} ({len(batch)} thumbnails)")

    print(f"\nDone. {sheet_num} contact sheet(s) saved to {out_dir}")


if __name__ == "__main__":
    main()
