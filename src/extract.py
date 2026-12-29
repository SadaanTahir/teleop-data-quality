"""Step 1: get the episode list from the public DROID visualizer page.

The page shows 1,000 random robot episodes. Each one has a task instruction,
a scene, an object, an action, a lab code, a camera and a time stamp.

Run:  python src/extract.py            (episode list only)
      python src/extract.py --videos videos   (also download the clips, ~50 MB)
"""
from __future__ import annotations

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen, urlretrieve

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
# Pinned to one commit so that the numbers in this project never change.
COMMIT = "ba175f41da9da45f8605978c94c62c3d6847886d"
BASE = f"https://raw.githubusercontent.com/droid-dataset/droid-dataset.github.io/{COMMIT}/visualizer/"
SITE = "https://droid-dataset.github.io/visualizer/"


def read_stamp(stamp: str) -> datetime:
    """'Tue_May__9_02:22:47_2023' or 'Thu_Mar__2_18_27_43_2023' -> datetime."""
    return datetime.strptime(re.sub("[_:]+", " ", stamp), "%a %b %d %H %M %S %Y")


def parse_page(html: str) -> pd.DataFrame:
    """Read the JSON records that are embedded in the page."""
    rows = []
    for key, raw in enumerate(re.findall(r"JSON\.parse\('(.*)'\),?\n", html), start=1):
        record = json.loads(raw.replace("\\'", "'"))
        instruction, tags = record["info"].split("<br><br>")
        scene, obj, action = tags.split(" / ")
        # path = videos/<lab>/<date>/<time stamp>/<camera>.mp4
        _, lab, _, stamp, camera = record["src"].split("/")
        rows.append(
            dict(
                episode_key=key,
                lab_code=lab,
                recorded_at=read_stamp(stamp),
                camera=camera.removesuffix(".mp4"),
                scene=scene,
                object=obj,
                action=action,
                instruction=instruction.strip(),
                video_path=record["src"],
            )
        )
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos", type=Path, help="folder to download the clips to")
    args = parser.parse_args()
    episodes = parse_page(urlopen(BASE + "index.html").read().decode("utf-8"))
    out = ROOT / "data/raw/episodes.csv"
    episodes.to_csv(out, index=False, lineterminator="\n", encoding="utf-8")
    print(f"{len(episodes)} episodes -> {out}")
    if args.videos:
        args.videos.mkdir(parents=True, exist_ok=True)
        jobs = [(BASE + p, args.videos / f"{k - 1:04d}.mp4") for k, p in zip(episodes.episode_key, episodes.video_path)]
        with ThreadPoolExecutor(12) as pool:
            list(pool.map(lambda job: urlretrieve(*job), jobs))
        print(f"{len(jobs)} videos -> {args.videos}")


if __name__ == "__main__":
    main()
