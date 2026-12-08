"""Populate the dataset/ folder structure with synthetic traffic-scene images.

For realistic end-to-end detection results, drop real traffic photos into the
same folders. The synthetic images here exist so the pipeline runs without
a network and without hand-sourced images.
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent.parent

FOLDERS = ["main_traffic_light", "forward", "left", "right", "opposite_direction"]

W, H = 800, 600
SKY = (135, 180, 220)
ROAD = (70, 70, 72)
SIDEWALK = (170, 170, 170)


def _base_scene(rng: random.Random) -> Image.Image:
    img = Image.new("RGB", (W, H), SKY)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 380, W, H], fill=ROAD)
    d.rectangle([0, 360, W, 380], fill=SIDEWALK)
    # Lane markings
    for x in range(40, W, 120):
        d.rectangle([x, 475, x + 60, 490], fill=(230, 220, 60))
    # Distant buildings
    for i in range(6):
        bx = rng.randint(0, W - 100)
        bw = rng.randint(60, 150)
        bh = rng.randint(80, 220)
        d.rectangle([bx, 360 - bh, bx + bw, 360], fill=(130 + i * 10, 120 + i * 8, 115))
    return img


def _traffic_light(img: Image.Image, color: str, x: int = 620, y: int = 90) -> None:
    d = ImageDraw.Draw(img)
    pole_color = (40, 40, 40)
    d.rectangle([x + 28, y + 180, x + 36, y + 360], fill=pole_color)
    d.rectangle([x, y, x + 64, y + 180], fill=(25, 25, 25))
    red = (210, 30, 30) if color == "red" else (60, 20, 20)
    amber = (240, 180, 40) if color == "amber" else (60, 50, 20)
    green = (40, 200, 60) if color == "green" else (20, 60, 25)
    d.ellipse([x + 12, y + 10, x + 52, y + 50], fill=red)
    d.ellipse([x + 12, y + 65, x + 52, y + 105], fill=amber)
    d.ellipse([x + 12, y + 120, x + 52, y + 160], fill=green)


def _vehicle(img: Image.Image, x: int, y: int, color=(80, 130, 200)) -> None:
    d = ImageDraw.Draw(img)
    d.rectangle([x, y, x + 110, y + 55], fill=color, outline=(20, 20, 20))
    d.rectangle([x + 15, y - 25, x + 95, y + 5], fill=color, outline=(20, 20, 20))
    d.ellipse([x + 10, y + 45, x + 40, y + 70], fill=(20, 20, 20))
    d.ellipse([x + 70, y + 45, x + 100, y + 70], fill=(20, 20, 20))


def _pedestrian(img: Image.Image, x: int, y: int) -> None:
    d = ImageDraw.Draw(img)
    d.ellipse([x, y, x + 20, y + 20], fill=(230, 200, 170))  # head
    d.rectangle([x + 2, y + 20, x + 18, y + 55], fill=(40, 90, 160))  # body
    d.rectangle([x + 2, y + 55, x + 10, y + 85], fill=(40, 40, 60))
    d.rectangle([x + 10, y + 55, x + 18, y + 85], fill=(40, 40, 60))


def _zebra(img: Image.Image, cx: int = 400) -> None:
    d = ImageDraw.Draw(img)
    for i in range(6):
        y = 395 + i * 28
        d.rectangle([cx - 120, y, cx + 120, y + 14], fill=(240, 240, 240))


def gen_main_traffic_light(folder: Path, n: int, rng: random.Random) -> None:
    colors = ["red", "amber", "green"]
    for i in range(n):
        color = colors[i % len(colors)]
        img = _base_scene(rng)
        _traffic_light(img, color)
        out = folder / f"tl_{color}_{i:02d}.jpg"
        img.save(out, "JPEG", quality=88)


def gen_forward(folder: Path, n: int, rng: random.Random) -> None:
    for i in range(n):
        img = _base_scene(rng)
        if i % 3 == 0:
            _zebra(img)
            _pedestrian(img, 380, 350)
        elif i % 3 == 1:
            _vehicle(img, 340, 440, color=(200, 60, 60))
        else:
            _zebra(img)
        out = folder / f"fw_{i:02d}.jpg"
        img.save(out, "JPEG", quality=88)


def gen_left(folder: Path, n: int, rng: random.Random) -> None:
    for i in range(n):
        img = _base_scene(rng)
        if i % 2 == 0:
            _vehicle(img, 80, 430, color=(70, 150, 80))
        else:
            _pedestrian(img, 180, 350)
        out = folder / f"lf_{i:02d}.jpg"
        img.save(out, "JPEG", quality=88)


def gen_right(folder: Path, n: int, rng: random.Random) -> None:
    for i in range(n):
        img = _base_scene(rng)
        if i % 2 == 0:
            _vehicle(img, 580, 430, color=(80, 90, 200))
        else:
            _pedestrian(img, 640, 350)
            _zebra(img, cx=620)
        out = folder / f"rt_{i:02d}.jpg"
        img.save(out, "JPEG", quality=88)


def gen_opposite(folder: Path, n: int, rng: random.Random) -> None:
    for i in range(n):
        img = _base_scene(rng)
        if i % 2 == 0:
            _vehicle(img, 420, 410, color=(200, 200, 200))
            _vehicle(img, 260, 440, color=(60, 60, 60))
        out = folder / f"op_{i:02d}.jpg"
        img.save(out, "JPEG", quality=88)


GENERATORS = {
    "main_traffic_light": gen_main_traffic_light,
    "forward": gen_forward,
    "left": gen_left,
    "right": gen_right,
    "opposite_direction": gen_opposite,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-dir", default=str(HERE / "dataset"))
    ap.add_argument("--per-folder", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="overwrite existing images")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    root = Path(args.dataset_dir)
    for folder_name in FOLDERS:
        folder = root / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        existing = [p for p in folder.iterdir() if p.is_file()]
        if existing and not args.force:
            print(f"[skip] {folder_name}: {len(existing)} files present (use --force)")
            continue
        for p in existing:
            p.unlink()
        GENERATORS[folder_name](folder, args.per_folder, rng)
        print(f"[ok]   {folder_name}: wrote {args.per_folder} synthetic images -> {folder}")

    print("\nNote: These are simple synthetic scenes so the pipeline runs end-to-end.")
    print("For realistic detections, drop real traffic photos into dataset/<folder>/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
