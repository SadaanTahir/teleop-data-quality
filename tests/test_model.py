"""Simple checks on the data and on the Python functions."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from build_model import build, is_vague  # noqa: E402
from extract import read_stamp  # noqa: E402
from video_metrics import idle_stats  # noqa: E402

FACT = pd.read_csv(ROOT / "data/processed/fact_episode.csv")


@pytest.mark.parametrize("name", ["lab", "scene", "action", "object"])
def test_every_key_exists_in_its_lookup_table(name):
    key = f"{name.capitalize()} Key"
    dim = pd.read_csv(ROOT / f"data/processed/dim_{name}.csv")
    assert dim[key].is_unique
    assert FACT[key].isin(dim[key]).all()


def test_fact_table_is_clean():
    assert FACT["Episode Key"].is_unique
    assert FACT.drop(columns="Issue List").notna().all().all()
    assert FACT["Idle Share"].between(0, 1).all()
    assert (FACT["Usable"] == (FACT["Issue Count"] == 0)).all()
    assert FACT["Date"].isin(pd.read_csv(ROOT / "data/processed/dim_date.csv")["Date"]).all()


def test_issue_table_matches_the_fact_table():
    issues = pd.read_csv(ROOT / "data/processed/fact_issue.csv")
    assert not issues.duplicated().any()
    assert len(issues) == FACT["Issue Count"].sum()


def test_idle_stats():
    # 2 still frames, then the task (3 moving, 1 still, 1 moving), then 3 still frames
    still = np.array([1, 1, 0, 0, 0, 1, 0, 1, 1, 1], dtype=bool)
    got = idle_stats(still, fps=10)
    assert got == pytest.approx(dict(idle_start_s=0.2, idle_share=0.2, longest_pause_s=0.1))


def test_clip_without_any_motion():
    assert idle_stats(np.ones(10, dtype=bool), fps=10) == dict(idle_start_s=1.0, idle_share=1.0, longest_pause_s=0.0)


def test_vague_instructions():
    assert is_vague("Pick up the object")
    assert is_vague("No action")
    assert not is_vague("Put the mug on the plate")


def test_both_time_stamp_styles():
    assert read_stamp("Tue_May__9_02:22:47_2023") == pd.Timestamp("2023-05-09 02:22:47")
    assert read_stamp("Thu_Mar__2_18_27_43_2023") == pd.Timestamp("2023-03-02 18:27:43")


def test_processed_files_are_up_to_date():
    tables = build(
        pd.read_csv(ROOT / "data/raw/episodes.csv", dtype={"camera": str}),
        pd.read_csv(ROOT / "data/raw/video_metrics.csv"),
        pd.read_csv(ROOT / "data/checks.csv"),
    )
    for name, table in tables.items():
        assert (ROOT / f"data/processed/{name}.csv").read_text(encoding="utf-8") == table.to_csv(index=False, lineterminator="\n"), name


def test_readme_shows_the_real_numbers():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    issues = pd.read_csv(ROOT / "data/processed/fact_issue.csv").merge(pd.read_csv(ROOT / "data/processed/dim_check.csv"), on="Check Key")
    quick = (issues.groupby("Episode Key")["Fix Type"].agg(set) == {"Edit"}).sum()
    usable = FACT["Usable"].sum()
    unclear = (issues["Check"] == "Unclear instruction").sum()
    for number in (f"{usable / 10:.1f}%", f"{1000 - usable} of 1,000", f"{quick} of these {1000 - usable}", f"{(usable + quick) / 10:.1f}%", f"{unclear} episodes"):
        assert number in text, number
