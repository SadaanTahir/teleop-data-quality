# How it works

## 1. How motion is measured

A video is a list of pictures. For every picture we ask: what changed compared with the picture 5 frames earlier (1/6 of a second)?

1. Make the picture grey and blur it a little, so camera noise does not count.
2. Subtract the earlier picture. A pixel "changed" if its grey value moved by more than 10 (of 255).
3. If at most 0.1% of the pixels changed, the frame is still. If more changed, something moves.

**Why not compare with the picture directly before?** Slow motion changes very few pixels from one frame to the next. The first version did this and marked slowly moving robots as still. Comparing over 5 frames fixed it.

Every clip has three parts: the start (nothing moves yet), the task (from the first to the last movement) and the end.

- `Idle Start Seconds` = length of the start
- `Idle Share` = still frames during the task / all frames of the task
- `Longest Pause Seconds` = longest still part during the task

## 2. How light is measured

`Light Level` is the brightness that only the brightest 10% of the pixels reach (the 90th percentile).

**Why not the average?** One lab has a black curtain behind a well-lit table. The average brightness is low, but the scene is fine. The brightest tenth of the picture shows if there is enough light on the table.

## 3. How the limits were chosen

By looking at the clips just above and just below each limit, and moving the limit until the failed clips really looked bad. Example: with a limit of 1.5 seconds, "Clip too short" also failed good clips such as closing a drawer. With 1 second it finds only the one accidental recording.

## 4. Why a star schema

One big table would also work, but it would repeat the lab name 1,000 times and make DAX harder. In a star schema the numbers are in the middle (fact tables) and the names are around it (lookup tables). A filter on `Lab` flows to `Episodes` and from there to `Issues`.

**Why two fact tables?** One episode can fail several checks. `Issues` has one row for each failed check, so we can count problems without counting episodes twice.

**Why filter in both directions between `Issues` and `Episodes`?** Without it, a click on "Too dark" would filter `Issues` but not `Episodes`. It is safe here because there is only one path between the tables.

## 5. Measures

| Measure | Meaning |
|---|---|
| `Episode Count` | Number of robot episodes. |
| `Clip Minutes` | Total length of the clips in minutes, as played on the DROID page. |
| `Median Clip Seconds` | Typical clip length. The median ignores a few very long clips. |
| `Episodes Previous Month` | Episodes one month earlier. |
| `Episodes MoM %` | Growth compared with the previous month. |
| `Episodes Running Total` | All episodes up to the current date. |
| `Usable Episodes` | Episodes that pass all six checks. |
| `Usable %` | Share of episodes that pass all six checks. |
| `Rework Episodes` | Episodes that fail at least one check. |
| `Issue Total` | Number of failed checks. One episode can fail more than one. |
| `Issue Rate` | Share of episodes that fail the selected check. Shows 0% if there is no problem. |
| `Average Idle Share` | Average share of the task time in which nothing in the picture moves. |
| `Average Start Delay` | Average time in seconds until something in the picture moves. |
| `Average Light Level` | Brightness of the brightest tenth of the picture, from 0 (black) to 255 (white). |
| `Quick Fix Episodes` | Failed episodes that only need a trim or a better text, no new recording. |
| `Usable % After Quick Fix` | Usable share after all quick fixes are done. |
| `Usable % All Labs` | The benchmark: usable share over all labs. |
| `Usable vs All Labs` | Difference to the benchmark. |
| `Lab Rank` | 1 = best lab. |
| `Task Combinations` | Number of action and object pairs that appear in the data. |
| `Coverage %` | Share of all possible action and object pairs that we have at least once. |
| `Selected Idle Limit` | The idle limit chosen in the slicer. 10% if nothing is chosen. |
| `Kept % at Limit` | Share of episodes we would keep with this idle limit. |
| `Headline` | One sentence that changes with the filters. |
| `Usable Color` | Bar color: 90% or more, 80% to 90%, below 80%. |

## 6. Three measures explained

**Usable %**

```dax
DIVIDE (
    [Usable Episodes],
    CALCULATE ( [Episode Count], REMOVEFILTERS ( 'Check' ) )
)
```

`REMOVEFILTERS ( 'Check' )` ignores a click on a check. Without it, a click on "Too dark" would keep only failed episodes and the result would always be 0%.

**Episodes Previous Month**

```dax
CALCULATE ( [Episode Count], DATEADD ( 'Date'[Date], -1, MONTH ) )
```

`CALCULATE` changes the filter. `DATEADD` moves the dates one month back. This needs a calendar table with every day of the year.

**Quick Fix Episodes**

```dax
VAR RecordAgain =
    CALCULATETABLE ( VALUES ( Issues[Episode Key] ), 'Check'[Fix Type] = "Record again" )
RETURN
    CALCULATE ( [Rework Episodes], NOT Episodes[Episode Key] IN RecordAgain )
```

First make a list of all episodes with at least one problem that needs a new recording. Then count the failed episodes that are not in this list.

## 7. Numbers to check after the first refresh

| Measure | Value |
|---|---|
| Episode Count | 1,000 |
| Usable % | 83.6% |
| Rework Episodes | 164 |
| Quick Fix Episodes | 104 |
| Usable % After Quick Fix | 94.0% |
| Coverage % | 57% |
