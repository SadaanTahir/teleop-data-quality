"""Step 3: turn the raw files into a star schema for Power BI.

Two fact tables  : fact_episode (one row per episode), fact_issue (one row per failed check)
Six dimensions   : date, lab, scene, action, object, check

Run:  python src/build_model.py
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from extract import SITE

ROOT = Path(__file__).resolve().parents[1]
VAGUE = re.compile(r"\b(no action|not action|objects?|items?|things?|something|stuff)\b", re.IGNORECASE)


def is_vague(instruction: str) -> bool:
    """True if the text is vague: 'Move the white object' or 'No action'."""
    return bool(VAGUE.search(instruction))


def run_checks(episodes: pd.DataFrame, checks: pd.DataFrame) -> pd.DataFrame:
    """Return one row for every episode and check that failed."""
    failed = []
    for check in checks.itertuples():
        values = episodes[check.column]
        bad = values < check.threshold if check.rule == "below" else values > check.threshold
        failed.append(pd.DataFrame({"Episode Key": episodes.loc[bad, "Episode Key"], "Check Key": check.check_key}))
    return pd.concat(failed, ignore_index=True).sort_values(["Episode Key", "Check Key"], ignore_index=True)


def dimension(values: pd.Series, name: str) -> pd.DataFrame:
    """Small lookup table, biggest group first, 'Other' always last."""
    order = sorted(values.value_counts().items(), key=lambda kv: (kv[0] == "Other", -kv[1], kv[0]))
    return pd.DataFrame({f"{name} Key": range(1, len(order) + 1), name: [value for value, _ in order]})


def build(raw: pd.DataFrame, metrics: pd.DataFrame, checks: pd.DataFrame) -> dict[str, pd.DataFrame]:
    df = raw.merge(metrics, on="episode_key", validate="one_to_one")
    df["recorded_at"] = pd.to_datetime(df["recorded_at"])

    lab = dimension(df["lab_code"], "Lab Code")
    lab = pd.DataFrame({"Lab Key": lab["Lab Code Key"], "Lab": [f"Lab {chr(64 + k)}" for k in lab["Lab Code Key"]], "Lab Code": lab["Lab Code"]})
    scene, action, obj = dimension(df["scene"], "Scene"), dimension(df["action"], "Action"), dimension(df["object"], "Object")

    fact = pd.DataFrame(
        {
            "Episode Key": df["episode_key"],
            "Date": df["recorded_at"].dt.date,
            "Lab Key": df["lab_code"].map(lab.set_index("Lab Code")["Lab Key"]),
            "Scene Key": df["scene"].map(scene.set_index("Scene")["Scene Key"]),
            "Action Key": df["action"].map(action.set_index("Action")["Action Key"]),
            "Object Key": df["object"].map(obj.set_index("Object")["Object Key"]),
            "Camera": df["camera"].astype(str),
            "Instruction": df["instruction"],
            "Vague Instruction": df["instruction"].map(is_vague).astype(int),
            "Clip Seconds": df["clip_s"].round(2),
            "Idle Share": df["idle_share"],
            "Idle Start Seconds": df["idle_start_s"].round(2),
            "Longest Pause Seconds": df["longest_pause_s"].round(2),
            "Light Level": df["light_level"].round(1),
            "Video URL": SITE + df["video_path"],
        }
    )
    issue = run_checks(fact, checks)
    names = issue["Check Key"].map(checks.set_index("check_key")["check"])
    per_episode = names.groupby(issue["Episode Key"])
    fact["Issue Count"] = fact["Episode Key"].map(per_episode.size()).fillna(0).astype(int)
    fact["Usable"] = (fact["Issue Count"] == 0).astype(int)
    fact["Issue List"] = fact["Episode Key"].map(per_episode.agg(", ".join)).fillna("")

    days = pd.date_range("2023-01-01", "2023-12-31")
    date = pd.DataFrame(
        {
            "Date": days.date,
            "Year": days.year,
            "Month Number": days.month,
            "Month": days.strftime("%b %Y"),
            "Weekday Number": days.weekday + 1,
            "Weekday": days.strftime("%a"),
        }
    )
    check = checks.rename(columns={"check_key": "Check Key", "check": "Check", "column": "Metric", "rule": "Rule", "threshold": "Threshold", "why_it_matters": "Why It Matters", "what_to_do": "What To Do", "fix_type": "Fix Type"})
    return dict(fact_episode=fact, fact_issue=issue, dim_date=date, dim_lab=lab, dim_scene=scene, dim_action=action, dim_object=obj, dim_check=check)


def main() -> None:
    tables = build(
        pd.read_csv(ROOT / "data/raw/episodes.csv", dtype={"camera": str}),
        pd.read_csv(ROOT / "data/raw/video_metrics.csv"),
        pd.read_csv(ROOT / "data/checks.csv"),
    )
    out = ROOT / "data/processed"
    out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out / f"{name}.csv", index=False, lineterminator="\n", encoding="utf-8")
        print(f"{name:13} {len(table):5} rows")


if __name__ == "__main__":
    main()
