# Robot Teleoperation Data Quality Monitor

> **Which recorded robot episodes are good enough to train on, and what should be fixed first?**

Robots learn from recordings of people controlling them by hand (teleoperation). If a recording is bad, the robot learns the mistake. I took 1,000 real robot recordings, measured every video with Python, and built a 4-page Power BI report that shows which ones to keep, which ones to fix, and how.

![Overview page](docs/img/overview.png)

**Result:** 83.6% of the episodes are usable. Most of the bad ones do not need a new recording, only a trim or a clearer text. Fixing those brings it to 94.0%.

**Built with:** Python, OpenCV, pandas, Power BI, DAX, Power Query, DuckDB, pytest, GitHub Actions

## What I found

- **83.6% of the episodes pass all six checks.** 164 of 1,000 need work.
- **104 of these 164 need no new recording.** A trimmed start or a clearer text is enough. This would raise the usable share to **94.0%**.
- **The most common problem is the text, not the video.** 79 episodes have an instruction with a vague word like "object" or "thing", for example "Move the white object". In Lab D this is almost 1 in 5 episodes.
- **Labs have different problems.** Lab G starts slowly most often (11%). Lab B recorded 12 of the 26 dark clips.
- **The data has gaps.** Only 57 of 100 action and object pairs appear at least once.

## What I did, step by step

1. **Got the data.** `src/extract.py` reads 1,000 episodes from the public page of DROID, an open robot dataset: task text, scene, object, lab, camera and time. The source is pinned to one version, so the numbers never change.
2. **Measured every video.** `src/video_metrics.py` goes through all 1,000 clips frame by frame with OpenCV. It measures length, time until the first motion, pauses and light.
3. **Defined what "bad" means.** Six simple checks, each with a limit, a reason and a fix. I set the limits by looking at the clips just above and just below each one.
4. **Built the data model.** `src/build_model.py` turns everything into a star schema: two fact tables and six lookup tables.
5. **Wrote 25 DAX measures.** From simple counts to lab ranking, usable share after quick fixes, and a what-if for the idle limit.
6. **Designed the report.** Four pages, each one answers a different question.
7. **Tested it.** 18 automated tests check the data and run the real DAX measures against pandas on every push.

## What went wrong first

The first version said only 74.7% of the data was usable. That was my checks, not the robots. Watching the failed clips showed three mistakes:

| Mistake | Why it was wrong | Fix |
|---|---|---|
| Light was measured as the average brightness | One lab has a black curtain behind a well-lit table, so good clips failed | Measure the brightest tenth of the picture |
| Motion was measured between neighbouring frames | A slow robot changes very few pixels, so it counted as standing still | Compare frames that are 1/6 of a second apart |
| Clips under 1.5 seconds failed | Short tasks like closing a drawer are fine | Lower the limit to 1 second |

After the fixes the usable share is 83.6%. What I took from it: always look at the raw data before trusting a metric.

## The report

| Page | Question |
|---|---|
| Overview | How good is the data, and why do episodes fail? |
| Labs | Which lab has which problem? What happens if we accept more idle time? |
| Coverage | Which actions and objects are missing? |
| Rework list | Which episodes should be fixed first? With a link to every video |

![Labs page](docs/img/labs.png)
![Coverage page](docs/img/coverage.png)
![Rework list](docs/img/rework.png)

## The six checks

| Check | An episode fails if | Fix |
|---|---|---|
| Clip too short | shorter than 1 s | record again |
| Still or out of view | nothing moves in more than 10% of the task | record again |
| Slow start | nothing moves in the first 0.5 s | trim |
| Long pause | the robot stops for more than 0.5 s during the task | record again |
| Too dark | even the brightest tenth of the picture is below half brightness (128 of 255) | record again |
| Unclear instruction | the text says "object", "thing" or "no action" | rewrite the text |

"The task" is the time from the first to the last movement, so a slow start does not count as a pause.

The limits are starting values, set by looking at the clips around each limit. They live in [`data/checks.csv`](data/checks.csv). Change them, run `python src/build_model.py` and refresh the report.

## Data model

Star schema with two fact tables. `Episodes` has one row per episode. `Issues` has one row per failed check. The lookup tables are `Date`, `Lab`, `Scene`, `Action`, `Object` and `Check`. The link between `Issues` and `Episodes` filters in both directions, so a click on a failed check shows exactly the episodes that have it.

There are 25 DAX measures. They are explained in [`docs/how_it_works.md`](docs/how_it_works.md).

## What is in this repository

| Folder | Content |
|---|---|
| `src/` | The three Python steps: get the data, measure the videos, build the tables |
| `data/` | The limits of the checks, the raw measurements and the finished tables |
| `powerbi/` | The Power BI project: Power Query, data model, DAX measures and report |
| `tests/` | 18 automated tests |
| `docs/` | [How it works](docs/how_it_works.md) in detail, and the screenshots |

## Open the report

1. Install the newest [Power BI Desktop](https://www.microsoft.com/download/details.aspx?id=58494) (free, Windows only).
2. Copy this folder to `C:\teleop-data-quality`.
3. Open `powerbi/TeleopDataQuality.pbip` and click **Refresh**.

Other folder? Go to **Transform data > Edit parameters** and change `DataFolder`. It must end with a backslash.

## Run the pipeline

```bash
pip install -r requirements.txt
python src/extract.py --videos videos        # about 50 MB
python src/video_metrics.py --videos videos
python src/build_model.py

npm install --prefix tests                   # only for the DAX tests
pytest
```

The tests translate the DAX measures to SQL with [dax-sql](https://github.com/djouallah/dax-sql), run them with DuckDB on the same CSV files, and compare the result with pandas. They run on every push.

## Limits of this project

- It uses the 1,000 random episodes that DROID shows on its website, not all 76,000. The numbers per month show the sample, not the real speed of recording.
- The web clips look shorter than the real recordings. Seconds are clip seconds, not robot time.
- DROID publishes only a code for each lab, so the labs are called Lab A to Lab J.
- Motion is measured from the picture. A robot outside the camera view counts as still, and a person who walks through the picture counts as motion.
- Some labs have few episodes (Lab J has 9), so their percentages can change a lot.
- The page does not say if an episode was a success, so this project does not measure success.

## Possible next steps

- Label a sample of clips by hand and measure how often the checks agree with a person.
- Train a robot policy on all data and on the clean data, and compare the two.

## Data and credit

Episodes and videos: [DROID: A Large-Scale In-The-Wild Robot Manipulation Dataset](https://droid-dataset.github.io/) (Khazatsky et al., 2024). The episode list comes from the [DROID Dataset Visualizer](https://droid-dataset.github.io/visualizer/) by Jimmy Wu. This repository contains no videos, only links and numbers measured from them. Please check the DROID project for its terms before you reuse the data.

The code in this repository is under the MIT license.
