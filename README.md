# CE-397 Course Project

Simulates an electricity market on a realistic but fictional Texas grid for any day of 2016, and replays it on a map.

**New here? Start with [`TEAM_PLAN.md`](TEAM_PLAN.md).**

| To find | Go to |
|---|---|
| The goal, roles, dates and setup | [`TEAM_PLAN.md`](TEAM_PLAN.md) |
| How the pieces fit together | [`PIPELINE.html`](https://claude.ai/artifact/C86t8kSHP1e738PgxcU6hf) |
| What each new script must do | [`SCRIPT_BRIEFS.md`](SCRIPT_BRIEFS.md) |
| The technical record | [`PLAN.md`](PLAN.md) |
| The current map of the grid | `output/grid_map.html` (download it and open it in a browser) |

## Simulation and contingency workflow

The 24-hour optimizer is in `ERCOT-24h-Optimization/`. Keep the normal run as
the baseline, generate PTDF/LODF screening results with `shift_factors.py`, and
then validate the highest-ranked outages with `line_contingency_scenarios.py`.
Rebuild the map after those steps:

```bash
cd ERCOT-24h-Optimization
python shift_factors.py
python line_contingency_scenarios.py --count 3
cd ..
npm ci
npm run build
python source/grid_map.py
```

The rebuilt map has Voltage, Area, Shift factor (PTDF), and Outage consequence
(LODF rank) views. Its reference-hub panel lists the top screened outages and
distinguishes an optimal reoptimization from an infeasible OPF.

## Interactive market-replay demo

The map can replay precomputed 24-hour OPF runs: pick a scenario/contingency,
scrub the hour (or press Play), and color lines by **loading** or substations by
**LMP**.

```bash
# After simulation CSVs exist under ERCOT-24h-Optimization/
python source/build_demo_pack.py
npm ci
npm run build
python source/inject_demo_page.py
# Open output/grid_map.html
# Or live-reload while editing the UI:
npm run dev
```

## Invite two editors (this project only)

Push lives in the private mirror `bigenvironmentguy/CE-397_Course_Project` (or
set `DEMO_REPO`). Invite GitHub usernames:

```bash
./tools/invite_editors.sh teammate1 teammate2
```

To invite by **email**, open
https://github.com/bigenvironmentguy/CE-397_Course_Project/settings/access
→ **Add people** and paste their emails. Collaborators only get this repo.
