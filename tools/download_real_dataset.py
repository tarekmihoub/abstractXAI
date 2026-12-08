"""Download permissively-licensed real traffic images into dataset/ folders.

Sources: Wikimedia Commons (hotlink-friendly upload.wikimedia.org URLs).
All images are CC0, CC-BY, CC-BY-SA, or Public Domain. An ATTRIBUTION.txt
is written per folder so licensing can be preserved with the dataset.

Running the script is idempotent: already-downloaded files are skipped
unless --force is passed. Existing user-provided images are never touched.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent.parent

USER_AGENT = "abstractXAI-educational/1.0 (contact: student@university.edu)"
HEADERS = {"User-Agent": USER_AGENT}
THROTTLE_SEC = 2.0  # Wikimedia requires courteous pacing.
RETRY_BACKOFFS = (5.0, 15.0, 45.0)  # retries on 429 / transient errors

DATASET_URLS: dict[str, list[tuple[str, str, str]]] = {
    "main_traffic_light": [
        (
            "https://upload.wikimedia.org/wikipedia/commons/3/3a/LED_traffic_light_on_red.jpg",
            "red_light_01_led.jpg",
            "CC BY-SA 4.0, Kevin Payravi",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/b/b7/Red_Stop_Light_-_Traffic_Signal_in_Downtown_Houston%2C_Texas_%2847528746841%29.jpg",
            "red_light_02_houston.jpg",
            "CC BY 2.0, Tony Webster",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/f/f6/A_traffic_light_showing_red_in_Ado-Ekiti_1.jpg",
            "red_light_03_adoekiti.jpg",
            "CC BY-SA 4.0, Alaafiabami Oladipupo",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/7/74/NYC_traffic_signal_green_light.jpg",
            "green_light_01_nyc.jpg",
            "CC BY-SA 2.0, Andres Nieto Porras",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/d/d2/Hickman_Road_Clive_Iowa_Traffic_Signal_Green_Light_%28US_Route_6%29_-_Clive%2C_Iowa_%2824937144242%29.jpg",
            "green_light_02_iowa.jpg",
            "CC BY-SA 2.0, Tony Webster",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/5/5a/Amber_traffic_light.JPG",
            "amber_light_01_nairobi.jpg",
            "CC BY-SA 4.0, SuaveKevinKariuki",
        ),
    ],
    "forward": [
        (
            "https://upload.wikimedia.org/wikipedia/commons/0/0a/East_Franklin_Street_pedestrian_crosswalk.jpg",
            "forward_01_crosswalk_chapelhill.jpg",
            "CC BY-SA 3.0, Caroline Culler",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/c/c5/Tokyo_Shibuya_Scramble_Crossing_2018-10-09.jpg",
            "forward_02_shibuya.jpg",
            "CC BY-SA 2.0, Benh LIEU SONG",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/c/c7/Abbey_Road_Zebra_crossing_2004-01.jpg",
            "forward_03_abbey_road.jpg",
            "CC BY-SA 3.0, Hans Andersen",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/e/e5/The_road_ahead_%2818610579570%29.jpg",
            "forward_04_road_ahead.jpg",
            "CC BY 2.0, Lenny K Photography",
        ),
    ],
    "right": [
        (
            "https://upload.wikimedia.org/wikipedia/commons/3/3e/Main_Street_from_intersection_-_view_of_intersection.jpg",
            "right_01_mainstreet_nj.jpg",
            "CC BY-SA 4.0, Tyler de Noche",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/d/d7/NYC_Taxi_in_motion.jpg",
            "right_02_nyc_taxi.jpg",
            "CC BY-SA 3.0, The Wordsmith",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/8/82/New_York_City_Gridlock.jpg",
            "right_03_nyc_gridlock.jpg",
            "CC BY-SA 3.0, Rgoogin",
        ),
    ],
    "left": [
        (
            "https://upload.wikimedia.org/wikipedia/commons/5/5f/Intersection_Almost_Jammed_Up.jpg",
            "left_01_auckland_intersection.jpg",
            "Public Domain, Ingolfson",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/4/4c/Dublin_City_Traffic.jpg",
            "left_02_dublin.jpg",
            "CC BY-SA 4.0, Oliver Gargan",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/7/74/NYC_taxis.JPG",
            "left_03_nyc_fifth_ave.jpg",
            "CC BY 3.0, Joseph Plotz",
        ),
    ],
    "opposite_direction": [
        (
            "https://upload.wikimedia.org/wikipedia/commons/b/b5/Auckland_traffic_-_copyright-free_photo_released_to_public_domain.jpg",
            "opposite_01_auckland_motorway.jpg",
            "CC0 Public Domain, Kiwiev",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/e/ef/Driving_car_on_a_road.jpg",
            "opposite_02_driving_pov.jpg",
            "CC BY-SA 4.0, Tenasan",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/0/05/Traffic_in_the_Place_Charles_de_Gaulle_2.JPG",
            "opposite_03_paris_etoile.jpg",
            "CC BY-SA 3.0, BrokenSphere",
        ),
        (
            "https://upload.wikimedia.org/wikipedia/commons/f/f6/Traffic_in_downtown_Urumqi.jpg",
            "opposite_04_urumqi.jpg",
            "CC BY 2.0, Gilad Rom",
        ),
    ],
}


def download_one(url: str, dest: Path, force: bool) -> str:
    if dest.exists() and not force:
        return "skip"
    last_status = "unknown"
    for attempt, backoff in enumerate([0.0, *RETRY_BACKOFFS]):
        if backoff:
            time.sleep(backoff)
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
        except requests.RequestException as exc:
            last_status = f"exception {exc.__class__.__name__}"
            continue
        if resp.status_code == 200:
            ctype = resp.headers.get("Content-Type", "")
            if not ctype.startswith("image/"):
                return f"fail Content-Type {ctype}"
            dest.write_bytes(resp.content)
            return "ok"
        last_status = f"HTTP {resp.status_code}"
        if resp.status_code not in (429, 500, 502, 503, 504):
            break  # permanent error — no point retrying
    return f"fail {last_status} after {len(RETRY_BACKOFFS)+1} attempts"


def write_attribution(folder: Path, entries: list[tuple[str, str, str]]) -> None:
    lines = [
        "# Image attribution",
        "# All images sourced from Wikimedia Commons.",
        "# Format:  <filename>  <license>  —  <source URL>",
        "",
    ]
    for url, name, lic in entries:
        lines.append(f"{name}  {lic}  —  {url}")
    (folder / "ATTRIBUTION.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset-dir", default=str(HERE / "dataset"))
    ap.add_argument(
        "--force", action="store_true",
        help="redownload even if the file already exists",
    )
    ap.add_argument(
        "--only", nargs="*", default=None,
        help="restrict to these folder names (default: all five)",
    )
    args = ap.parse_args()

    root = Path(args.dataset_dir)
    total_ok = total_skip = total_fail = 0

    folders = args.only or list(DATASET_URLS.keys())
    for folder_name in folders:
        entries = DATASET_URLS.get(folder_name)
        if not entries:
            print(f"[warn] unknown folder: {folder_name}")
            continue
        folder = root / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        print(f"\n=== {folder_name} -> {folder} ===")
        for url, name, lic in entries:
            dest = folder / name
            try:
                status = download_one(url, dest, args.force)
            except requests.RequestException as exc:
                status = f"fail exception {exc.__class__.__name__}"
            if status == "ok":
                size_kb = dest.stat().st_size / 1024
                print(f"  [ok]   {name}  ({size_kb:.0f} KB)  — {lic}")
                total_ok += 1
            elif status == "skip":
                print(f"  [skip] {name}  (already present)")
                total_skip += 1
            else:
                print(f"  [FAIL] {name}  — {status}")
                total_fail += 1
            if status == "ok":
                time.sleep(THROTTLE_SEC)
        write_attribution(folder, entries)

    print(f"\nSummary: {total_ok} downloaded, {total_skip} skipped, {total_fail} failed.")
    print("Attribution written to each folder as ATTRIBUTION.txt.")
    return 1 if total_fail else 0


if __name__ == "__main__":
    sys.exit(main())
