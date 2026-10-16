# ACTIVSg2000 Roadmap — Testing the Congestion-Prediction Idea

> **What this file is:** the complete, ordered checklist for testing our CE-397 project idea (predicting grid congestion) on the TAMU ACTIVSg2000 synthetic Texas grid, written so a fresh session can pick up exactly where the last one stopped.
> **How to use it:** work top to bottom; tick `[ ]` → `[x]` as you go. Each step gives the **goal**, **what to look up**, **hints**, and **how to know it worked**. Code is deliberately *not* written out — you build it from the docs.
> Created 2026-10-14. 🔲 = not yet verified (same meaning as the rest of the course folder).

---

## ⚠️ For the AI continuing this work — read this section first

### Mandatory start-of-session procedure
This file may be **out of date**: Rafael keeps working between sessions and may not have updated it. Before you answer anything, rebuild the true current state from the files on disk.

1. **Read this whole file** -> it is the plan, the verified facts and the decisions made so far
2. **Scan the project folder** `Project/grid-model/` (recursively, skipping `.DS_Store` and `.ipynb_checkpoints`)
   - List every file and folder; compare with the layout in Section 1 → note anything **new, renamed or missing**
3. **Read every notebook** in `notebooks/` — cell **source and saved outputs**, including error tracebacks
   - Notebooks are JSON; parse them (e.g. Python `json.load`) rather than dumping raw text
   - Use each cell's `execution_count` and its outputs to see how far each notebook actually ran
4. **Check `results/`** (if it exists) -> which CSVs exist, their row counts and date ranges
5. **Reconcile** -> compare what you found with Section 2 ("Where you left off") and the `[ ]`/`[x]` checkboxes
   - Work out the real current phase and step from the code, not from this file
6. **Tell Rafael what changed** in 2–4 bullets before continuing (e.g. "Cell 2 now loads the grid; Step 1.3 started")
   - If code contradicts a fact in Section 1, say so: either the fact or the code is wrong; don't silently pick one
7. **Update this file** before the session ends (see "Keeping this file current" below)

### Who you're working with
- **Rafael** -> senior civil engineering student at UT Austin (energy systems focus)
- **Job** -> part-time Commercial Analyst at an ERCOT IPP (solar-only portfolio); knows ERCOT markets (LMPs, CRRs, DART, congestion) from the trading side
- **Coding background** -> **none**; learning Python through this project, a little at a time
- **Course** -> CE-397 Energy System Operation & Optimization, Prof. Javad Mohammadi, Fall 2026
- **Course folder** -> parent of `Project/`; its own `_OVERVIEW.md` (course facts) and `_CONVENTIONS.md` (folder rules) exist. Files starting with `_` are Claude-maintained

### Project context
- **Team** -> 3 students; ISO = **ERCOT**
- **Topic** -> **predicting ERCOT grid congestion** (prediction only — the professor narrowed it from a trading/hedging optimization idea)
- **Why ACTIVSg2000** -> synthetic Texas grid with real line ratings + full-year 2016 hourly load and wind/solar → generate congestion with known cause, test a predictor, then transfer the method to real ERCOT data
- **Rejected options** -> IEEE 14-bus (no line ratings → never congests); Simulink 14-bus (time-domain dynamics, no economics); MATPOWER/MATLAB (works, but the rest of the pipeline is Python)
- **Later data sources** -> gridstatus (ERCOT data), Open-Meteo (weather); EIA and CRR data parked
- **Idea on the side** -> turning qualitative ERCOT notices/outage feeds into features with an LLM; not started
- **Deadlines** -> mid-semester presentation **Oct 19 & 21, 2026** (outline of approach only, to get the professor's feedback); final presentation **Dec 2 & 7, 2026**
- **Decision (2026-10-13)** -> core course concept = constrained optimization + **duality** (congestion = binding line constraint, $\mu_\ell > 0$). MPC kept only as an extension slide, because MPC is a controller, not a predictor

### How Rafael wants to be helped
- **Guide, don't write the code** -> point to the docs (`help(...)`, readthedocs), give hints, give expected outputs and checks; write full code only if he explicitly asks
- **One cell at a time** -> explain what each line does and **why** — how it fits the phase and the project
- **Explain the meaning** -> always connect the step to the big picture (Section 0)
- **Push back** -> be direct; give judgment calls, not "it depends"; correct him when he's wrong
- **Own mistakes** -> earlier advice had a wrong import path; verify against pandapower's **source code / installed docstrings**, not memory
- **Don't remind him** about AI-use permission or citation — he handles that himself
- **Response format (how he reads — always apply)**:
  - `###` heading per topic, each opening with a one-sentence plain summary
  - Bullets as `**key phrase** -> 8–10 word elaboration`; sub-bullets for structure
  - Tables for comparisons; equations in `$$…$$` with every symbol defined right after
  - Lead with the answer; short paragraphs; at most one specific follow-up offer at the end
  - Diagrams (Mermaid/SVG) when something is spatial or a flow

### Environment and tool notes
- **Machine** -> macOS; project path `~/Desktop/Fall 2026/CE-397 — Energy System Operation and Optimization/Project/grid-model/`
- **Python** -> conda env `ce397`, Python 3.13; libraries installed with pip inside it; VS Code + Jupyter; kernel `ce397`
- **pandapower** -> 3.5.x (3.5.6 released 2026-10-07)
- **If your sandbox can't `pip install`** (it couldn't on 2026-10-13) -> you can't run his code; read pandapower's source on GitHub (`e2nIEE/pandapower`) to verify function names and behavior, and say clearly what is unverified

### Keeping this file current
At the end of every session (or after any meaningful progress):
- **Rewrite Section 2** ("Where you left off") -> exact notebook, cell, and the last error or result
- **Tick checkboxes** that are done; add new steps if the plan changed
- **Resolve 🔲 items** that got confirmed (replace with the fact + date)
- **Append to the Changelog** (bottom of file) -> date + one line per change or decision
- Keep this file the single source of truth; don't duplicate it elsewhere

---

## 0. The big picture (read once, then refer back)

### What we are doing and why
We use a fake-but-realistic Texas grid as a **lab** where congestion can be generated *and its cause is known*, so we can design and test a congestion predictor before pointing it at real ERCOT data, where the network physics is hidden (CEII).

- **The lab** -> ACTIVSg2000: 2,000 buses, Texas footprint, statistically ERCOT-like
- **The experiment** -> clear a mini-market (DC-OPF) for every hour of 2016
- **The labels** -> which lines hit their limit each hour, and how prices split
- **The test** -> can a model predict those labels from load/wind/solar alone?

### What one DC-OPF is (the engine of everything below)
Each hour we solve the same problem ERCOT's SCED solves every 5 minutes, minus security constraints: the cheapest generator mix that meets load without overloading lines.

$$\min_{P_g} \sum_g c_g(P_g) \quad \text{s.t.} \quad \sum_g P_g = \sum_d P_d \;\;(\lambda), \qquad |F_\ell| \le F_\ell^{max} \;\;(\mu_\ell), \qquad P_g^{min} \le P_g \le P_g^{max}$$

- $P_g$ = MW output of generator $g$; $c_g(\cdot)$ = its cost curve ($/h)
- $P_d$ = MW consumed by load $d$
- $F_\ell$ = MW flow on line/transformer $\ell$; $F_\ell^{max}$ = its rating
- $P_g^{min}, P_g^{max}$ = generator limits (for wind/solar, $P_g^{max}$ = what the weather allows that hour)
- $\lambda$ = multiplier on power balance → **system energy price** ($/MWh)
- $\mu_\ell$ = multiplier on line limit → **shadow price** of line $\ell$ ($/MWh per MW)

### What congestion means mathematically
Congestion = a line constraint is **binding**, so its $\mu_\ell > 0$ and LMPs separate.

$$\text{LMP}_n = \lambda - \sum_\ell \mu_\ell \,\text{PTDF}_{\ell n}$$

- $\text{LMP}_n$ = price at bus $n$ ($/MWh)
- $\text{PTDF}_{\ell n}$ = fraction of 1 MW injected at bus $n$ that flows on line $\ell$
- **No binding line** -> all $\mu_\ell = 0$ -> every bus has the same LMP
- **Course tie** -> this is duality / KKT (U1–U2): congestion *is* a nonzero Lagrange multiplier

### How the phases connect

```mermaid
flowchart LR
  P1["Phase 1<br/>Load grid,<br/>1 OPF"] --> P2["Phase 2<br/>1 real hour<br/>from 2016 data"]
  P2 --> P3["Phase 3<br/>Loop all hours<br/>→ labeled dataset"]
  P3 --> P4["Phase 4<br/>Explore:<br/>when/where congestion"]
  P4 --> P5["Phase 5<br/>Build + test<br/>predictor"]
  P5 --> P6["Phase 6<br/>Interpret,<br/>tie to course"]
  P6 --> P7["Phase 7 (later)<br/>Real ERCOT<br/>via gridstatus"]
```

| Phase | Notebook | Needed for mid-sem (Oct 19/21)? |
|---|---|---|
| 1 | `01_load_case.ipynb` | **Yes** |
| 2 | `02_one_hour.ipynb` | **Yes** |
| 3 | `03_year_loop.ipynb` | Nice to have (even 1 week is enough) |
| 4 | `04_explore.ipynb` | One plot would be nice |
| 5 | `05_predictor.ipynb` | No — describe the plan only |
| 6 | (slides / write-up) | Outline only |
| 7 | `07_ercot_*.ipynb` | No — final presentation |

### Where MPC fits (decision from 2026-10-13)
MPC is a **controller** (optimize over a forecast horizon, apply step 1, roll forward), not a predictor. Since the professor scoped us to prediction, lead with **constrained optimization + duality** as the core concept; keep MPC as a one-slide "extension: our forecast feeds a rolling look-ahead dispatch."

---

## 1. Verified facts about our files and tools

Checked directly against the files on disk and pandapower's current source code (Oct 2026). Trust these over generic web answers.

### Environment
- **Env name** -> `ce397`, Python 3.13, created with conda; libraries installed with pip *inside* it
- **Installed** -> `pandapower matpowercaseframes matplotlib ipykernel`
- **Still to install later** -> `scikit-learn` (Phase 5), `gridstatus` (Phase 7)
- **Before any `pip install`** -> prompt must show `(ce397)`; check with `which pip` → path contains `/envs/ce397/`
- **VS Code kernel** -> top-right "Select Kernel" → `ce397`

### Folder layout

```
grid-model/
├── _ROADMAP.md                      ← this file
├── data/
│   ├── ACTIVSg2000/
│   │   ├── case_ACTIVSg2000.m            ← THE grid (use this one)
│   │   ├── contab_ACTIVSg2000.m          ← contingency list (N-1), for a later extension
│   │   ├── ACTIVSg2000_contingencies.aux ← same contingencies, PowerWorld format (optional)
│   │   └── scenarios_ACTIVSg2000.m       ← hourly load by 8 areas (cross-check only; CSV is finer)
│   └── Time_Series/
│       ├── ACTIVISg2000_load_time_series_MW.csv        ← USE (hourly load per load)
│       └── ACTIVISg2000_renewable_time_series_MW.csv   ← USE (hourly wind/solar per unit)
├── notebooks/
│   └── 01_load_case.ipynb
└── results/                         ← create this when Phase 3 starts
```

- **Note the typo** -> TAMU's CSV names say `ACTIVISg` (extra I); the grid file says `ACTIVSg`. Copy names exactly.
- **Removed 2026-10-14** -> unused files deleted to save ~330 MB: 10k-bus time series, `…_MVAR.csv`, `ACTIVSg2000.tsb`, the older `ACTIVSg2000.m`, and the PowerWorld/PSS/E/PSLF/dynamics/GIC files (`.PWB .pwd .aux .RAW .EPC .con .dyd .dyr _dynamics.AUX _GIC_data.gic`)
  - **Need one back?** -> re-download from TAMU's ACTIVSg2000 case page (grid formats) or its time-series page (CSVs)

### The grid file (`case_ACTIVSg2000.m`)
| Item | Value |
|---|---|
| Buses | 2,000 (numbered 1001…8160-ish, not 1…2000) |
| Load buses | 1,125 |
| Generators | 544 (432 online in the snapshot) |
| Fuel mix (count) | 367 gas · 87 wind · 39 coal · 25 hydro · 22 solar · 4 nuclear |
| Branches | 3,206 → split into **lines + transformers** in pandapower |
| Branch ratings | **All nonzero** → congestion can occur without invented limits |
| Snapshot load | ≈ 67,109 MW |
| Cost curves | Quadratic ($c_2 P^2 + c_1 P + c_0$); wind/solar cost = 0 |

### The time-series CSVs
| Item | Load CSV | Renewable CSV |
|---|---|---|
| Rows | 8,784 hours (2016 = leap year), 1/1 12 AM → 12/31 11 PM | same |
| Junk first row | `PWOPFTimePoint,,,…` → skip it | same |
| Info columns | `Date, Time, Num Load, Total MW Load, Total Mvar Load` (5) | `Date, Time, Num Renewable, Total solar Gen, Total wind Gen` (5) |
| Data columns | 1,350 named like `Bus 1001 #1 MW` | 109 named like `Gen 1011 #1 MW` (22 solar, 87 wind) |
| Peak | 66,276 MW total load | — |

- **Several loads per bus** -> e.g. `Bus 1013 #1/#2/#3` → must be **summed per bus** (pandapower has one load per bus)
- **Unit IDs on renewables** -> 108 are `#1`, one is `#2` → match by bus **and** unit order

### pandapower facts that will bite you (verified in source)
| Fact | Consequence |
|---|---|
| Import path is `pandapower.converter.matpower` | `from pandapower.converter import from_mpc` fails (ImportError) |
| `from_mpc` default `f_hz=50` | Pass 60 for Texas |
| `.m` files need `matpowercaseframes` | Already installed |
| **Bus index = MATPOWER bus number − 1** | `Bus 1001` in the CSV ↔ `net.bus` index **1000** 🔲 confirm in Phase 1, Step 1.5 |
| One `load` row per load bus | CSV values must be summed per bus before writing |
| First generator on a bus → `net.gen` (or `net.ext_grid` if slack bus); **extra generators on the same bus → `net.sgen`** | Renewables can live in **either** `gen` or `sgen` |
| `net._from_ppc_lookups["gen"]` | Table mapping MATPOWER generator row *i* → (pandapower table, index). **This is how you find each wind/solar unit.** |
| `net._from_ppc_lookups["branch"]` | Same, for branches → `line` or `trafo` |
| Bus **areas** are *not* converted | If you want the 8 areas, read them from the `.m` file separately (Phase 5) |
| Cost columns say `eur` | Just a label — values are the file's $ |
| `pp.rundcopp(net)` | DC-OPF; results in `net.res_*`; LMPs in `net.res_bus.lam_p` |
| Line loading | `net.res_line.loading_percent`, `net.res_trafo.loading_percent` |
| Line shadow prices $\mu_\ell$ | **Not** in `res_line` 🔲 — use "loading ≥ 99.9 %" + LMP spread as the congestion signal |

---

## 2. Where you left off (last checked 2026-10-14, 09:25)

**Phase 1, Step 1.2** in `01_load_case.ipynb`. Cell 1 (imports, including `from pathlib import Path`) runs fine. Cell 2 currently is:

```python
case_grid = Path("grid-model/data/ACTIVSg2000/case_ACTIVSg2000.m")
net = from_mpc(case_grid, f_hz=60)
```

and raises:

```
FileNotFoundError: Can't find data at …/grid-model/notebooks/grid-model/data/ACTIVSg2000/case_ACTIVSg2000.m
```

- **What's right** -> `from_mpc`, the file, and `f_hz=60` are all correct
- **What's wrong** -> a relative path is read **starting from the folder the notebook runs in** (`notebooks/`), so Python looked for a `grid-model` folder *inside* `notebooks/`
  - Hint: compare the "Can't find data at" path with the real location, segment by segment
  - Hint: from `notebooks/`, which symbol goes **up** one folder? After going up, you're already *in* `grid-model/`, so don't name it again
- **If it then errors on the `Path` type** -> wrap it as `str(case_grid)` 🔲 (`from_mpc` accepts paths; `matpowercaseframes` might want text)
- **History** -> earlier attempts failed on (1) a wrong import path (my error, fixed), (2) a bare filename, (3) `'parent_path'/…` (text instead of the variable)
- **Data cleanup done** -> unused TAMU files deleted 2026-10-14 (see Section 1)

---

## Phase 1 — Load the grid and clear one market (`01_load_case.ipynb`)

**Goal:** get the grid into memory as `net`, understand its tables, solve one DC-OPF, and read the results.
**Why it matters:** every later phase is "change `net`'s inputs → solve → read `net`'s results." This phase teaches that loop.

### Step 1.1 — Imports ✅ (done)
- [x] `import pandapower as pp`
- [x] `from_mpc` imported from `pandapower.converter.matpower`

### Step 1.2 — Load the case into `net`
- [ ] Build the path to `case_ACTIVSg2000.m` (fix both problems in Section 2)
- [ ] Call `from_mpc` with that path and the right frequency; store the result in `net`
- [ ] Last line of the cell: `net` (to display it)

| Look up | Where |
|---|---|
| `from_mpc` parameters | `help(from_mpc)` in a cell |
| `Path`, `.parent`, `/` joining | Python docs → `pathlib` → "Basic use" |

- **It worked if** -> a summary appears listing ~2,000 buses plus line, trafo, gen, sgen, ext_grid, load counts
- **Takes** -> 5–20 s
- **Errors** -> `FileNotFoundError` = path wrong; read the "Can't find data at …" line and compare it with the real location

### Step 1.3 — Look inside the tables
- [ ] Show the first 5 rows of `net.bus`, `net.line`, `net.trafo`, `net.gen`, `net.sgen`, `net.load`, `net.poly_cost` (one per cell)
- [ ] For each table, write in your notes: what one row is, and the 3 columns that matter most

| Table | Columns to notice |
|---|---|
| `bus` | index, `name`, `vn_kv` (voltage level) |
| `line` | `from_bus`, `to_bus`, `max_i_ka` (rating in kA) |
| `trafo` | `hv_bus`, `lv_bus`, `sn_mva` (rating) |
| `gen` / `sgen` | `bus`, `max_p_mw`, `min_p_mw`, `in_service` |
| `load` | `bus`, `p_mw` |
| `poly_cost` | `element`, `et` (which table), `cp1_eur_per_mw`, `cp2_eur_per_mw2` |

- **Look up** -> pandas `.head()`, `.shape`, `.columns`, `len()`

### Step 1.4 — Count things and sanity-check against Section 1
- [ ] Number of rows in each table (`len(...)`)
- [ ] `len(net.line) + len(net.trafo)` should be **3,206**
- [ ] `len(net.gen) + len(net.sgen) + len(net.ext_grid)` should be **544**
- [ ] Total load in MW should be **≈ 67,109**
- **Pattern to learn** -> `table.column.sum()`

### Step 1.5 — Confirm the bus-numbering rule (critical for Phase 2)
- [ ] Look at `net.bus` around index 1000 — does its `name`/`vn_kv` match MATPOWER bus **1001** in the `.m` file (115 kV)?
- [ ] Write the rule in your notes: CSV/MATPOWER bus number **N** ↔ `net.bus` index **N−1** (or correct it if wrong) → then remove the 🔲 in Section 1
- **Look up** -> `.loc[...]` (select rows by index label)

### Step 1.6 — Solve one DC-OPF
- [ ] `pp.rundcopp(net)` in its own cell
- **Look up** -> pandapower docs → "Optimal Power Flow" → `rundcopp`
- **It worked if** -> no error; `net.res_bus`, `net.res_line`, `net.res_gen` now have values
- **If it fails** (`OPFNotConverged`) -> see Troubleshooting T1

### Step 1.7 — Read the results
- [ ] 10 most-loaded lines (`res_line.loading_percent`, sorted, descending)
- [ ] Same for transformers (`res_trafo`)
- [ ] How many lines/trafos are at ≥ 99.9 %?
- [ ] LMP statistics: min, max, mean (`res_bus.lam_p` + `.describe()`)
- [ ] Total generation vs total load (should match; DC-OPF is lossless)
- **Look up** -> pandas `.sort_values(ascending=False)`, `.describe()`, comparison `>=` then `.sum()` to count `True`s
- **Interpretation** -> no lines at 100 % and LMP max ≈ min means **no congestion in this snapshot** — normal; Phase 2 uses real hours

### Phase 1 done when
- [ ] You can explain, in your own words: `net`, input table vs `res_` table, what `rundcopp` minimizes, what `lam_p` is

---

## Phase 2 — Clear one real hour from 2016 (`02_one_hour.ipynb`)

**Goal:** overwrite the grid's snapshot load and wind/solar with values from one specific hour, solve, and see congestion.
**Why it matters:** this is the single-hour version of the whole dataset; Phase 3 just repeats it.

### Step 2.1 — Setup
- [ ] New notebook `02_one_hour.ipynb`, kernel `ce397`
- [ ] Imports: pandapower, `from_mpc`, **pandas** (`import pandas as pd`)
- [ ] Load `net` exactly as in Step 1.2

### Step 2.2 — Read both CSVs into tables
- [ ] Read the load CSV into `load_ts`, the renewable CSV into `ren_ts`
- [ ] Skip the junk first row
- **Look up** -> `pd.read_csv` → parameters `skiprows`, `header`
- **It worked if** -> `load_ts.shape` = `(8784, 1355)` or `(8784, 1356)` (a trailing empty column can appear — check `load_ts.columns[-3:]`); `ren_ts.shape` ≈ `(8784, 114)`
- [ ] `.head()` both; confirm column names look like `Bus 1001 #1 MW` / `Gen 1011 #1 MW`

### Step 2.3 — Pick an hour
- [ ] Find the row of **peak total load** (`Total MW Load` column)
- [ ] Also pick a **high-wind, low-load** hour (e.g., max of `Total wind Gen` at night) — wind-driven congestion is common in West Texas
- [ ] Print the `Date` and `Time` of each
- **Look up** -> pandas `.idxmax()`, `.loc[row, columns]`

### Step 2.4 — Turn the hour's load columns into "MW per bus"
- [ ] Take one row of `load_ts`, keep only the `Bus … MW` columns
- [ ] Extract the bus number from each column name (`Bus 1013 #2 MW` → 1013)
- [ ] Sum values that share a bus number → a Series indexed by bus number (1,125 entries)
- [ ] Check: the sum equals that row's `Total MW Load`
- **Look up** -> pandas `.str.extract` (regular expression `Bus (\d+)`), `.groupby(...).sum()`
- **Concept** -> a **regular expression** is a text pattern; `(\d+)` captures "one or more digits"

### Step 2.5 — Write the load into `net`
- [ ] Convert bus numbers to `net.bus` indices using the rule from Step 1.5
- [ ] Each `net.load` row has a `bus`; set its `p_mw` to that bus's value for this hour
- [ ] Check: `net.load.p_mw.sum()` equals the hour's `Total MW Load`
- **Look up** -> `.map()` (look up each `net.load.bus` in your Series), assigning a column: `table["col"] = …`
- **Trap** -> buses with load in the CSV but no row in `net.load` (or vice versa) → count them; should be 0

### Step 2.6 — Identify every wind and solar unit in `net`
- [ ] Read the generator rows of the `.m` file in MATPOWER order with their **bus number** and **fuel** (`genfuel`)
  - Option A: `matpowercaseframes.CaseFrames(path)` → `.gen` table and `.genfuel` (🔲 confirm attribute names with `help(CaseFrames)` or `dir(...)`)
- [ ] Use `net._from_ppc_lookups["gen"]` to map each MATPOWER generator row → (`gen`/`sgen`/`ext_grid`, index)
- [ ] Build one table: MATPOWER row · bus · unit # (1st, 2nd on that bus) · fuel · pandapower table · pandapower index
- [ ] Check: 87 wind + 22 solar = 109 rows, matching the 109 renewable CSV columns
- **Concept** -> the lookup exists because pandapower splits one MATPOWER list into three tables

### Step 2.7 — Write the hour's wind/solar availability into `net`
- [ ] For each renewable unit: set its `max_p_mw` = the CSV value for this hour (that's what the weather allows)
- [ ] Set its `min_p_mw` = 0 (the OPF may curtail — that's realistic)
- **Why `max_p_mw`, not `p_mw`** -> in an OPF the solver *chooses* `p_mw`; you only set the limits. Zero cost → it uses all it can unless a line blocks it
- **This is the congestion mechanism** -> when wind can't get out of West Texas, it's curtailed and LMPs there drop (even negative in reality)

### Step 2.8 — Solve and read
- [ ] `pp.rundcopp(net)`
- [ ] Repeat Step 1.7's checks
- [ ] Curtailment: for renewables, `max_p_mw − res_*.p_mw` summed (MW of wind/solar the grid couldn't take)
- [ ] Note which lines are at ≥ 99.9 % and the LMP spread (max − min)
- **Expect** -> at peak or high-wind hours, at least some binding lines and a visible LMP spread. If none ever appear, see T3

### Step 2.9 — Wrap the hour into a function (first taste of reusable code)
- [ ] Put Steps 2.4–2.8 into one function `run_hour(net, t)` that returns a small summary (hour, total load, wind, solar, # binding lines, which lines, LMP min/max, curtailment)
- **Look up** -> Python `def`, `return`, dictionaries `{...}`
- **Why** -> Phase 3 calls this 8,784 times

### Phase 2 done when
- [ ] One peak hour and one high-wind hour solved, with binding lines (or a documented reason why none)
- [ ] You can explain why a binding line splits LMPs (Section 0)
- **This is enough for the mid-semester presentation** (see Phase 6)

---

## Phase 3 — Build the labeled dataset (`03_year_loop.ipynb`)

**Goal:** run `run_hour` for many hours and save one row per hour.
**Why it matters:** this table *is* the experiment's data — inputs (load/wind/solar) paired with truth labels (which lines bind).

### Step 3.1 — Time one hour
- [ ] Time a single `run_hour` call
- **Look up** -> `%%time` at the top of a cell (Jupyter "magic")
- **Decide scope** with this table:

| Time per hour | All 8,784 h takes | Plan |
|---|---|---|
| < 1 s | < 2.5 h | Run the full year |
| 1–3 s | 2.5–7 h | Run overnight, or every 2nd/3rd hour |
| > 3 s | > 7 h | One week per month (12 × 168 = 2,016 h) |

### Step 3.2 — Loop small first
- [ ] Loop over the first **24 hours**; collect each summary into a list
- [ ] Convert the list to a DataFrame; inspect it
- **Look up** -> `for` loops, `list.append`, `pd.DataFrame(list_of_dicts)`

### Step 3.3 — Make the loop crash-safe
- [ ] Wrap each solve in `try/except` so one failed hour doesn't kill the run; record failures with a flag
- [ ] Save to `results/` every N hours (append to a CSV) so progress survives a crash
- [ ] Reset `net`'s inputs each hour from the CSVs (never let one hour's values leak into the next)
- **Look up** -> Python `try` / `except`, `DataFrame.to_csv(mode="a", header=...)`

### Step 3.4 — Save two output tables
| File | One row = | Columns |
|---|---|---|
| `results/hourly_summary.csv` | one hour | timestamp, total load, total wind, total solar, curtailment, # binding, LMP min/max/mean, solved flag |
| `results/line_loading.csv` | one hour | timestamp + loading % of a chosen set of lines (start with the ~50 most-loaded from Phase 2), or a long format: timestamp, line, loading |

- **Why two tables** -> the summary feeds plots; the loading table feeds the predictor's labels

### Step 3.5 — Run the chosen scope
- [ ] Run; check failure rate (should be ~0 %; if > 5 %, see T1)

### Phase 3 done when
- [ ] `results/` holds the two CSVs covering your chosen scope

---

## Phase 4 — Explore the dataset (`04_explore.ipynb`)

**Goal:** learn *when* and *where* congestion happens before trying to predict it.
**Why it matters:** you can't choose a sensible prediction target without knowing which lines bind and how often.

- [ ] **Frequency per line** -> % of hours each line is binding; keep the top 3–5 ("target lines")
- [ ] **Time pattern** -> heatmap of # binding lines: hour-of-day (x) × month (y)
- [ ] **Drivers** -> scatter of a target line's loading vs total wind, vs total load, vs solar
- [ ] **Price effect** -> LMP spread vs # binding lines
- [ ] **Map (optional)** -> pandapower can plot the grid if bus coordinates exist 🔲
- **Look up** -> matplotlib `plt.plot`, `plt.scatter`, `plt.imshow`; pandas `.dt.hour`, `.dt.month`, `pivot_table`
- **Write down** -> 3 bullet findings (e.g., "Line X binds 18 % of hours, mostly at night with wind > Y MW")

### Phase 4 done when
- [ ] Target lines chosen, with a one-sentence physical reason for each

---

## Phase 5 — Build and test the predictor (`05_predictor.ipynb`)

**Goal:** predict "will target line X be binding in hour *t*?" from information available *before* hour *t*.
**Why it matters:** this is the actual project claim, tested where the right answer is known.

### Step 5.1 — Define the prediction problem precisely
| Choice | Recommendation |
|---|---|
| Target | **Binding yes/no** per target line (classification) |
| Alternative target | LMP spread (regression) — harder, do second |
| Horizon | Day-ahead (predict tomorrow's hours from today's forecasts) |
| Features | total load, total wind, total solar, hour-of-day, month, weekday; optional: load by area (8 areas) |

- **Rule** -> features may only use information a forecaster would have — **never** the OPF results of the same hour (that's "leakage")

### Step 5.2 — Make inputs realistic (optional but strong)
- [ ] Add random noise to features to mimic forecast error (e.g., load ±3 %, wind ±15 %) and compare accuracy with and without it
- **Why** -> perfect inputs overstate performance; real forecasts are wrong

### Step 5.3 — Split by time, never randomly
- [ ] Train on Jan–Sep, test on Oct–Dec (or similar)
- **Why** -> a random split leaks neighbouring hours into the test set and inflates scores

### Step 5.4 — Baselines first
- [ ] **Climatology** -> predict "binding" if this line was binding > 50 % of the time at this hour-of-day & month in training data
- [ ] **Persistence** -> "same as the same hour yesterday"
- **Why** -> a model is only interesting if it beats these

### Step 5.5 — Models
- [ ] `pip install scikit-learn` in `ce397`
- [ ] Logistic regression (simple, interpretable)
- [ ] Gradient boosting (`HistGradientBoostingClassifier`) (stronger, handles nonlinearity)
- **Look up** -> scikit-learn user guide → "Linear models → Logistic regression"; "Ensembles → Histogram-based gradient boosting"

### Step 5.6 — Evaluate
| Metric | Meaning |
|---|---|
| Precision | Of hours we called "congested," fraction that were |
| Recall | Of truly congested hours, fraction we caught |
| F1 | Balance of the two |
| Confusion matrix | Counts of each right/wrong type |

- **Why not accuracy** -> if a line binds 5 % of hours, "never binding" scores 95 % accuracy and is useless
- **Look up** -> `sklearn.metrics.classification_report`, `confusion_matrix`

### Phase 5 done when
- [ ] A table: model × target line × precision/recall/F1, vs both baselines, with and without input noise

---

## Phase 6 — Interpret and tie to the course

**Goal:** turn results into the presentation story.

### Mid-semester presentation (Oct 19/21) — outline only
1. **Problem** -> ERCOT congestion: what it is, why it costs money (LMP separation, curtailment)
2. **Core concept** -> DC-OPF as constrained optimization; congestion = binding constraint, $\mu_\ell > 0$; LMP formula (Section 0)
3. **Method** -> the Phase 1–5 flowchart; synthetic grid as a lab with known truth
4. **First result** -> one congested hour from Phase 2 (table of binding lines + LMP spread)
5. **Plan** -> predictor design (Phase 5), then transfer to real ERCOT (Phase 7)
6. **Extension** -> MPC / rolling look-ahead as future work
7. **Ask the professor** -> is the synthetic-then-real approach acceptable? which evaluation metric does he want?

### Final presentation (Dec 2/7) — adds
- [ ] Phase 4 plots, Phase 5 results table, Phase 7 comparison
- [ ] Limits: no security constraints (N-1), DC approximation, synthetic network ≠ real ERCOT

---

## Phase 7 — Transfer to real ERCOT (later; outline only)

**Goal:** apply the same predictor design to real data, where only outcomes (not physics) are visible.

- [ ] `pip install gridstatus` in `ce397`
- [ ] Inputs -> ERCOT load forecast/actuals, wind/solar forecast/actuals (gridstatus)
- [ ] Weather -> Open-Meteo for West/South Texas sites
- [ ] Labels -> ERCOT binding constraints / shadow prices from SCED or DAM 🔲 (find which gridstatus method/dataset exposes them)
- [ ] Re-run Phase 5 with real features and labels; compare with the synthetic results
- **Key difference** -> in ERCOT you can't see *why* a constraint binds; the synthetic study is your evidence that the features make physical sense

---

## Troubleshooting

| # | Symptom | Likely cause | What to try |
|---|---|---|---|
| T1 | `OPFNotConverged` | Infeasible hour: generator minimums too high at low load, or not enough capacity at peak | Set all `min_p_mw` = 0 (no unit commitment in our model); check total `max_p_mw` ≥ load |
| T2 | `ModuleNotFoundError` | Wrong kernel or library not installed in `ce397` | Kernel → `ce397`; `which pip`; reinstall |
| T3 | Never any binding lines | Ratings imported in a way that never binds 🔲, or load too low | Compare `net.line.max_i_ka` with a few `.m` ratings; try scaling load ×1.1 as a test (remove afterwards) |
| T4 | Load sum ≠ `Total MW Load` | Bus-number off-by-one or missing buses | Recheck Step 1.5 rule; count unmatched buses |
| T5 | 109 renewables don't all match | `#2` unit or gen/sgen split | Use `_from_ppc_lookups["gen"]`; match by bus *and* unit order |
| T6 | `TypeError … 'str' and 'str'` | `/` used on text instead of `Path` | Remove quotes around variable names; wrap the left side in `Path(...)` |
| T7 | Loop very slow | 8,784 OPFs | Fewer hours (Step 3.1 table); don't reload the `.m` file inside the loop |

### How to read any error
- **Bottom line first** -> error type + message
- **Then the first arrow** -> your line that started it
- **Middle arrows** -> library internals; usually skip
- **Paste the full error** to Claude if stuck — include the cell code

---

## Glossary

| Term | Meaning |
|---|---|
| Bus | A node in the grid (a substation) |
| Branch | Line or transformer between two buses |
| DC-OPF | Linearized optimal power flow: cheapest dispatch respecting line limits; no losses, no voltages |
| SCED | ERCOT's 5-minute security-constrained economic dispatch |
| LMP | Locational marginal price ($/MWh) at a bus |
| Binding constraint | A limit the optimum sits exactly on (line at 100 %) |
| Shadow price $\mu$ | Value of relaxing a binding limit by 1 MW |
| PTDF | Sensitivity of a line's flow to an injection at a bus |
| Curtailment | Wind/solar available but not used, usually because of congestion |
| Kernel | Live Python session behind a notebook |
| DataFrame | pandas table |
| Leakage | Using information in features that wouldn't be known at prediction time |

---

## Prompt to start the next session

> CE-397 term project, ACTIVSg2000 congestion lab. Read `Project/grid-model/_ROADMAP.md` first — it holds the plan, verified facts, and where I left off. I'm on Phase __, Step __. I'm learning to code: guide me to the docs and give hints and checks, don't write the full code unless I ask. Here's my current cell and its output: …
