#!/usr/bin/env python3
"""
peach_bottom_extractor.py

Scans mp4 videos of a peach orchard, finds round peach-colored objects in
each sampled frame, and saves moderately-cropped screenshots of them.

What it does automatically (reliable):
  - Samples frames from each video (skips most frames to avoid saving
    near-duplicates while the camera pans).
  - Detects round, peach-colored blobs against foliage using color +
    shape (circularity) filtering.
  - Crops each detection with generous padding (not a tight crop).
  - Throws out blurry crops (motion blur while panning).
  - Saves everything into an output folder, with a CSV log of scores.

What it does NOT reliably do:
  - Confirm the crop is specifically showing the BOTTOM (blossom-end
    dimple) rather than the peach at some other angle. There's an
    optional --score-dimple heuristic that looks for a small dark
    circular indentation and adds a "dimple_score" column to the CSV,
    so you can sort results and review the top candidates first instead
    of the whole folder. It is a heuristic, not a classifier -- treat
    it as a way to prioritize your look-through, not ground truth.

Usage:
    python3 peach_bottom_extractor.py --input /path/to/videos --output /path/to/save

Options:
    --input          Folder containing .mp4 files (searched recursively)
    --output         Folder to save cropped screenshots + log.csv
    --sample-every   Sample 1 out of every N frames (default 15; lower = more frames)
    --pad            Crop padding as a fraction of detected object size (default 0.6)
    --min-radius     Minimum peach radius in pixels to consider (default 25)
    --max-radius     Maximum peach radius in pixels to consider (default 400)
    --blur-thresh    Minimum sharpness (Laplacian variance) to keep a crop (default 60)
    --score-dimple   Add a heuristic dimple-likelihood score to the CSV (slower)
"""

import argparse
import csv
import os
import sys
from pathlib import Path

import cv2
import numpy as np


def find_videos(input_dir):
    exts = {".mp4", ".mov", ".m4v"}
    return sorted(
        p for p in Path(input_dir).rglob("*")
        if p.suffix.lower() in exts
    )


def sharpness_score(gray_crop):
    """Higher = sharper. Laplacian variance is a standard blur proxy."""
    return cv2.Laplacian(gray_crop, cv2.CV_64F).var()


def detect_peaches(frame, min_radius, max_radius):
    """
    Find round, peach-colored blobs in a frame.
    Returns a list of (x, y, radius) in pixel coordinates.
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    # Peach skin covers a range from yellow-orange through red blush.
    # Two ranges to handle hue wraparound on the red side.
    lower1 = np.array([5, 60, 60])
    upper1 = np.array([30, 255, 255])
    lower2 = np.array([0, 60, 60])
    upper2 = np.array([5, 255, 255])
    mask = cv2.inRange(hsv, lower1, upper1) | cv2.inRange(hsv, lower2, upper2)

    # Clean up the mask: close small gaps, remove speckle noise.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    detections = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < np.pi * (min_radius ** 2) * 0.5:
            continue
        (x, y), radius = cv2.minEnclosingCircle(c)
        if not (min_radius <= radius <= max_radius):
            continue
        # Circularity check: reject long branches/leaves that slipped through.
        circle_area = np.pi * radius * radius
        if circle_area == 0:
            continue
        fill_ratio = area / circle_area
        if fill_ratio < 0.55:  # a real peach blob should fill most of its circle
            continue
        detections.append((int(x), int(y), int(radius)))
    return detections


def crop_with_padding(frame, x, y, radius, pad_frac):
    h, w = frame.shape[:2]
    pad = int(radius * pad_frac)
    r = radius + pad
    x1, y1 = max(0, x - r), max(0, y - r)
    x2, y2 = min(w, x + r), min(h, y + r)
    if x2 <= x1 or y2 <= y1:
        return None
    return frame[y1:y2, x1:x2]


def dimple_score(crop_gray):
    """
    Heuristic only. Looks for a small, roughly circular dark indentation
    near the crop -- a rough proxy for the blossom-end dimple. Returns a
    0-1 score; higher suggests a dimple-like feature is present, but this
    is NOT a reliable classifier. Use it to sort/prioritize, not to filter.
    """
    h, w = crop_gray.shape
    blurred = cv2.GaussianBlur(crop_gray, (5, 5), 0)
    # Adaptive threshold picks up local dark spots regardless of overall lighting.
    thresh = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV, 25, 8
    )
    contours, _ = cv2.findContours(thresh, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

    best = 0.0
    img_area = h * w
    for c in contours:
        area = cv2.contourArea(c)
        # A dimple should be small relative to the whole peach crop.
        if not (0.002 * img_area <= area <= 0.08 * img_area):
            continue
        (cx, cy), r = cv2.minEnclosingCircle(c)
        circle_area = np.pi * r * r
        if circle_area == 0:
            continue
        circularity = area / circle_area
        if circularity < 0.5:
            continue
        # Slight preference for dark spots near the crop's center.
        dist_from_center = np.hypot(cx - w / 2, cy - h / 2) / (max(w, h) / 2)
        centrality = max(0.0, 1.0 - dist_from_center)
        score = circularity * (0.6 + 0.4 * centrality)
        best = max(best, score)
    return round(min(best, 1.0), 3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="Folder containing videos")
    ap.add_argument("--output", required=True, help="Folder to save crops + log.csv")
    ap.add_argument("--sample-every", type=int, default=15)
    ap.add_argument("--pad", type=float, default=0.6)
    ap.add_argument("--min-radius", type=int, default=25)
    ap.add_argument("--max-radius", type=int, default=400)
    ap.add_argument("--blur-thresh", type=float, default=60.0)
    ap.add_argument("--score-dimple", action="store_true")
    args = ap.parse_args()

    videos = find_videos(args.input)
    if not videos:
        print(f"No videos found in {args.input}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    log_rows = []
    total_saved = 0

    for video_path in videos:
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            print(f"  Could not open {video_path}, skipping.")
            continue

        frame_idx = 0
        saved_for_this_video = 0
        print(f"Processing {video_path.name} ...")

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % args.sample_every != 0:
                frame_idx += 1
                continue

            detections = detect_peaches(frame, args.min_radius, args.max_radius)
            for det_i, (x, y, r) in enumerate(detections):
                crop = crop_with_padding(frame, x, y, r, args.pad)
                if crop is None or crop.size == 0:
                    continue
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                sharp = sharpness_score(gray)
                if sharp < args.blur_thresh:
                    continue

                dscore = dimple_score(gray) if args.score_dimple else ""

                fname = f"{video_path.stem}_f{frame_idx:06d}_d{det_i}.jpg"
                fpath = out_dir / fname
                cv2.imwrite(str(fpath), crop)

                log_rows.append({
                    "filename": fname,
                    "source_video": video_path.name,
                    "frame": frame_idx,
                    "sharpness": round(sharp, 1),
                    "dimple_score": dscore,
                })
                saved_for_this_video += 1
                total_saved += 1

            frame_idx += 1

        cap.release()
        print(f"  -> saved {saved_for_this_video} crops")

    # Write CSV log, sorted so best dimple candidates (if scored) come first.
    csv_path = out_dir / "log.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["filename", "source_video", "frame", "sharpness", "dimple_score"])
        writer.writeheader()
        rows = log_rows
        if args.score_dimple:
            rows = sorted(rows, key=lambda r: r["dimple_score"], reverse=True)
        writer.writerows(rows)

    print(f"\nDone. {total_saved} crops saved to {out_dir}")
    print(f"Log: {csv_path}")
    if args.score_dimple:
        print("Sorted by dimple_score (high to low) -- review the top of the CSV first.")


if __name__ == "__main__":
    main()
