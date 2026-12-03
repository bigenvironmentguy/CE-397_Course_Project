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

## Live demo + auto-deploy

- **Live map:** https://lucasruda.works/ce397-demo/
- **Editor claim page:** https://lucasruda.works/ce397-invite/
- Push to `main` on `bigenvironmentguy/CE-397_Course_Project` triggers an automatic
  rebuild on this server (GitHub webhook → `tools/deploy_demo.sh`).

Allowed editor emails are listed in `tools/pending_editors.json`. They open the
claim page, enter their GitHub username, accept GitHub’s invite email, then push
to `main` to update the live demo.

```bash
./tools/invite_editors.sh githubuser1 githubuser2   # optional direct invite
```
