# _attempt_1 — first prototype (archived)

A complete first pass at the pipeline, built in one go on 2026-10-24: raw TAMU data → clean tables → our own DC-OPF → a full-year run → a nodal-price dashboard. It works, but its design was never reviewed step by step. It's kept here **for reference only**; the active work is the step-by-step rebuild described in `../_REBUILD.md`.

Nothing outside this folder depends on it. Don't extend it. If something here is worth keeping, rebuild it in the main codebase instead.

## Contents
| Path | What it is |
|---|---|
| `src/extract.py` | Raw TAMU files → the tables in `data/processed/` (14 consistency checks) |
| `src/dcopf.py` | DC optimal power flow in CVXPY (Clarabel); LMPs and line shadow prices from the constraint duals |
| `src/validate_snapshot.py` | Compares `dcopf.py` with pandapower on TAMU's snapshot case |
| `src/run_year.py` | Solves all 8,784 hours of 2016 |
| `src/build_dashboard.py` | Solves selected hours and splices the results into `web/template.html` |
| `web/` | Dashboard frontend (Leaflet map, layer toggles, constraint list, flowgates) |
| `data/processed/` | 7 clean CSVs + `DATA_DICTIONARY.md` (also the answer key for rebuild step 2.6) |
| `output/` | `dashboard.html`, `results.json`, year summaries (`year_area_*.csv`) |

## Running it
From the `grid-model` folder, with the `ce397` environment. The scripts read raw data from `../data/` and write only inside this folder.
```
python _attempt_1/src/extract.py            # rebuild data/processed/
python _attempt_1/src/validate_snapshot.py  # 6 checks vs pandapower
python _attempt_1/src/run_year.py area      # ~12 min
python _attempt_1/src/build_dashboard.py    # output/dashboard.html
```

## Choices made here that the rebuild may revisit
- **Load model** -> each area's hourly total split across its buses in snapshot proportions (`load_mode="area"`), because TAMU's per-bus series overload about 100 radial buses.
- **Line limits** -> soft limits: overload allowed at a $5,000/MWh penalty instead of the hour being infeasible.
- **Generators** -> all units available with minimum output 0 (no unit commitment; TAMU has no ramp or start-up data).
- **Map** -> substations as dots, parallel circuits drawn as one corridor line, Esri basemap tiles.
