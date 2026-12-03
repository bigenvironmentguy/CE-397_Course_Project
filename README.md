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
