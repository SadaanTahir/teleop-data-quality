"""Step 2: measure simple quality signals from every robot video.

For each clip we read the frames with OpenCV and measure
  - how long the clip is
  - when the robot starts to move, and how much it stands still after that
  - how well the scene is lit

Run:  python src/video_metrics.py --videos <folder with 0000.mp4 ...>
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# Compare every frame with the frame LAG steps earlier (5 frames = 1/6 second).
# Comparing direct neighbours would miss slow motion.
LAG = 5
# A pixel "changed" if its grey value moved by more than PIXEL_DIFF (0 to 255).
PIXEL_DIFF = 10
# A frame is "still" if at most STILL_SHARE of its pixels changed.
STILL_SHARE = 0.001


def longest_run(mask: np.ndarray) -> int:
    """Length of the longest run of True values."""
    best = run = 0
    for value in mask:
        run = run + 1 if value else 0
        best = max(best, run)
    return best


def idle_stats(still: np.ndarray, fps: float) -> dict:
    """Split a clip into start, task and end, then measure the still parts.

    still[i] is True if nothing moves in frame i. The task runs from the first
    to the last moving frame, so a slow start does not count as a pause.
    """
    moving = np.flatnonzero(~still)
    if len(moving) == 0:
        return dict(idle_start_s=len(still) / fps, idle_share=1.0, longest_pause_s=0.0)
    task = still[moving[0] : moving[-1] + 1]
    return dict(
        idle_start_s=float(moving[0] / fps),
        idle_share=float(task.mean()),
        longest_pause_s=float(longest_run(task) / fps),
    )


def changed_share(a: np.ndarray, b: np.ndarray) -> float:
    """Share of pixels that are clearly different in two grey pictures."""
    mask = cv2.threshold(cv2.absdiff(a, b), PIXEL_DIFF, 255, cv2.THRESH_BINARY)[1]
    return cv2.countNonZero(mask) / a.size


def measure(path: str) -> dict:
    """Read one video and return its metrics."""
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames, light = [], []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if len(frames) % 10 == 0:  # the light does not need every frame
            light.append(np.percentile(grey, 90))
        frames.append(cv2.GaussianBlur(grey, (5, 5), 0))
    cap.release()
    still = np.array([changed_share(frames[i], frames[max(0, i - LAG)]) <= STILL_SHARE for i in range(1, len(frames))])
    return dict(
        episode_key=int(Path(path).stem) + 1,
        frames=len(frames),
        clip_s=len(frames) / fps,
        light_level=float(np.mean(light)),
        **idle_stats(still, fps),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/raw/video_metrics.csv")
    args = parser.parse_args()
    files = sorted(str(p) for p in args.videos.glob("*.mp4"))
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(measure, files, chunksize=20))
    table = pd.DataFrame(rows).sort_values("episode_key").round(4)
    table.to_csv(args.out, index=False, lineterminator="\n")
    print(f"{len(rows)} videos measured -> {args.out}")


if __name__ == "__main__":
    main()
