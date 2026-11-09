# _REBUILD — Grid map from the ground up

> **Superseded on 2026-10-25 by `PLAN.md`**, which carries over everything still valid. Kept only as a record; don't follow it.

Handoff for rebuilding the grid model one step at a time, starting with a map of the bare TAMU synthetic grid.
Last updated 2026-10-25. **Superseded by `PLAN.md`.** Final position: notebook phase done through step 2.5a.

---

## 0. How to use this file

- **This file is the single source of truth for the rebuild.** Read it in full at the start of every rebuild session.
- **Ignore `_ROADMAP.md` for now.** Don't read it, follow it, or edit it. It describes the bigger project (congestion prediction, DC-OPF, prices), which is paused until the map is done.
- **Update the progress tables (section 5) at the end of each session** so the next session starts from the right step.

---

## 1. Goal and scope

**Goal:** a standalone HTML map of the TAMU ACTIVSg2000 synthetic Texas grid, built only from the two files that describe the grid. Every substation, line, transformer and generator sits in the right place, and its attributes are one click away. The purpose is to understand the grid before running any optimization on it.

| In scope (MVP) | Out of scope for now |
|---|---|
| Substations, buses, lines, transformers, generators, areas, zones, flowgates | Hourly time series (load, wind, solar) |
| Voltage, ratings, reactance, capacity, fuel, location | DC-OPF, LMPs, shadow prices, congestion |
| A side panel with grid counts and capacity summaries | TAMU's snapshot hour as a map layer (its columns may sit in the tables, but nothing displays them) |
| One command that rebuilds the map from the raw files | What-if controls, outages, N-1, the year run |

---

## 2. Ground rules

- **No git commits.** The repo is shared with the team; commits are made by hand outside these sessions.
- **Don't touch `_ROADMAP.md`.**
- **Never edit or delete raw TAMU files** in `data/ACTIVSg2000/` or `data/Time_Series/`.
- **`_attempt_1/` stays untouched** (see section 4.3). It's a reference and an answer key, not something to extend. Nothing in the rebuild imports from it or writes into it.
- **No personal details in repo files.** This repo is team-facing.
- **Verify against files and installed packages, not memory.** Earlier sessions caught several wrong assumptions this way.
- **Environment:** conda env `ce397` (Python 3.13), `~/miniconda3/envs/ce397/bin/python`. Installed: `pandas`, `matpowercaseframes 2.1.1`, `pandapower 3.5.6`, `cvxpy 1.9.3`. Node.js is **not** installed. Install packages only after asking.

---

## 3. Working method

- **Stages 1–3, up to step 2.4: the person rebuilding typed every line**, with Claude giving hints, method names, expected outputs and checks.
- **From step 2.5 on (changed 2026-10-25): Claude provides the code**, one cell at a time. For each cell: which file and where to put it, the snippet, an explanation of its syntax and meaning, expected outputs and checks. The person rebuilding pastes it, reads it, may rename things for readability (5.1), runs it and saves. Claude then verifies the saved notebook, as before. Claude tests each snippet against the data before giving it.
- **Stage 4 (frontend): Claude writes it**, one piece at a time, and the person rebuilding reviews each piece before the next.
- **One step at a time.** After each step: run, save the notebook, and check the outputs against the expected values in this file. Only then start the next step. Never batch several steps.
- **Claude verifies by reading the saved notebook** (`.ipynb` as JSON: source, execution counts, outputs) rather than trusting a summary. Unsaved notebooks show `exec=None` and no outputs, so save first (Cmd+S).
- **Explain syntax when asked**, with a small runnable toy example and the long-form (loop) version of any one-liner.
- **Each step lists:** its goal, the input → output, the checks with exact expected values, and the new Python concepts involved.

---

## 4. Files

### 4.1 Raw inputs (the only two files the map uses)
| File | Release | What it gives the map |
|---|---|---|
| `data/ACTIVSg2000/case_ACTIVSg2000.m` (660 KB) | MATPOWER, **Aug 9 2018 (canonical)** | Electrical data: buses (voltage, area, zone), branches (reactance, rating), generators (limits, cost), fuel |
| `data/ACTIVSg2000/Misc/ACTIVSg2000.aux` (6.3 MB) | PowerWorld text export, **Feb 3 2018 (older)** | Map data: substation coordinates and names, bus → substation, circuit numbers, line vs transformer, unit numbers, area/zone names, the 16 flowgates |

When the two disagree, **the `.m` wins** (124 line ratings and 410 cost curves differ between releases). Take only fields from the `.aux` that the `.m` lacks, and check that shared fields agree.

Other raw files (`data/Time_Series/*.csv`, `scenarios_ACTIVSg2000.m`, `contab_ACTIVSg2000.m`) are not used by the map.

### 4.2 Rebuild files (being built)
| File | Stage | Status |
|---|---|---|
| `notebooks/01_load_case.ipynb` | 1 | Done |
| `notebooks/02_read_aux.ipynb` | 2 | In progress |
| `notebooks/03_map_geometry.ipynb` | 3 | Not started |
| `src/network.py` | 2.6 | Not started |
| `src/grid_map.py` | 3 + 5 | Not started |
| `web/grid_map/template.html`, `grid_map.js`, `styles.css` | 4 | Not started |
| `output/grid_map.json`, `output/grid_map.html` | 3.8, 5 | Not started |

### 4.3 `_attempt_1/`: the first prototype (archived; reference only)
An earlier session built the whole pipeline at once. All of it was moved into `_attempt_1/` on 2026-10-25 so the two designs never mix; see `_attempt_1/README.md`. The main codebase folders (`src/`, `web/`, `output/`, `data/processed/`) belong to the rebuild alone; they don't exist yet, and the rebuild creates each one when it first needs it.

| File | Use during the rebuild |
|---|---|
| `_attempt_1/src/extract.py` | Its `build_tables()` is a reference for stage 2. Don't modify it |
| `_attempt_1/data/processed/{substations,buses,branches,generators,interfaces}.csv` + `DATA_DICTIONARY.md` | **The answer key and target schema for step 2.6.** The rebuilt tables must equal these |
| `_attempt_1/data/processed/load_hourly.csv`, `renewables_hourly.csv` | Not used by the map |
| `_attempt_1/src/dcopf.py`, `validate_snapshot.py`, `run_year.py`, `build_dashboard.py`, `_attempt_1/web/`, `_attempt_1/output/` | The price dashboard, paused. Not part of the rebuild |

---

## 5. Progress

### 5.1 Decisions already made
| Decision | Choice |
|---|---|
| What is a dot on the map | **A substation** (1,250). The buses in a substation share its coordinates |
| Transformers | Not drawn as lines (both ends are in one substation); the substation gets a **square** marker instead of a circle |
| Line color / width | **Color = voltage** (from `BASE_KV` of the end buses); **width = rating** (`RATE_A`) |
| TAMU snapshot hour | Not displayed in the MVP |
| IDs | `bus_number`, `substation_id`, `area_id`, `zone_id`, `interface_id` = TAMU's own numbers; `branch_id`, `gen_id` = **0-based row position in the `.m`** |
| Fuel names | `ng` is renamed `gas`; the others keep their names (`coal`, `nuclear`, `hydro`, `wind`, `solar`) |
| **Naming convention** (decided 2026-10-25) | **Readable full words; abbreviate only where it's really needed.** Raw `.aux` tables end in `_aux` (`buses_aux`, `gen_aux`, `xfrms_aux`, …). Output columns use full words: `bus_number`, `bus_name`, `voltage_kv`, `latitude`, `longitude`. Units stay as suffixes (`_kv`, `_mw`), and established IDs keep `_id`. **The rebuild's names take precedence over `_attempt_1`'s**: where they differ, rename the answer key's columns before comparing (see 6.6). For steps 2.5+, choose the full-word names at the start of each step and record the mapping in that step's "Target columns" |

### 5.2 Stage 1: read the `.m` (`notebooks/01_load_case.ipynb`), ✅ done
| Step | Done | Result |
|---|---|---|
| 1.1 Fix the path | ✅ | `Path("../data/ACTIVSg2000/case_ACTIVSg2000.m")` (paths are relative to `notebooks/`) |
| 1.2 Read with `CaseFrames` | ✅ | `cf.bus` (2000, 17), `cf.gen` (544, 25), `cf.branch` (3206, 21), `cf.gencost` (544, 7) |
| 1.3 Read the fuel block | ✅ | `mpc.genfuel` cut out with two `.split()`s, then `re.findall(r"'([^']*)'", block)` → 544 fuels; `cf.gen["fuel"]` = ng 367 · wind 87 · coal 39 · hydro 25 · solar 22 · nuclear 4 |

Notes on the notebook: cells 0–1 also load the case with pandapower (the future DC-OPF answer key, not needed for the map). The saved file has no outputs for most cells; re-run them to see the results.

### 5.3 Stage 2: read the `.aux` and combine (`notebooks/02_read_aux.ipynb`), 🔶 in progress
| Step | Done | Result |
|---|---|---|
| 2.1 Read the layout by eye | ✅ | Each section: `DATA (Name, [col, …])` header (may wrap) → `{` → one record per line → `}`. Values separated by spaces, text in `"double quotes"`, `""` = empty. A plain `.split()` breaks 795 of 1,250 substation lines (spaces inside names) |
| 2.2 `Substation` → table | ✅ | `substations`: (1250, 8). Latitude 25.9131–35.830763, longitude −104.624514 to −94.367277. All values arrive as text |
| 2.3 `read_aux_section(text, name, which=1)` | ✅ function written | `read_aux_section(text, "Substation").equals(substations)` → `True` |
| 2.3 finish: read the other sections | ✅ | Cell 7: all 9 tables stored with the `_aux` names of 6.1; every shape matches |
| 2.4a Load `.m`, fix dtypes | ✅ | Cell 8 loads `cf`. Cell 9 converts the keys to `int` and `BusNomVolt`, `Latitude`, `Longitude` to `float`. **`BASE_KV` stays `float`**: `astype(int)` turned 13.8/13.2 kV into 13 on 299 buses (caught and fixed) |
| 2.4b Two merges | ✅ | Cell 10: trim to `new_buses_aux` (6 cols) / `new_subs_aux` (3 cols), then `result_1` (2000, 23) → `result_2` (2000, 25), with `validate=` one_to_one / many_to_one. Trimming first avoids `Latitude_x`/`_y` clashes |
| 2.4c Merge + agreement checks | ✅ | Cell 11: no missing `BusNum`/`Latitude`, `BUS_I == BusNum`, 1,250 substations; area, zone, kV mismatches all 0 |
| 2.4d Build `buses` | ✅ | Cells 12–14: `AreaNum`/`ZoneNum` → `int` **before** `set_index` (text keys make `.map` return all `NaN`), `area_lookup`/`zone_lookup`, rename to the full-word names (5.1), add `area`, `zone`, `is_slack`, round, keep 12 columns. Output (2000, 12), 0 missing, slack `[7098]`. **Notebook 02 is final for step 2.4** |
| 2.4e Remaining checks | ✅ (verified outside the notebook) | Claude ran the identical code: 984 one-bus substations, max 16; voltage counts as in 6.2; equals `_attempt_1/data/processed/buses.csv` once its columns are renamed (6.6). The notebook runs this comparison in step 2.6 |
| 2.5a Branches | ✅ | Cells 15–19: stack `.aux` lines + transformers (`LineR:1`/`LineX:1` renamed), number pair repeats, merge on (from, to, repeat), build `branches` (3206, 13). All match checks 0; 124 rating differences as expected. Equals the answer key (verified outside the notebook) |
| 2.5b Generators, 2.5c flowgates | ➡️ moved to the scripts | Not done in the notebook; the recipes are in `PLAN.md` 5.3 |
| 2.5d Substations table | ➡️ moved to the scripts | Missing from the original plan: `substations.csv` (answer-key columns `substation_id, name, lat, lon`) is one of the five CSVs. Built from `subs_aux` in one small cell |
| 2.6 Save CSVs, write `src/network.py` | ➡️ | Redesigned as four scripts: see `PLAN.md` section 5 |

### 5.4 Stages 3–5 ⬜ not started

---

## 6. The steps, start to finish

### Stage 2 (remaining): combine the two files into 5 clean tables

#### 6.1 Step 2.3 (finish): read every needed section
**Goal:** call the function once per section and keep each result.
**Input → output:** `text` (the `.aux` as one string) → 8 DataFrames, all values still text.

**Naming convention:** every raw `.aux` table ends in `_aux`. The combined tables built from them (`buses`, `branches`, `generators`, `interfaces`) don't. Column names use full words (see 5.1).

| Call | Store as | Expected `.shape` | What it holds |
|---|---|---|---|
| `read_aux_section(text, "Substation")` | `subs_aux` | (1250, 8) | Same as `substations` from step 2.2 |
| `read_aux_section(text, "Bus")` | `buses_aux` | (2000, 36) | `BusNum`, `BusName`, `SubNum`, … Coordinates are in `Latitude:1`/`Longitude:1`; plain `Latitude`/`Longitude` are **empty** in this section |
| `read_aux_section(text, "Gen")` | `gen_aux` | (544, 62) | `BusNum`, `GenID` (unit number at the bus), `GenFuelType`, … |
| `read_aux_section(text, "Branch")` | `lines_aux` | (2345, 55) | `BusNum`, `BusNum:1`, `LineCircuit`, `BranchDeviceType` = `Line` |
| `read_aux_section(text, "Branch", which=2)` | `xfrms_aux` | (861, 76) | Same first columns; `BranchDeviceType` = `Transformer` |
| `read_aux_section(text, "Area")` | `area_aux` | (8, 21) | `AreaNum`, `AreaName` |
| `read_aux_section(text, "Zone")` | `zone_aux` | (28, 6) | `ZoneNum`, `ZoneName` |
| `read_aux_section(text, "Interface")` | `interfaces_aux` | (16, 23) | `IntNum`, `FGName`, `FGLimA` (MW limit) |
| `read_aux_section(text, "InterfaceElement")` | `interf_elems_aux` | (16, 4) | `FGName`, `IntElementDesc:1` like `"AREA 7 8"` |

**Concepts:** reusing a function; `which` for a section name that appears twice.
**Why the marker ends with a comma:** `"DATA (Interface,"` matches only `Interface`; without the comma it also matches `InterfaceElement`.

#### 6.2 Step 2.4: one bus table with coordinates
**Goal:** every bus with its voltage, area, zone **and** substation coordinates.
**Input → output:** `cf.bus` (stage 1) + `buses_aux` + `subs_aux` → `buses`.

How to proceed:
1. Load the `.m` in this notebook too: copy the `CaseFrames` cell from stage 1.
2. Convert key columns from text to numbers: `BusNum` and `SubNum` → `int`; `Latitude`/`Longitude` → `float`. In `cf.bus`, `BUS_I` is a decimal (`1001.0`) → `int`.
3. Join `cf.bus` to `buses_aux` on bus number (`BUS_I` ↔ `BusNum`), then to `subs_aux` on `SubNum`, using `pd.merge(left, right, left_on=…, right_on=…, how="left")`.
4. Keep and rename only the needed columns. Map `area_id` → area name and `zone_id` → zone name with `.map()` on a lookup built from `area_aux`/`zone_aux`.

**Target columns** (full-word names per 5.1; same content and order as `_attempt_1/data/processed/buses.csv`):
`bus_number, bus_name, voltage_kv, area_id, area, zone_id, zone, substation_id, is_slack, load_snapshot_mw, latitude, longitude`
- `bus_number` = `BUS_I`; `bus_name` = `.aux` `BusName`; `voltage_kv` = `BASE_KV`; `area_id` = `BUS_AREA`; `zone_id` = `ZONE`; `substation_id` = `SubNum`
- `is_slack` = `BUS_TYPE == 3`; `load_snapshot_mw` = `PD`
- `latitude`/`longitude` = the substation's, rounded to 6 decimals
- Rename map to the answer key's names: `bus_num`→`bus_number`, `name`→`bus_name`, `kv`→`voltage_kv`, `lat`→`latitude`, `lon`→`longitude`

**Checks**
| Check | Expected |
|---|---|
| Rows | 2,000 (a join must not add or drop rows) |
| Missing `latitude`/`longitude` | 0 |
| `.aux` `AreaNum` ≠ `.m` `BUS_AREA` | 0 rows |
| `.aux` `ZoneNum` ≠ `.m` `ZONE` | 0 rows |
| `.aux` `BusNomVolt` vs `.m` `BASE_KV` differ by > 0.01 | 0 rows |
| Slack buses | exactly 1: bus 7098 |
| Distinct substations used | 1,250 |
| Buses per substation | 984 substations have 1 bus; the largest has 16 |
| Bus voltages (kV) | 115: 826 · 161: 453 · 13.8: 278 · 230: 152 · 500: 120 · 18: 96 · 13.2: 21 · 20: 20 · 24: 20 · 22: 14 (the low ones are generator terminals) |

**Concepts:** dtypes and `.astype`, `pd.merge` (left join), selecting and renaming columns, `.map()` lookups, boolean comparisons.

#### 6.3 Step 2.5a: one branch table
**Goal:** every line and transformer with reactance, rating, circuit number and type.
**Input → output:** `cf.branch` + `lines_aux` + `xfrms_aux` → `branches`.

**The hard part:** 957 rows share a bus pair with another row (parallel circuits; 419 groups). The bus pair alone doesn't identify a circuit, so match by "the nth time this pair appears":
1. Stack `lines_aux` and `xfrms_aux` (`pd.concat`), keeping `BusNum`, `BusNum:1`, `LineCircuit`, `BranchDeviceType`.
2. In the `.aux` table, sort by (from, to, circuit) and number repeats within each pair with `groupby([...]).cumcount()` (0, 1, 2, …).
3. Number repeats in the `.m` table the same way, keeping its row order.
4. Merge on (from, to, nth).

`.m` and `.aux` list every pair in the **same orientation** (same from/to), so no flipping is needed. This matching was verified: all 3,206 rows match, and resistance and reactance agree on every one. Parallel circuits never differ in reactance; 6 groups differ in resistance, rating or type, and all 6 match in the right order (3019–3018, 4010–4009, 7188–7187 by resistance; 7161–7292 is 1 transformer + 3 lines; 7188–7255 and 4030–4028 by rating). **Column-name quirk:** the line section calls resistance/reactance `LineR`/`LineX`, and the transformer section calls them `LineR:1`/`LineX:1`; rename before stacking. `RATE_A` vs `.aux` `LineAMVA` differ on 124 branches (the two releases), as expected.

**Target columns** (the answer key `_attempt_1/data/processed/branches.csv` uses these names. Choose full-word versions at the start of the step, per 5.1, and record the rename map here):
`branch_id, name, from_bus, to_bus, circuit, type, r_pu, x_pu, b_pu, tap, rate_mw, in_service, pf_snapshot_mw`
- `branch_id` = 0-based `.m` row; `name` = `"{from}-{to} ckt {circuit}"`, e.g. `1001-1064 ckt 2`
- `type` = `"line"` / `"transformer"` (lower case)
- `r_pu, x_pu, b_pu, tap, rate_mw` = `BR_R, BR_X, BR_B, TAP, RATE_A`; `in_service` = `BR_STATUS == 1`; `pf_snapshot_mw` = `PF`

**Checks**
| Check | Expected |
|---|---|
| Rows | 3,206 |
| Every row matched to a circuit | yes (no missing `circuit`) |
| `type` counts | line 2,345 · transformer 861 |
| `type == "transformer"` ⇔ `tap != 0` | true for every row |
| Circuit numbers | 1: 2,667 · 2: 420 · 3: 83 · 4: 23 · 5: 5 · 6: 3 · 7: 2 · 8: 2 · 9: 1 (total 3,206) |
| Line voltages | 115 kV: 1,308 · 161: 669 · 230: 210 · 500: 158 |
| Ratings by voltage (lines, median) | 115: 221 · 161: 251 · 230: 548 · 500: 2,020 MW |
| Same-voltage transformers | 14 (regulating transformers, e.g. 115/115 kV) |

**Concepts:** `pd.concat`, `sort_values`, `groupby().cumcount()`, multi-column merge, f-strings over columns.

#### 6.4 Step 2.5b: one generator table
**Goal:** every unit with location, fuel, capacity and unit number.
**Input → output:** `cf.gen` + fuel (stage 1) + `cf.gencost` + `gen_aux` → `generators`.

- **Same row order** in `.m` and `.aux` (verified), so `GenID` attaches by position.
- **Gotcha:** for wind and solar, the `.m` pins `PMAX = PMIN = PG` (the snapshot output). Their **nameplate is in the `APF` column**. So for wind/solar: `p_min_mw = 0`, `p_max_mw = APF`; for all others: `PMIN`, `PMAX`.

**Target columns** (the answer key `_attempt_1/data/processed/generators.csv` uses these names. Choose full-word versions at the start of the step, per 5.1, and record the rename map here):
`gen_id, bus_num, unit_id, fuel, in_service, p_min_mw, p_max_mw, p_snapshot_mw, c2, c1, c0`
- `unit_id` = `GenID`; `in_service` = `GEN_STATUS == 1`; `p_snapshot_mw` = `PG`; `c2, c1, c0` from `cf.gencost`

**Checks**
| Check | Expected |
|---|---|
| Rows | 544 |
| `.aux` `BusNum` order == `.m` `GEN_BUS` order | true |
| Capacity by fuel (sum of `p_max_mw`) | gas 63,810 · coal 14,502 · wind 12,574 · nuclear 5,139 · hydro 2,603 · solar 782 MW; **total 99,410 MW** |
| In service (snapshot) | 432 |
| Unit IDs | mostly 1 (485 units); up to several per bus |

**Concepts:** `np.where` (choose a value per row), attaching columns by position.

#### 6.5 Step 2.5c: flowgates, and area/zone names
**Goal:** the 16 TAMU flowgates with their two areas and MW limit.
**Input → output:** `interfaces_aux` + `interf_elems_aux` + `area_aux` → `interfaces`.

- `IntElementDesc:1` reads like `"AREA 7 8"`: split it to get `from_area_id = 7`, `to_area_id = 8`.

**Target columns** (the answer key `_attempt_1/data/processed/interfaces.csv` uses these names. Choose full-word versions at the start of the step, per 5.1, and record the rename map here), sorted by `interface_id`:
`interface_id, name, from_area_id, from_area, to_area_id, to_area, limit_mw`

**Checks**
| Check | Expected |
|---|---|
| Rows | 16 |
| Limits | 561 (Far West–North) to 18,450 MW (East–North Central) |
| Areas | 1 Far West · 2 North · 3 West · 4 South · 5 North Central · 6 South Central · 7 Coast · 8 East |

#### 6.6 Step 2.6: save the tables and promote the code to a script
**Goal:** the five CSVs on disk, produced by one command.

1. **Compare in the notebook first.** For each table, rename the answer key's columns to the rebuild's names (the rename map in each step's "Target columns"), then compare: `key = pd.read_csv("../_attempt_1/data/processed/buses.csv").rename(columns={"bus_num": "bus_number", …})`, then `pd.testing.assert_frame_equal(buses, key, check_dtype=False)`. Silence means equal; an error lists the differences.
2. **Then write `src/network.py`.** It holds the functions from notebooks 01–02 (`read_aux_section`, the fuel reader, the table builders) and a `main()` that writes `data/processed/{substations,buses,branches,generators,interfaces}.csv`. Run with `python src/network.py` from the `grid-model` folder (paths relative to the script, e.g. `Path(__file__).resolve().parents[1]`).
3. **Checks the script itself should run** before writing: the counts and the zero-mismatch checks above, stopping with an error if any fails.

**Concepts:** `assert_frame_equal`, moving notebook code into a `.py` file, `if __name__ == "__main__":`, writing CSVs (`to_csv(index=False)`).

**Note:** `data/processed/` doesn't exist yet; `network.py` creates it (`mkdir(parents=True, exist_ok=True)`). A `DATA_DICTIONARY.md` for the rebuilt tables comes later; `_attempt_1/data/processed/DATA_DICTIONARY.md` can be the starting point.

---

### Stage 3: decide what the map draws (`notebooks/03_map_geometry.ipynb`, then `src/grid_map.py`)
The CSVs describe the grid electrically; the map needs it described geometrically. Input for every step: the five CSVs (read with `pd.read_csv`).

| Step | Goal | Expected result |
|---|---|---|
| **3.1 Place every branch** | Add the substation of each end (`from_sub`, `to_sub`) via the bus table | 3,206 branches, each with two substations |
| **3.2 Inside vs between** | `internal` = both ends in one substation | **860 internal**, all transformers; **2,346 between substations**: 2,345 lines + **1 transformer**. That one is the 115/115 kV transformer `7161-7292` linking HOUSTON 5 and HOUSTON 69 (about 3 km apart), so draw it as a line |
| **3.3 Corridors** | Group between-substation branches by unordered substation pair (min, max); keep voltage, total rating, circuit count, branch ids | **1,890 corridors**. Circuits per corridor: 1 → 1,535 · 2 → 291 · 3 → 42 · 4 → 15 · 5 → 4 · 6, 8, 9 → 1 each |
| **3.4 Substation markers** | Per substation: name, lat/lon, voltage levels, area, zone, buses, has-transformer flag | 1,250 markers; **266 substations contain a transformer** (square marker) |
| **3.5 Generator markers** | Group units by (substation, fuel): total capacity, unit count | **188 groups at 188 substations** (each generating substation has one fuel). Capacities add to 99,410 MW |
| **3.6 Area ties and flowgates** | `tie` = branch whose two ends are in different areas; assign each tie to its flowgate by area pair | **131 tie lines** across 15 area pairs, all covered by a flowgate. **North Central–South has 0 ties**: TAMU defines it, but no branch connects areas 5 and 4. Ties per flowgate: Far West–North 3 · Far West–West 14 · North–West 4 · North–North Central 22 · South–West 4 · South–South Central 15 · North Central–West 10 · North Central–South 0 · North Central–South Central 6 · South Central–West 9 · Coast–South 6 · Coast–South Central 11 · Coast–East 7 · East–North 1 · East–North Central 13 · East–South Central 6 |
| **3.7 Summary numbers** | Counts; capacity by fuel and by area; flowgate limits; optionally snapshot load by area for scale | Capacity by area (MW): Far West 5,552 · North 5,936 · West 6,159 · South 8,790 · North Central 17,956 · South Central 17,047 · Coast 26,553 · East 11,416 |
| **3.8 Write JSON** | Everything the page shows → `output/grid_map.json` (`json.dump`) | `json.load` reads it back without error, with the same counts as 3.3–3.7 |

**Concepts:** `groupby().agg()`, building dicts and lists for JSON, `np.minimum`/`np.maximum` for unordered pairs, `json`.

When the notebook reproduces these numbers, move the code into `src/grid_map.py` (steps 3.1–3.8 + stage 5).

---

### Stage 4: the frontend (`web/grid_map/`), written by Claude, reviewed piece by piece
The page only draws. No calculation happens in JavaScript.

| Piece | Content |
|---|---|
| 4.1 `template.html` | Layout: header, map, side panel; placeholders for the CSS, JS and JSON |
| 4.2 Base map | Leaflet (`unpkg.com/leaflet@1.9.4`), canvas renderer, keyless basemap tiles (Esri light/dark gray canvas; CARTO tiles now require an API key) |
| 4.3 Transmission layer | 1,890 corridors colored by voltage (500 / 230 / 161 / 115 kV), width by rating; 1,250 substation dots (circle, or square if it holds a transformer) |
| 4.4 Generators layer | One marker per (substation, fuel) group: shape and color by fuel, size by capacity |
| 4.5 Areas layer | Substation dots colored by area; tie lines highlighted; flowgate list |
| 4.6 Popups | Substation: name, area, zone, buses with kV, transformers (kV pair, rating, reactance), generators. Corridor: each circuit with kV, rating, reactance |
| 4.7 Side panel | Grid counts, capacity by fuel and by area, 16 flowgates with limits and tie counts, legend |
| 4.8 Styling | Light and dark themes; works on a laptop screen; colorblind-safe palette with shapes as a second cue for fuel |

Design notes carried over from the `_attempt_1` dashboard: draw substations, not buses; one line per corridor; a custom square marker on the canvas renderer for transformer substations; text labels from substation names (bus numbers are meaningless to a reader).

### Stage 5: build (`src/grid_map.py`, final step)
- Read `web/grid_map/template.html`, insert `styles.css`, `grid_map.js` and the JSON into its placeholders, and write **`output/grid_map.html`**.
- Python does all calculation; the build step only splices text. No Node.js needed.
- The result is one file that opens in any browser (internet needed only for the map tiles and Leaflet).

---

## 7. MVP acceptance checklist

- [ ] `python src/network.py && python src/grid_map.py` rebuilds everything from the two raw files
- [ ] `src/network.py`'s five CSVs equal the ones in `_attempt_1/data/processed/` (after renaming columns to the rebuild's names)
- [ ] All 1,250 substations sit inside Texas, at their `.aux` coordinates
- [ ] The 500 kV backbone is visibly distinct from the 230 / 161 / 115 kV networks
- [ ] Generators toggle on and off; fuel is readable by both color and shape
- [ ] Clicking a substation or line shows its attributes from the tables
- [ ] The side panel totals match section 6 (99,410 MW capacity; 16 flowgates; 1,890 corridors)
- [ ] Basic questions can be answered from the map alone: where the wind is vs where the load is; which areas are joined by weak flowgates (e.g. Far West–North, 561 MW over 3 ties)

---

## 8. After the MVP (not now)

1. TAMU's snapshot hour as an optional layer (load per substation, TAMU's own AC flows).
2. Rebuild the DC-OPF on this grid, step by step, validated against pandapower.
3. Revisit `_ROADMAP.md`.

---

## 9. Reference: data facts verified so far

- **Counts:** 2,000 buses (numbered 1001–8160, not consecutive) · 1,250 substations · 3,206 branches (2,345 lines + 861 transformers) · 544 generators · 8 areas · 28 zones · 16 flowgates · slack bus 7098 · `baseMVA` 100.
- **`CaseFrames` quirks:** `cf.bus` is indexed by bus **name**; the number is in `BUS_I` as a float. `cf.gen` and `cf.branch` are indexed from 1. `genfuel`/`gentype` are **not** read (there's no attribute), so fuel comes from the raw text.
- **`.aux` quirks:** all values are text; `shlex.split` is needed (spaces inside quoted names); headers can wrap onto a second line; `Branch` appears twice (lines, then transformers); bus coordinates are in `Latitude:1`/`Longitude:1`.
- **Ratings (`RATE_A`)** range 19–4,352 MW, never 0; `rateB`/`rateC` are empty. No phase shifters; every branch is in service.
- **Parallel circuits** are real (957 rows, 419 groups): never deduplicate them.
- **Transformer taps** are 1 (nominal) on all 861 transformers and 0 on all lines.
