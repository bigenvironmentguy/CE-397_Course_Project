# CE-397 Team Plan

**Read this first.** It says what we're building, who does what, and by when.

## What we're building

Pick any day of 2016, and our platform simulates how an electricity market on a realistic but fictional Texas grid behaves that day. A map then replays the day, showing prices, overloaded lines and unused wind and solar changing over time.

We present on **December 2**. If time remains, we also try to predict congestion.

## How it fits together

**[Open the pipeline drawing](https://claude.ai/artifact/C86t8kSHP1e738PgxcU6hf)** for the full picture. In short:

```text
Done   TAMU's files → read_files.py → build_tables.py → checks.py → network.py → five clean tables
Done   five clean tables → grid_map.py → map of the grid

B      TAMU's hourly files → time_series.py → the chosen day's demand, wind and solar
B      clean tables + that day → area_model.py (8 regions) or full_model.py (2,000 points)
A      dc_opf.py (solves one hour) → run_market.py (repeats for 24 hours) → results
C      answer_key.py + results → compare_results.py (are we right?)
C      results → map replay → December 2 demo
```

## Pick a role

| Role | What you own | In plain words |
|---|---|---|
| **A: Market engine** | `dc_opf.py`, `run_market.py` | Solve the market and explain the prices |
| **B: Grid and data** | `time_series.py`, `area_model.py`, `full_model.py` | Prepare each hour's inputs |
| **C: Proof and display** | `answer_key.py`, `compare_results.py`, map replay, leading the slides | Prove the results are right and show them |

What each script must do is in [`SCRIPT_BRIEFS.md`](SCRIPT_BRIEFS.md). Read only your role's part. How you write it is up to you.

## Dates

We meet every Friday to review what's done and agree on what's next.

| Date | By then |
|---|---|
| **Fri Nov 13** (meeting) | Everyone is set up, roles are picked, and the shared table formats are agreed |
| **Fri Nov 20** (meeting) | **A:** `dc_opf.py` passes its 3-point test. **B:** `time_series.py` and `area_model.py` work. **C:** `answer_key.py` works and sample results exist. Team settles the open items in the briefs |
| **Fri Nov 27** (no meeting, post a written update) | **A:** 8-region model runs a full day. **B:** `full_model.py` works. **C:** `compare_results.py` works and the map replays the sample results |
| **Mon Nov 30** | The full grid runs a whole day, the map replays it, the slides are finished, and we rehearse |
| **Wed Dec 2** | Present |

## Get set up

You only do this once. You need [Miniconda](https://docs.conda.io/projects/miniconda/) and [Git](https://git-scm.com/downloads). Then run these lines in a terminal:

```bash
git clone https://github.com/rafaa-t/CE-397_Course_Project.git
cd CE-397_Course_Project
conda env create -f environment.yml
conda activate ce397
python source/network.py
python source/grid_map.py
```

**It worked if** both runs end with no ✗ and print `All checks passed.`, and `output/grid_map.html` opens in your browser as a map of Texas.

## Working together

- **Everyone starts at once.** You don't need to wait for anyone. Use small made-up tables until the real ones exist.
- **Keep to the shared table formats.** They are what let our pieces join up. Want to change one? Raise it with the team first.
- **Change only the files you own,** and ask the owner about anything else.
- **Save your work on your own branch.** Start one with `git switch -c your-script-name`, then open a pull request into `main` when it's ready.

## Five words you'll hear

| Word | Meaning |
|---|---|
| Node | A point on the grid where power enters or leaves |
| Dispatch | How much each power plant produces |
| DC-OPF | The calculation that finds the cheapest dispatch within every limit, and sets the prices. This is our market |
| Congestion | A line is full, so cheaper power can't get through and prices differ by location |
| Curtailment | Wind or solar that was available but went unused |
