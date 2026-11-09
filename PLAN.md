# PLAN: from the two TAMU files to a market simulation on a map

The technical record of the project, written 2026-10-25. The team's tasks and dates are in `TEAM_PLAN.md`; each new script's requirements are in `SCRIPT_BRIEFS.md`. Read this file in full at the start of every session.

**Where things stand (2026-11-07):** the map MVP is **done** and was reviewed by the team (all good). `source/read_files.py`, `checks.py`, `build_tables.py` and `network.py` give **69 ✓** (67 until 2026-11-07, when `buses.csv` gained `angle_snapshot_deg`) and the five CSVs in `data/processed/`. `source/grid_map.py` (13 sections) gives **36 ✓** and writes `output/grid_map.json` (1.5 MB) and **`output/grid_map.html` (1.9 MB), the finished map**: one file that opens in any browser, with the 1,890 corridors colored by voltage, the 1,250 substations, the 188 generator markers, popups, a side panel equal to `summary`, area coloring, the 16 flowgates and a light/dark theme (6.3). The page is a **React + Leaflet** project in `web/grid_map/` (switched from plain JavaScript on 2026-10-30, at the reviewer's request), built once with `npm run build`. The full rebuild is `npm run build` (only after page changes) and `python source/network.py && python source/grid_map.py`. **Next:** the market simulation, split into three roles working at the same time (`TEAM_PLAN.md`, `SCRIPT_BRIEFS.md`, ladder in 11.1). The snapshot map layer (11 item 1) waits until the DC-OPF has results, so one results layer draws both (7).

---

## 1. Goal and scope

A platform that simulates how a market on the TAMU ACTIVSg2000 synthetic Texas grid behaves on any chosen day of 2016, hour by hour, and replays it on a map: nodal prices, congested lines, curtailed wind and solar. Everything is built from TAMU's files. The map of the grid came first, so the team could understand the grid before optimizing on it.

**Course:** CE-397 Energy System Operation & Optimization, Fall 2026; three students; final presentation Dec 2, 2026. The professor narrowed the original topic to predicting ERCOT congestion, so the plan is the market simulation first and prediction only if time remains. The core course concept is constrained optimization and duality: congestion is a binding line limit, and its multiplier is the shadow price.

| Done | Next (11.1) | Only if time remains |
|---|---|---|
| Five clean tables; the map of the grid (substations, lines, generators, areas, flowgates, side panel) | 8-area and 2,000-bus DC-OPF, prices, one full day, the day replayed on the map | Congestion prediction, an "ERCOT 2026" scenario, what-if controls, outages, the year run |

---

## 2. Ground rules

- **No git commits** in these sessions unless the reviewer asks; the repo is shared and commits are normally made by hand. (2026-10-30: at the reviewer's request, Claude committed the session's work on branch `grid-map-page` and pushed it to GitHub, `rafaa-t/CE-397_Course_Project`; see section 9.)
- **Never edit or delete raw TAMU files** (`data/raw/ACTIVSg2000/`, `data/raw/Time_Series/`; moved there from `data/` on 2026-10-30, byte-identical).
- **The checks test against the expected values in section 8**, which were verified against the raw data.
- **No personal details in repo files**; the repo is team-facing.
- **Verify against the files and installed packages, not memory.** Test every snippet against the real data before handing it over.
- **Environment:** conda env `ce397` (Python 3.13), `~/miniconda3/envs/ce397/bin/python`. Installed: `pandas 2.3.3`, `numpy 2.4.6`, `matpowercaseframes 2.1.1`, `pandapower 3.5.6`, `cvxpy 1.9.3` (pip), and **Node.js 22.23.4 + npm 10.9.9** (conda-forge, added 2026-10-30 for the page; conda also moved `openssl` 3.5.7 → 3.6.5, and the pipeline still gave 67 + 30 ✓ afterwards). **Both lists live at the grid-model root:** `environment.yml` (the conda env: `conda env create -f environment.yml`) and `package.json` + `package-lock.json` (the page's 7 packages, pinned: react / react-dom 19.3.0, react-leaflet 5.0.0, leaflet 1.9.4, vite 8.3.4, @vitejs/plugin-react 6.1.2, vite-plugin-singlefile 2.3.3; `npm ci` installs exactly these into `node_modules/`, 43 MB, git-ignored by the root `.gitignore`). Each version was the newest at least two weeks old. Run every command with the env active (`conda activate ce397`), so `npm` finds Node. `openpyxl` is not in `ce397` (the miniconda base Python has it; it was used once for `data/raw/ACTIVSg2000/raw_as_excel/`, section 10). Install packages only after asking.

---

## 3. Working method

- **Claude writes the code, one file at a time and one section at a time** (a section = one function or block), and stops after each section for review. Every hand-off gives: where to paste it, the code, a plain-English explanation of what each part does and why, the expected output and a quick test. Several similar sections may be handed over together when the reviewer asks.
- **The reviewer pastes the code into the file and may edit it** (shorter comments, renamed parameters, extra notes). Before each new section, Claude reads the file on disk, runs the previous section's test on it, and carries any rename through every file.
- **Quick tests are separate one-line commands, each with its own expected output** (one command ↔ one result), run from the `grid-model` folder as `python -c "from source.<file> import ..."`. When a test needs a stand-in table that takes several lines, it is one multi-line paste (`python - <<'EOF'` … `EOF`) that prints one block. **Once a script imports another of our scripts** (`build_tables.py` imports `checks.py`), tests run from inside `source/`: `cd source`, then `python -c "from build_tables import ..."`; the `source.` prefix fails there with `ModuleNotFoundError: No module named 'checks'` (verified 2026-10-25).
- **Tests never write into the project's output folders.** A function that writes takes its folder as an argument, and its quick tests pass `Path(tempfile.mkdtemp())`; only the final `python source/<file>.py` writes into `data/processed/` or `output/` (`network.py`, `grid_map.py`, 2026-10-30).
- **Before any code for a new file, an outline** in format 3.1 A. Wait for an OK before writing code.
- **Reviewing a file takes about 5 minutes:** read its header, then each function's description, run it, and read the check report. Dig into a line only when it surprises you, and ask about that line.
- **Three levels of understanding.** Only the first is required:
  1. **The story:** what each function takes in, gives back, and why it exists.
  2. **The patterns:** the eight moves in section 4.3 that nearly every line is made of.
  3. **The exact syntax:** looked up only when changing something.
- **Names may be changed during review** for readability (section 4.2). The person reviewing says so, and Claude carries the rename through every file.
- **Claude verifies by running the scripts and reading their output**, never by trusting a summary.
- **Update section 9 (progress) at the end of every session.**
- **Every response follows the templates in 3.1, and every script follows the layout in 3.2** (fixed 2026-10-25, taken from `read_files.py` and `checks.py` as they are on disk); page files follow 3.3. When a reply drifts from them, redo it in the template.
- **Since 2026-10-30 (page, stage 1 hand-off 3 on), Claude applies the edits to the repo itself**, at the reviewer's request, and says which commands to run: each piece is still built and tested on a scratch copy outside the repo first, then copied in and compared with `diff`. Code is still written for readers without a computer-science background (the team has none): plain words, engineering analogies, every rule in 4.1.
- **Since 2026-11-07 (DC-OPF work), back to hand-offs for new scripts**, at the reviewer's request: Claude tests each section on a scratch copy, the reviewer pastes it and runs the quick tests, and Claude adds a short reminder whenever something comes back for the first time.
- **How the page is checked:** a scratch test driver (Node, not in the repo) opens the page in headless Chrome, clicks real points on the map, reads the console lines and the popups, compares the side panel with `summary`, and saves screenshots. The Chrome extension can't open `file://` or `localhost` pages here, so headless Chrome is the browser for checks; Safari was not checked.

### 3.1 Response formats
Five kinds of reply. Each one leads with the answer, uses `###` for its title, and ends by naming the next step.

**A. Outline of a new script** (before any code; wait for an OK). One short paragraph of state checks if any (what was verified on disk), then the outline **inside a plain code block** (monospace), then at most two short notes (a design choice, how the sections will be tested), then the question.

~~~
```
<file>.py — <the question the file answers, in plain words>
│
• Opening (no number): header, call map, imports
    – <what the header says; which imports and why>
│
• Section 1: <title in plain words> (<function or variable name>)
    – in:  <what goes in>
    – out: <what comes out, with real sizes/values where known>
    – why: <why this section exists>
│
• Section 2: <function_name(arguments)>
    – in:  ...
    – out: ...
    – steps: <only if the order of the steps matters>
    – why: ...
│
• Sections 4–8: <a group of similar sections, one line each>
    – 4  <name>   <what it covers>
    – 5  <name>   <what it covers>
    – why split this way: ...
```

Is this outline OK? If so, Section 1 comes next.
~~~

Rules: the opening (header + imports) is never numbered; `Section 1` is the first block of code after the imports (3.2); every section has `in` / `out` / `why`; real numbers from section 8 go in the `out` lines.

**B. Hand-off of one section** (stop afterwards and wait for an OK). In this order, nothing else:

~~~
<one line: the previous section on disk is saved correctly / what was fixed or noticed (typos, renames carried through)>

### `<file>.py` Section N: `<function_name>`

<one or two sentences: what this section does and where it fits.>

**Where to paste:** <below which existing line, e.g. "below `check()`, after its last line", leaving your usual blank lines>.

```python
# SECTION N - TITLE IN CAPITALS -----------------------------------------------------------
def function_name(argument):
    """
    What:   ...
    Input:  ...
    Output: ...
    Why:    ...
    """
    # Step 1: ...
```

**What each part does**

| Part | What it does | Why |
|---|---|---|
| `<code excerpt>` | <plain-language meaning> | <why it is there; link to PLAN rules/traps where relevant> |

<optional: one or two short paragraphs with a bold lead-in for a subtle point, e.g. **Why no `return`:** ...>

**Expected output:** <"none when the file runs", or the exact lines>.

**Quick test:** <where to run from: `grid-model`, or inside `source/`>; separate commands, one result each.

**1. <what this command shows>**
```bash
python -c "..."
```
Expected:
```
<exact output>
```

**2. <a wrong case: what was broken on purpose>**
...

Once these match, send an OK and I'll give you Section N+1, `<next_name>`.
~~~

Rules: the code is tested on the real data before it is handed over; the expected outputs are copied from that run, not guessed. Claude tests on a scratch copy outside the repo (the on-disk file plus the new section, with `read_files.py`'s folder pointed at the real `grid-model`), so nothing in `source/` changes before the reviewer pastes it. The reviewer's edits so far: shorter step comments, no comments on the import lines, and merging steps that do the same job (e.g. both merges of `build_buses` in one Step 2); Claude keeps that style. Several similar sections may be handed over together only when the reviewer asks (done for `grid_map.py` Sections 7–9 and 10–11 on 2026-10-30); then each keeps its own `####` title, code block and table, and new ideas are explained once. Each hand-off's quick tests use the stand-in changes on copies (`tables["buses"].loc[...] = ...` after `read_tables`), never edits to the CSVs.

**C. Quick tests** (part of B). One command per numbered item, each with its own `Expected:` block: one command ↔ one result. Prefer one-line `python -c "..."`. A stand-in table that needs several lines is one multi-line paste (`python - <<'EOF'` … `EOF`) that prints **one** block. Always include at least one wrong case (one value changed on purpose) that shows the ✗. When the output is long, filter it in the same command: `| grep -c "✓"` (count the ✓ lines), `| grep -v "✓"` (show only headings, ✗ and the verdict), or `> /dev/null; echo "exit code: $?"` (show only whether the run stopped). Run from `grid-model` with `from source.<file> import ...`; once a script imports another of ours, run from inside `source/` (`cd source`, then `from <file> import ...`).

**D. Answer to a question** (no code to paste). `###` title that states the answer in one sentence, then:
- bullets written as `**key phrase** → short elaboration (8–10 words)`;
- tables for comparisons; a small ASCII diagram for anything spatial or flow-like (never Mermaid: the VS Code panel shows it as plain text);
- facts checked against the files or installed packages first, and say so ("I checked …");
- end by pointing back to the step in progress ("Once …, send an OK and I'll give you …").

**E. End of session.** What was checked on disk (two or three bullets), a table of what changed in PLAN.md (section → change), then the prompt for the next session in a code block.

### 3.2 Script layout (the template every script follows)
Taken from `source/read_files.py` and `source/checks.py`. The rules in 4.1 say what to write; this is where it goes.

~~~python
"""
<file>.py: <the question this file answers>?

Where it sits in the pipeline (PLAN.md section 5):
    read_files.py  ->  build_tables.py  ->  checks.py  ->  network.py saves the CSVs
    <one or two lines: who calls what from this file>

Reads:
    <files, or "nothing from disk. It receives ... from the other scripts.">

Writes:
    <files, or "nothing to disk. It returns / prints ...">

-----------------------------------------------------------------------------------------------------------------

<call map: the file's functions as a tree, each with its section number>
top_function()                               Section 8: one call from network.py
├── helper_one()                             Section 6
│   └── tool()  × 4                          Section 3
└── helper_two()                             Section 7
"""

import re                                   # <what it is used for, aligned comments>
from pathlib import Path                    # <...>

import pandas as pd                         # <third-party imports after the built-in ones>





# SECTION 1 - TITLE IN CAPITALS ------------------------------------------------------------
# <for a block that is not a function: two to four comment lines saying why it exists>
NAME_IN_CAPITALS = ...





# SECTION 2 - TITLE IN CAPITALS ------------------------------------------------------------
def function_name(first_input, second_input):
    """
    What:   <one sentence>
    Input:  first_input   <what it is>
            second_input  <what it is>
    Output: <what comes back, with real sizes where known>
    Why:    <why this function exists>
    """

    # Step 1: <Verb> <what> (<why, or a detail that matters>)
    descriptive_name = ...

    # Step 2: <Verb> <what>
    for item in items:
        ...

    return descriptive_name
~~~

- **Opening:** header docstring (question, pipeline position, Reads, Writes, optional "Expected values"), a dashed line, the call map, then the imports with aligned comments. No `# SECTION` heading in the opening.
- **Headings:** `# SECTION N - TITLE IN CAPITALS` followed by dashes; numbered from 1 at the first block of code; **five blank lines** between sections.
- **Functions:** docstring in four aligned parts (`What` / `Input` / `Output` / `Why`); a blank line after it; numbered steps `# Step N: Verb what (why)`, each followed by its lines and a blank line; a blank line before `return`.
- **Inside the code:** the rules in 4.1 (one idea per line, loops instead of tricks, full-word names, comments that explain why).
- **Last section of a runnable file:** a self-test or `main()` under `if __name__ == "__main__":`.

### 3.3 Page layout (the 3.2 equivalent for `.jsx`, `.js`, `.css`; fixed 2026-10-30)
- **Opening of every file:** a `/* … */` header with the question the file answers, where it sits (who draws it, what it draws), what it **Receives** (its props) and **Draws**, a dashed line and a call map; then the imports with aligned `//` comments.
- **Headings:** `// SECTION N - TITLE IN CAPITALS ----` (CSS: `/* SECTION N - … */`, HTML: `<!-- SECTION N - … -->`), five blank lines between sections; one component per file, small helpers above it as earlier sections.
- **Every component and function:** a `/* What / Input / Output / Why */` block right under its first line, then `// Step N: Verb what (why)`.
- **Inside the code:** `for … of` loops that push into a list (no `.map`, `.filter`, arrow functions or `? :`); a callback Leaflet or React needs is a *named* function; an item a click refers to is found by its position in the list, carried by the map element (`corridorNumber`, `substationNumber`).
- **Names:** full words; components start with a capital (`SidePanel`; React's rule, see 4.4), other names camelCase, settings UPPER_CASE, JSON keys snake_case as Python wrote them; file names free, except the tool-fixed ones (`package.json`, `vite.config.js`, `index.html`, `.jsx`). Folders: `source/` (was `src/`), `built/` (was `dist/`), `Page.jsx` (was `App.jsx`), renamed by the reviewer for readability.
- **Hooks used, and only these:** `useState` (a value the page remembers), `useMemo` (rebuild a layer only when its settings change), `useEffect` (act after a change), `useMap` / `useMapEvents` (react-leaflet: the map and its events).
- **Rule:** every number shown comes from `MAP_DATA`; the page only turns numbers into sizes and colors (`sizes.js`, `colors.js`).

---

## 4. Conventions

### 4.1 Legibility rules for every script
Understandability comes before speed, brevity or cleverness.

1. **Every file opens with a header** saying which question the file answers, where it sits in the pipeline, and what it reads and writes, followed by a small call map of the file's functions. The header and the imports are an unnumbered opening; the first block of code after the imports is `# SECTION 1 - TITLE IN CAPITALS ----`, and each later block gets the next number.
2. **Every function opens with a description** in plain English, in four parts: *What*, *Input*, *Output*, *Why*.
3. **Inside a function, numbered steps** (`# Step 1: ...`).
4. **One idea per line.** Prefer an extra named variable over a long chain. At most two methods chained on one line.
5. **Loops instead of compact tricks.** No `lambda`, no list comprehensions, no clever indexing. A `for` loop with a comment reads better.
6. **Descriptive names everywhere** (4.2). No single letters, and no `result_2`: an intermediate table is named after what it holds.
7. **Comments explain why, not what.** Write `# the .aux gives text, so convert before merging`, not `# convert to int`.
8. **Type conversion happens once, right after reading** (`read_files.py`). IDs become `int` and measurements become `float`, so no text numbers reach the build step. This removes the three traps in 4.4 at their source.
9. **Checks print a readable report**, one line per check with ✓ or ✗, and stop the pipeline before anything is saved if any check fails.

### 4.2 Names
- **Readable full words; abbreviate only where it's really needed.** Units stay as suffixes (`_kv`, `_mw`, `_pu`); established IDs keep `_id`.
- **Raw tables keep the raw TAMU column names** and get a suffix for their source: `_aux` for the `.aux` (`buses_aux`, `gen_aux`, `xfrms_aux`, …), `_m` for the `.m` (`buses_m`, `branches_m`, …). The raw names appear only in `read_files.py`, in merges and in the rename steps.
- **Output tables use the full-word names below.** `checks.py` checks each table's column names and order against this list.

| Table | Columns (in order) |
|---|---|
| `substations` | `substation_id, substation_name, latitude, longitude` |
| `buses` | `bus_number, bus_name, voltage_kv, area_id, area, zone_id, zone, substation_id, is_slack, load_snapshot_mw, angle_snapshot_deg, latitude, longitude` (`angle_snapshot_deg` added 2026-11-07) |
| `branches` | `branch_id, branch_name, from_bus_number, to_bus_number, circuit_number, branch_type, resistance_pu, reactance_pu, susceptance_pu, tap_ratio, rating_mw, in_service, flow_snapshot_mw` |
| `generators` | `generator_id, bus_number, unit_number, fuel, in_service, min_output_mw, max_output_mw, output_snapshot_mw, cost_quadratic, cost_linear, cost_fixed` |
| `interfaces` | `interface_id, interface_name, from_area_id, from_area, to_area_id, to_area, limit_mw` |

Cost curve: cost per hour = `cost_quadratic`·P² + `cost_linear`·P + `cost_fixed`, with P in MW (units $/MW²h, $/MWh, $/h).

### 4.3 The eight patterns
Nearly every line of the stage-2 scripts is one of these. When a line looks like noise, ask which one it is.

| Pattern | Plain English |
|---|---|
| `read_aux_section(text, "Bus")` | pull one section of the `.aux` out as a table |
| `.astype(int)` / `.astype(float)` | treat this text as a number |
| `pd.merge(left, right, ...)` | glue two tables side by side on a shared ID |
| `pd.concat([a, b])` | stack two tables on top of each other |
| `.rename(columns={...})` + `table[[...]]` | use readable names; keep only these columns |
| `.map(lookup)` | replace each ID with its name |
| `groupby([...]).cumcount()` | number the repeats: 1st, 2nd, 3rd circuit between the same buses |
| `(a != b).sum()` | count the rows where two things disagree |

### 4.4 Traps hit so far: notebooks, scripts and page (each one gets a comment where it matters)
| Trap | What happens | Rule |
|---|---|---|
| Text numbers in a merge | `ValueError: … merge on int64 and object columns` | convert keys right after reading |
| Text keys in a `.map` lookup | every result becomes `NaN` (all 2,000 areas, silently) | lookup keys are converted too |
| `astype(int)` on a measurement | 13.8 kV silently became 13 on 299 buses | IDs → `int`, measurements → `float` |
| Merging two full tables | duplicate columns `Latitude_x` / `Latitude_y` | trim each table before merging |
| Same quantity, different names | the `.aux` calls reactance `LineX` for lines and `LineX:1` for transformers | rename before stacking |
| Merging on the bus pair alone | 4,652 rows instead of 3,206 (parallel circuits cross-match) | merge on (from, to, repeat number); use `validate=` |
| `.shape()` / `.dtypes()` with parentheses | `TypeError: 'tuple' object is not callable` | attributes take no `()` |
| `= 3` instead of `== 3` | overwrites the column instead of comparing | `==` asks, `=` sets |
| Comparing sums of decimals exactly | `0.1 + 0.2` is `0.30000000000000004`, so an exact check fails | round sums before `check()`; picking a value (`.min()`) needs no rounding |
| `if` on a whole column | `The truth value of a Series is ambiguous` | reduce it first: `.sum()`, `.tolist()`, `.to_dict()` |
| Testing a script that imports another | `ModuleNotFoundError: No module named 'checks'` with `from source.build_tables ...` | run its tests from inside `source/` (section 3) |
| pandas numbers in `json.dumps` | `TypeError: Object of type int64 is not JSON serializable` (also `bool`, i.e. numpy's `bool_`); `float64` happens to pass | wrap single values picked out of a table in `int()` / `float()` / `bool()`; `to_dict("records")` and `Series.to_dict()` already give plain Python values (verified 2026-10-30) |
| An empty value in the JSON | `json.dumps` writes `NaN` by default, which is not valid JSON and breaks the page far from the cause | `json.dumps(..., allow_nan=False)` stops with `ValueError: Out of range float values are not JSON compliant: nan` |
| Grouping pairs written in either direction | 1,903 corridors instead of 1,890: 13 substation pairs appear as A→B and B→A | name the pair smaller ID first (`np.minimum` / `np.maximum`) before grouping; same for area pairs |
| A component name in lowercase (page) | `<page />` builds without error and draws an empty page | components start with a capital: `<Page />` (tested 2026-10-30) |
| JSX in a `.js` file (page) | `Build failed` | files with tags end in `.jsx` |
| The data marker written in a comment | `build_page`'s "found once" check would count 2 | never spell the `map-data` tag out anywhere but its one place in `index.html` |
| Re-ordering map layers in React | Leaflet keeps each line where it was first added, so re-added lines end up on top of the dots | a `redrawKey` (coloring + flowgate) in every corridor and substation key: a change re-adds all of them, lines first, dots after |
| Fractional zoom (`zoomSnap` 0.25) | stretched tiles with white seams and an uncovered strip | whole zoom steps only. White tile seams can also appear in Chrome at a browser zoom other than 100% (seen at 80% on a Retina screen); ⌘0 fixes it. A "tiles half a pixel larger" workaround made seams appear in the headless test, so it was not kept |
| react-leaflet `<Tooltip>` on its own | draws nothing (it needs a parent marker) | labels are text-only `Marker`s (`L.divIcon` with the name as plain text) |
| A generator marker over its substation | the dot under it can't be clicked | generator markers are not clickable (`interactive={false}`): the click reaches the dot, whose popup lists every unit |

---

## 5. Stage 2 scripts: the raw files → 5 CSVs

### 5.1 Layout
```
source/
  network.py        "the table of contents": read → build → check → save. Run this file.
  read_files.py     How do we get data out of the .m and the .aux?
  build_tables.py   How do we combine them into the five tables?
  checks.py         How do we know the tables are right?
```
Run from the `grid-model` folder: `python source/network.py`. Python looks for imported modules in the running script's folder, so inside the scripts `from read_files import ...` and `from checks import ...` work without any setup. Paths are built from the script's own location (`Path(__file__).resolve().parents[1]` = the `grid-model` folder), so the command works from anywhere.

```
case_ACTIVSg2000.m ─┐                     ┌─ substations.csv
                    ├─ read_files ─ raw ─ build_tables ─┼─ buses.csv
ACTIVSg2000.aux ────┘   (types fixed)     (+ agreement  ├─ branches.csv      ← checks.py report,
                                           checks)      ├─ generators.csv      then network.py saves
                                                        └─ interfaces.csv
```

### 5.2 `read_files.py`: get data out of the two files ✅ written 2026-10-25
| Section | Content |
|---|---|
| 1 `FILE LOCATIONS` | `GRID_MODEL_FOLDER`, `CASE_FILE`, `AUX_FILE` |
| 2 `COLUMN TYPES` | `COLUMN_TYPES`: one entry per raw table (all 13), each `{"int": [...], "float": [...]}`; `generator_costs_m` and `interf_elems_aux` have empty lists |
| 3 `read_aux_section(aux_text, section_name, which=1)` | reads one section (marker with trailing comma → header between `[ ]` → rows between `{ }` → `shlex.split`) |
| 4 `read_fuel_types(case_text)` | two `.split()`s around `mpc.genfuel = {` … `};`, then `re.findall(r"'([^']*)'", block)`. Renames `ng` → `gas`. 544 fuels in generator order |
| 5 `convert_columns(table, integer_columns, float_columns)` | converts the listed columns; works on a copy |
| 6 `read_case_file()` | `CaseFrames` → `buses_m`, `branches_m`, `generators_m`, `generator_costs_m`, each with `reset_index(drop=True)` (row labels 0, 1, 2, …) and types fixed, plus `fuel_types`. `CaseFrames` labels bus rows by bus *name* and `gen`/`branch` rows from 1, which is why the index is reset |
| 7 `read_aux_file()` | reads the 9 sections into `subs_aux`, `buses_aux`, `gen_aux`, `lines_aux`, `xfrms_aux`, `area_aux`, `zone_aux`, `interfaces_aux`, `interf_elems_aux` and fixes their types |
| 8 `read_all_raw_files()` | calls both, returns one dict `raw` with 14 entries (13 tables + `fuel_types`) |
| 9 self-test | `python source/read_files.py` prints each entry's size; importing the file prints nothing |

**Types to fix (`COLUMN_TYPES`, at the top of the file, so it's visible in one place):**

| Table | → `int` | → `float` |
|---|---|---|
| `buses_m` | `BUS_I, BUS_TYPE, BUS_AREA, ZONE` | — (CaseFrames reads every `.m` column as float already; `BASE_KV` **stays float**) |
| `branches_m` | `F_BUS, T_BUS, BR_STATUS` | — |
| `generators_m` | `GEN_BUS, GEN_STATUS` | — |
| `subs_aux` | `SubNum` | `Latitude, Longitude` |
| `buses_aux` | `BusNum, SubNum, AreaNum, ZoneNum` | `BusNomVolt` |
| `lines_aux` / `xfrms_aux` | `BusNum, BusNum:1, LineCircuit` (values like `" 1"` convert fine) | `LineR, LineX, LineAMVA` / `LineR:1, LineX:1, LineAMVA` |
| `gen_aux` | `BusNum, GenID` | — |
| `area_aux` / `zone_aux` | `AreaNum` / `ZoneNum` | — |
| `interfaces_aux` | `IntNum` | `FGLimA` |

### 5.3 `build_tables.py`: combine them into five tables ✅ written 2026-10-29
Sections 1–5 are one builder per output table; Section 6 is `build_all_tables(raw)`, which runs them in order, prints a heading before each table's agreement checks (`Buses (.m vs .aux)`, `Branches (.m vs .aux)`, `Generators (.m vs .aux)`, `Interfaces (.aux)`; substations has none) and returns a dict of the five (keys `substations`, `buses`, `branches`, `generators`, `interfaces`, as `check_final_tables` expects). No self-test block (like `checks.py`): `network.py` is what runs it. **Agreement checks run inside the builders**, at the moment both files' columns sit side by side ("check while you build"). They call `check(description, actual, expected)` from `checks.py`; the informational rating difference is a `check(..., 124)` too, since it was verified. **Each builder's quick test also ran its finished table through its checker** from `checks.py`, the first real test of Sections 4–8 of `checks.py`: all 54 ✓, and the wrong cases (deleted substation, changed area / reactance / bus order, deleted transformer, undone wind/solar fix, `"ZONE 7 8"`, `"AREA 7 7"`) each gave the expected ✗. Imports: `numpy` (`np.where`), `pandas`, `check` from `checks.py`. `raw` is never changed: `build_branches` works on `raw["branches_m"].copy()`; the other builders add columns only to new tables (from `rename` / `merge`).

| Function | Recipe (all verified on 2026-10-25) | Agreement checks (all expected 0) |
|---|---|---|
| `build_substations(raw)` | `subs_aux` → rename, round latitude/longitude to 6 decimals | — |
| `build_buses(raw)` | Trim `buses_aux` to 6 columns (`BusNum, BusName, SubNum, AreaNum, ZoneNum, BusNomVolt`) and `subs_aux` to 3 (`SubNum, Latitude, Longitude`). Merge ① `buses_m` ← bus info on `BUS_I`↔`BusNum`, `validate="one_to_one"`; merge ② ← coordinates `on="SubNum"`, `validate="many_to_one"`. Rename; `area`/`zone` via `.map` on lookups from `area_aux`/`zone_aux`; `is_slack = BUS_TYPE == 3`; round; select. **Since 2026-11-07** also `VA` → `angle_snapshot_deg` (13 columns); no agreement check for it, because the `.aux` `BusAngle` comes from an older solved state (8.3) | missing bus info · missing coordinates · `AreaNum`≠`BUS_AREA` · `ZoneNum`≠`ZONE` · \|`BusNomVolt`−`BASE_KV`\| > 0.01 |
| `build_branches(raw)` | Stack `lines_aux` + `xfrms_aux` (rename `LineR:1`/`LineX:1` → `LineR`/`LineX` first; `ignore_index=True`). Sort the `.aux` by (from, to, circuit); `pair_repeat = groupby([from, to]).cumcount()` on both sides, with the `.m` kept in file order. `branch_id` = `.m` row position. Merge on (from, to, `pair_repeat`), `validate="one_to_one"`. Rename; `branch_type = BranchDeviceType.str.lower()`; `in_service = BR_STATUS == 1`; `branch_name = "{from}-{to} ckt {circuit}"`; select | unmatched · row order changed · transformer ⇔ `TAP != 0` · \|`BR_R`−`LineR`\| > 1e-6 · \|`BR_X`−`LineX`\| > 1e-6. **Informational:** `RATE_A` vs `LineAMVA` differ on **124** branches (two releases; the `.m` wins) |
| `build_generators(raw)` | `.m` and `.aux` list units in the **same order**, so `unit_number = GenID` attaches by position (no merge: bus number isn't unique per unit). `fuel` from `read_fuel_types`. **Wind/solar gotcha:** for 97 of 109 wind/solar units the `.m` pins `PMAX = PMIN = PG` (the snapshot output); `APF` holds the nameplate for all 109. So for wind/solar `min_output_mw = 0`, `max_output_mw = APF`; for every other fuel `PMIN`, `PMAX` (`np.where`, a per-row choice). **Hydro stays as TAMU has it** (pinned on 20 of 25; no fix exists in the files, 8.3). Costs from `generator_costs_m` `C2, C1, C0` | `.aux` `BusNum` order ≠ `.m` `GEN_BUS` order (0 rows) |
| `build_interfaces(raw)` | a `for` loop splits each `IntElementDesc:1` (`"AREA 7 8"`) into words → `from_area_id = 7`, `to_area_id = 8` (`int()` here: the one type conversion outside `read_files.py`, because the numbers exist only after the split). Merge onto `interfaces_aux` (trimmed to `IntNum, FGName, FGLimA`) on `FGName`; `limit_mw = FGLimA`; area names via the area lookup; sort by `interface_id` and `reset_index(drop=True)` (the `.aux` lists them 13, 11, 12, …) | first word is always `AREA` |

### 5.4 `checks.py`: how we know the tables are right ✅ written 2026-10-25
| Section | What it does |
|---|---|
| 1 `FAILED_CHECKS` | a list at the top of the file; `check()` adds every ✗ to it. Python loads a file once per run, so `build_tables.py` and `network.py` share the same list |
| 2 `check(description, actual, expected)` | prints `  ✓ rows in buses: 2000`, or `  ✗ rows in buses: expected 2000, got 1998` (no thousands commas, on purpose), and remembers failures. `actual` must be one value, a list or a dict, never a whole column |
| 3 `stop_if_any_failed()` | all passed → `All checks passed.` and the program carries on; any failed → lists them and `sys.exit(1)` **before saving**, so `network.py && grid_map.py` stops too |
| 4–8 `check_substations_table(substations)`, `check_buses_table(buses)`, `check_branches_table(branches, buses)`, `check_generators_table(generators)`, `check_interfaces_table(interfaces)` | one checker per finished table (mirrors the builders): rows, column names and order, no repeats, nothing missing, and the values in sections 8.1–8.2. Counts per voltage/area/fuel/circuit are compared as whole dicts. 8 + 12 + 17 + 10 + 9 = **56 checks** (54 until 2026-11-07, when `check_buses_table` gained `slack bus angle (degrees)` = `[0.0]` and `lowest bus angle (degrees)` = −73.777618) |
| 9 `check_final_tables(tables)` | calls the five checkers in order, with a heading per table |

Once written, **`checks.py` is where the expected numbers live**; section 8 is the list it was written from. Sections 2–5 were tested with right and deliberately wrong inputs. Sections 6–9 were tested by Claude on stand-in tables built from `read_files.py` output (54 ✓, and the expected ✗ for a deleted branch, an undone wind/solar fix and a same-area flowgate); the reviewer's own test of each comes with its builder (5.3).

### 5.5 `network.py`: the table of contents ✅ written 2026-10-30
| Section | Content |
|---|---|
| Opening | header, call map; imports `GRID_MODEL_FOLDER`, `read_all_raw_files` (read_files), `build_all_tables` (build_tables), `check_final_tables`, `stop_if_any_failed` (checks). No `pandas` import: `.to_csv` is a method of each table |
| 1 `OUTPUT_FOLDER` | `GRID_MODEL_FOLDER / "data" / "processed"`, built from the script's location like `CASE_FILE` / `AUX_FILE`. Importing the file creates nothing |
| 2 `save_tables(tables, output_folder)` | `mkdir(parents=True, exist_ok=True)`, then one `<name>.csv` per dictionary key with `index=False`; prints `  buses.csv        2,000 rows` per file (plain lines, not checks). Every CSV reads back identical to its table (values and types, tested) |
| 3 `main(output_folder=OUTPUT_FOLDER)` + `if __name__ == "__main__": main()` | Step 1 read → Step 2 build → Step 3 `check_final_tables` + `stop_if_any_failed()` → Step 4 `save_tables`. The gate is the last line before saving |

**The two open points, settled in the outline:** the output folder is `OUTPUT_FOLDER` (Section 1). Tests stay out of `data/processed/` because both `save_tables` and `main` take the folder as an argument: `main`'s default is `OUTPUT_FOLDER`, used only by `python source/network.py`; quick tests pass `Path(tempfile.mkdtemp())`. **Wrong-case test for the gate:** `import checks; checks.FAILED_CHECKS.append('pretend failure')` before `main(temporary folder)` → the run stops after Step 3 with `1 check(s) failed, so nothing will be saved:` and exit code 1.

Console output of `python source/network.py | grep -v "✓"` (19 lines; checked 2026-10-30): `Step 1 of 4: reading the raw files`; `Step 2 of 4: building the five tables`, then the headings `Buses (.m vs .aux)`, `Branches (.m vs .aux)`, `Generators (.m vs .aux)`, `Interfaces (.aux)` (13 agreement checks: 5 + 6 incl. the 124 rating differences + 1 + 1); `Step 3 of 4: checking the finished tables`, then `Substations`, `Buses`, `Branches`, `Generators`, `Interfaces` (56 table checks since 2026-11-07) and `All checks passed.`; `Step 4 of 4: saving` and the five file lines (1,250 · 2,000 · 3,206 · 544 · 16 rows). `| grep -c "✓"` gives **69** (67 before 2026-11-07). Runs in about 1 s; a second run overwrites the CSVs without error. Run it in the `ce397` env: the base miniconda `python` has no `matpowercaseframes`.

**Data folder layout (since 2026-10-30):** `data/raw/ACTIVSg2000/` (`case_ACTIVSg2000.m`, `ACTIVSg2000.aux` — no longer in `Misc/` —, `contab_…`, `scenarios_…`, `ACTIVSg2000_contingencies.aux`, `raw_as_excel/`), `data/raw/Time_Series/`, and `data/processed/` (the five CSVs, about 0.5 MB, committed). **`data/raw/Time_Series/` is kept out of git** (`.gitignore`, since 2026-10-30): the load file is 106.7 MB, over GitHub's 100 MB limit, and the map doesn't use either file. Teammates download the two CSVs from TAMU's ACTIVSg2000 test-case page into that folder when the time series are needed (section 11).

---

## 6. Stages 3–5: the map

### 6.1 Layout
```
source/grid_map.py              How do we turn the five tables into a map?  (python source/grid_map.py)     ✅
web/grid_map/                   the page: a Vite + React project (the code only, never the data)            ✅
  vite.config.js                how Vite builds one HTML file; npm run dev serves output/ for live data
  index.html                    the page's frame: #root, the one data marker, the start of the code
  source/main.jsx               where the data comes from (inside the page, or output/ under npm run dev)
  source/Page.jsx               the layout and the four settings (theme, coloring, generators, flowgate)
  source/colors.js · sizes.js · shapes.js · format.js     map colors, sizes, fuel shapes, number text
  source/styles.css             the page's look (6 sections, light + dark)
  source/components/            Header, GridMap, CorridorLayer, SubstationLayer, GeneratorLayer,
                                NameLabels, Popups, SidePanel, Legend, FlowgateTable
  built/index.html              made by npm run build: the page with an empty data marker (0.4 MB)
output/grid_map.json            everything the page shows (written by grid_map.py)                          ✅ 1.5 MB
output/grid_map.html            the finished map: built/index.html + the JSON, one file                     ✅ 1.9 MB
output/grid_map.png             a 3840 × 2160 screenshot for slides (6.3)                                   ✅ 1.0 MB
package.json · package-lock.json · node_modules/ · environment.yml · .gitignore   at the grid-model root (2)
```
**Two commands, two jobs:** `npm run build` turns the page code into `built/index.html` (only after the page code changes; needs Node); `python source/network.py && python source/grid_map.py` turns the raw files into the finished map (69 + 36 = 105 ✓; needs `built/index.html` but not Node). While working on the page, `npm run dev` serves a live page at `http://localhost:5173/` that redraws on every save and reads `output/grid_map.json`. Whether `web/grid_map/built/` and `output/` are committed (so teammates without Node can rebuild the map) is a team call. `grid_map.py` prints its own check report.

### 6.2 `grid_map.py`: Python does every calculation ✅ written 2026-10-30 (Sections 1–11), extended the same day (Sections 1, 6, 11–13)
Reads the five CSVs (not the network code), so the map side depends only on files on disk. The folder is a setting at the top of the file (default `data/processed/`), so the same script can later draw a scenario (section 11, item 3). **Checks run inside each builder** ("check while you build", as in `build_tables.py`), through `check()` from `checks.py`.

| Section | Content | Checks (all ✓ on 2026-10-30) |
|---|---|---|
| Opening | header, call map with each section's check count; imports `json`, `Path`, `numpy`, `pandas`, and `check`, `stop_if_any_failed` from `checks.py` (which imports only `sys`, so no raw-file code comes along) | — |
| 1 `GRID_MODEL_FOLDER`, `INPUT_FOLDER`, `OUTPUT_FOLDER`, `PAGE_FOLDER` | its own `Path(__file__).resolve().parents[1]` line (not imported from `read_files.py`); `data/processed`, `output`, `web/grid_map`. Importing creates nothing | — |
| 2 `read_tables(input_folder)` | the five CSVs → dict with the keys of `build_all_tables()`; the CSVs keep their types (IDs `int64`, flags `bool`), so no second conversion. A missing file stops with `FileNotFoundError` | 1: rows per table `{1250, 2000, 3206, 544, 16}` |
| 3 `place_branches(branches, buses)` | a copy of branches + 9 columns looked up through each end's bus: `from/to_substation`, `from/to_voltage_kv`, `voltage_kv` (**the higher end**, `np.maximum`: TAMU lists 840 of 861 transformers low side first), `from/to_area_id`, `is_internal`, `is_tie`. 3,206 × 22 | 5: 860 internal = `{transformer: 860}`; between = `{line: 2345, transformer: 1}`; that transformer is `['7161-7292 ckt 1']`; 131 ties |
| 4 `place_generators(generators, buses)` | a copy of generators + `substation_id`, `area` (name), `latitude`, `longitude`. 544 × 15 | 1: units without a substation 0 |
| 5 `build_substation_markers(substations, buses, placed_branches, placed_generators)` | `for` loop over the 1,250 substations; area and zone from the first bus (safe: checked); lists of buses `{bus_number, bus_name, voltage_kv}`, internal transformers `{branch_name, from_voltage_kv, to_voltage_kv, rating_mw}`, units `{generator_id, unit_number, fuel, max_output_mw}` | 8: 0 substations in more than one area / zone; 1,250 markers; 266 with a transformer; the four coordinate extremes of 8.2 |
| 6 `build_corridors(placed_branches, substations, interfaces)` | the 2,346 between-substation branches, pair named smaller ID first, `groupby` → one dict per pair; `voltage_kv` = highest circuit, `voltages_kv` = all, highest first; `total_rating_mw` rounded to 2 decimals; `is_tie` = any circuit is a tie; **`from_name` / `to_name`** (the end substations' names) and **`flowgate_name`** (a tie corridor's flowgate, from a lookup area pair → flowgate name; `None`/`null` for the 1,764 others), added 2026-10-30 so the page never looks anything up | 8: 1,890 corridors; circuits per corridor; 2,346 circuits; 27 mixed; mixes per label (`"115+230"` …); 126 tie corridors; corridor ends without a name 0; **tie corridors per flowgate** (8.2) |
| 7 `build_generator_markers(placed_generators, substations)` | `groupby(["substation_id", "fuel"])` → capacity (2 decimals), unit count, coordinates, substation name | 3: 188 groups; 188 substations (so one fuel each); 99,410 MW |
| 8 `find_area_ties(placed_branches, interfaces)` | ties' area pair named smaller ID first; for each of the 16 flowgates, count the ties joining its two areas (in either direction) | 2: ties per flowgate (8.2); 131 ties assigned |
| 9 `build_summary(tables, placed_generators, corridors, generator_groups, flowgates)` | `counts` (9 numbers), `total_capacity_mw`, capacity by fuel and by area in whole MW, largest first | 2: capacity by fuel (8.1), by area (8.2) |
| 10 `write_map_data(map_data, output_folder)` | `mkdir`; `json.dumps(..., allow_nan=False)`; `write_text`; prints `grid_map.json  1.5 MB`; reads the file back with `json.loads` | 2: items per list `{1250, 1890, 188, 16}`; summary read back unchanged |
| 11 `build_page(page_folder, output_folder)` | reads `<page_folder>/built/index.html` (a clear `FileNotFoundError` saying "run npm run build" when missing) and `<output_folder>/grid_map.json` as text; finds the one data marker `<script id="map-data" type="application/json">null</script>`; writes `</` as `<\/` in the data (a name containing `</script>` would otherwise end the data early; JSON reads `\/` as `/`); swaps the marker for a tag holding the data; **returns** the finished page (writes nothing) | 4: data marker found once; `"</"` left in the data 0; data reads back unchanged; marker left 0 |
| 12 `write_page(page_text, output_folder)` | writes `grid_map.html`, prints `  grid_map.html    1.9 MB`. Kept apart from Section 11 so the stop gate sits between checking and writing, as in `network.py` | — |
| 13 `main(input_folder=INPUT_FOLDER, output_folder=OUTPUT_FOLDER, page_folder=PAGE_FOLDER)` + `if __name__ == "__main__"` | Step 1 read → Step 2 place (headings `Branches`, `Generators`) → Step 3 build (headings `Substation markers`, `Corridors`, `Generator markers`, `Flowgates`, `Summary`) + `stop_if_any_failed()` → Step 4 write the JSON + `stop_if_any_failed()` → **Step 5 `build_page` + `stop_if_any_failed()` + `write_page`**. `All checks passed.` therefore prints three times | **36 ✓ in all** |

**Decisions settled in the outline (2026-10-30):** the input folder is a setting (Section 1) and an argument of `main`; `check()` and `stop_if_any_failed()` are reused from `checks.py` (one report style, one failure list, one gate), so tests run from inside `source/`; tests never write into `output/` because `write_map_data`, `build_page` / `write_page` and `main` take their folders as arguments and tests pass `Path(tempfile.mkdtemp())`. Changes from the original plan: `is_tie` moved into `place_branches` (where every per-branch lookup happens), so `find_area_ties` only counts; `place_generators` added (substation, area and coordinates looked up once, used by Sections 5, 7 and 9); `build_page` became two sections (build + check, then write) and reads the page Vite built rather than a template with five placeholders (6.3).

**Console output** of `python source/grid_map.py | grep -v "✓"` (checked 2026-10-30): `Step 1 of 5: reading the five tables` · `Step 2 of 5: placing branches and generators` · `Branches` · `Generators` · `Step 3 of 5: building the map pieces` · `Substation markers` · `Corridors` · `Generator markers` · `Flowgates` · `Summary` · `All checks passed.` · `Step 4 of 5: writing the map data` · `  grid_map.json    1.5 MB` · `All checks passed.` · `Step 5 of 5: building the page` · `All checks passed.` · `  grid_map.html    1.9 MB`. Runs in about 2 s. **Wrong cases tested** (each gave the expected ✗): last branch row deleted; empty folder (`FileNotFoundError`); bus 1001 moved to area 3 (135 ties); bus 7292 moved into substation 998 (4 ✗); bus 1004 removed (1 unit without a substation); bus 1004 in area "West" (1 substation in two areas); substation 1 at latitude 40; `7161-7292 ckt 4` dropped (circuit counts); generator 34 relabelled coal (189 groups); flowgate Far West–North pointed at area 4 (128 ties assigned); generator 0 moved to West (capacity by area); a corridor removed before writing; a `NaN` latitude (`ValueError`); a pretend failure (stops before writing, exit code 1, no file). **Added with Sections 6 and 11–13:** the data marker renamed in the built page (✗ marker found 0, exit code 1, only `grid_map.json` written); no built page (`FileNotFoundError … run npm run build`, exit code 1); substation 1 named `ODESSA </script><b>2` (36 ✓, the name reaches the page as `<\/script>` and the page still loads); substation 1 without a name (✗ corridor ends without a name, stops before writing).

**JSON shape as built** (corridors carry their own coordinates and names, so the page never looks anything up; keys added beyond the original plan are marked +, keys added for the page on 2026-10-30 ++):
```
summary          {counts: {substations, buses, lines, transformers, generating_units, corridors,
                  generator_groups, flowgates, ties} +, total_capacity_mw +,
                  capacity_by_fuel, capacity_by_area}                    (whole MW, largest first)
substations      [{id, name, latitude, longitude, area, zone, voltages_kv, has_transformer,
                   buses: [{bus_number, bus_name, voltage_kv}],
                   transformers: [{branch_name, from_voltage_kv, to_voltage_kv, rating_mw}],
                   generators: [{generator_id, unit_number, fuel, max_output_mw}]}]
corridors        [{from_substation, to_substation, from_name ++, to_name ++,
                   coordinates: [[lat, lon], [lat, lon]], voltage_kv, voltages_kv +, circuit_count +,
                   total_rating_mw, is_tie, flowgate_name ++ (null unless is_tie),
                   circuits: [{branch_name, voltage_kv, branch_type, rating_mw, reactance_pu}]}]
generator_groups [{substation_id, substation_name +, fuel, capacity_mw, unit_count, latitude, longitude}]
interfaces       [{interface_name, from_area, to_area, limit_mw, tie_count}]
```
Ranges the page will need for its scales: corridor `total_rating_mw` 98–6,292 MW; generator group `capacity_mw` 0–4,786.72 MW (the 0 is AUSTIN 3's two hydro units, pinned at 0 MW, 8.3).

### 6.3 The page ✅ built 2026-10-30 (six stages; React, at the reviewer's request)
Planned as six steps in plain JavaScript (approved 2026-10-30), then **switched to React + react-leaflet** in the same session at the reviewer's request, as a Vite project that builds the page into one HTML file. Leaflet `1.9.4` comes from npm (the planned `vendor/` download was dropped). Python still does every calculation; the page only draws. Stage 1 was handed over piece by piece (format 3.1 B); from stage 1 hand-off 3 on, Claude applied the code itself (section 3).

| Stage | What it adds | Files | Checked (headless Chrome, 2026-10-30) |
|---|---|---|---|
| **1. Page shell** (P1) | build chain, layout, base map fitted to Texas | `vite.config.js`, `index.html`, `main.jsx`, `Page.jsx`, `Header.jsx`, `GridMap.jsx`, `styles.css` | `npm run dev`: `grid_map: data from grid_map.json (dev mode)`, `map: fitted to Texas, zoom 6`; built file alone: "no data" note, Texas still drawn |
| **2. `grid_map.py` additions** (P1) | corridor end names, flowgate names, `build_page`, `write_page`, Step 5 | `source/grid_map.py` (6.2) | 36 ✓; `output/grid_map.html` 1,879,845 bytes |
| **3. Transmission layer** (P1, **map done**) | 1,890 corridors colored by voltage, width √rating (1–6 px), 115 kV drawn first; 1,250 substation dots (8 px), 266 ringed; popups | `colors.js`, `sizes.js`, `format.js`, `Popups.jsx`, `CorridorLayer.jsx`, `SubstationLayer.jsx` | `drawn 1890 corridors (115 kV 1006 · 161 kV 548 · 230 kV 182 · 500 kV 154), colored by voltage` · `drawn 1250 substations (266 ringed), colored by voltage`; clicking O DONNELL 1 and FANNIN – VICTORIA 3 opens the right popups |
| **4. Generators + side panel** (P2) | 188 markers (shape by fuel, color by fuel family, area ∝ capacity, 10–34 px); counts, capacity bars, legend | `shapes.js`, `GeneratorLayer.jsx`, `SidePanel.jsx`, `Legend.jsx` | `drawn 188 generator markers (gas 79 · coal 16 · nuclear 2 · wind 75 · solar 8 · hydro 8)` · `side panel: 9 counts, 6 fuels, 8 areas, 16 flowgates`; every panel number equals `summary` |
| **5. Areas + flowgates** (P3) | "color by area" switch (lines gray, 126 ties dark, generators hidden); flowgate table; a click highlights that flowgate's ties and zooms to them | `FlowgateTable.jsx`, `Page.jsx` state, `GridMap.jsx` `ZoomToFlowgate` | `… colored by area, 126 highlighted`; North–North Central `22 highlighted`; North Central–South: "a limit but no ties in the files"; the 16 tie counts equal 8.2 |
| **6. Polish** (P3) | light/dark theme (Esri dark gray tiles), names from zoom 10, sources and credits, PNG for slides | `Header.jsx` button, `NameLabels.jsx`, `styles.css` dark colors | `theme: dark`; 123 names in view over Houston at zoom 11; narrow window (600 px) puts the panel under the map |

**What the page shows** (`output/grid_map.html`): a header with the theme button; the map (Esri light or dark gray base map, zoom buttons, km/mi scale bar, credits); a side panel with the view switches (color by voltage / by area, show generators), a legend that follows the switches, the grid in numbers (`summary.counts`), generating capacity by fuel and by area (bars, scaled to the largest), the 16 flowgates (limit MW, tie circuits), and the sources. Popups: a **substation** (name, ID, area, zone, voltages; tables of buses, transformers, generating units); a **corridor** (end names, circuit count, voltages, total MW, the flowgate when it is a tie; one row per circuit with kV, type, rating, reactance). A click on a generator marker goes through to its substation, whose popup lists each unit.

**Colors** (in `colors.js`; chosen with a colorblind-safety checker against the base map's land color, light `#efefef`, dark `#414143`):

| Group | Light | Dark | How it was checked |
|---|---|---|---|
| Voltage 115 · 161 · 230 · 500 kV | `#5598e7 #2a78d6 #1c5cab #0d366b` | `#3987e5 #6da7ec #9ec5f4 #cde2fb` | one hue in ordered steps (the order shows in the color); the lightest clears 2:1 on the map (2.60:1 light, 2.80:1 dark). A first ramp starting at `#86b6ef` failed (1.82:1) |
| Fuel families: fossil (gas, coal) · nuclear · renewable (wind, solar, hydro) | `#eb6834 #6250d6 #1baf7a` | `#d95926 #9085e9 #199e70` | no set of 6 colors stays tellable apart on a map (every pair can touch), so color marks the **family** and each fuel has its own **shape** (circle, square, hexagon, triangle, diamond, drop). Passes all pairs; below 3:1 contrast, relieved by a dark outline, the legend and the popups |
| Areas: Far West orange, North blue, West aqua, South yellow, North Central red, South Central violet, Coast magenta, East green | same hues, dark steps | 8 colors can't all be distinct pairwise, but only **neighboring** areas touch: the 15 area pairs with substations within 60 km are exactly the 15 flowgates with ties (North Central and South are never closer than 60 km). Of 40,320 assignments, this one keeps all 15 neighbor pairs distinct in both themes (normal vision ≥ 19.3, colorblind ≥ 6.5, legal because the area is also named in the legend and popups). North is blue like the voltages, so in area view the lines turn gray |
| Other | ink `#1f2328`, quiet lines `#a3a29d`, dot ring `#ffffff` | `#f0efec`, `#7d7c78`, `#1f1f1f` | ties and the selected flowgate use the ink color, thicker |

**Decisions made while building (2026-10-30):** ringed dots for substations with a transformer (canvas markers can't be square); generator markers are not clickable, so clicks reach the substation dot underneath (otherwise 188 substations' popups are unreachable); generators are hidden while coloring by area (their colors would mix with the areas'); one shared popup for the whole map; whole zoom steps only (a quarter-step zoom stretched the tiles and showed seams); names drawn as text-only markers, never as HTML; the side-panel bars and the line widths/marker sizes are display scales computed by the page (`sizes.js`), never data.

**How to look at it:** `open output/grid_map.html` (double-click works too). Console (⌘⌥J) on opening: `grid_map: data inlined in the page` · `map: fitted to Texas, zoom 6` · `side panel: 9 counts, 6 fuels, 8 areas, 16 flowgates` · the three `drawn …` lines above. If thin white lines cross the base map, the browser zoom is not 100% (⌘0); Chrome leaves tile seams at other zooms. **The PNG for slides** (3840 × 2160, about 1 MB), from `grid-model`: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --window-size=1920,1080 --force-device-scale-factor=2 --virtual-time-budget=15000 --screenshot="$PWD/output/grid_map.png" "file://$PWD/output/grid_map.html"`.

**Open:** a check in a second browser (Safari) and on a teammate's machine; whether `web/grid_map/built/` and `output/` are committed (team call, 6.1); internet is needed only for the base-map tiles (the grid, panel and popups draw offline).

---

## 7. Agenda and done-when
1. ~~**`read_files.py`**~~ ✅ 2026-10-25
2. ~~**`checks.py`**~~ ✅ 2026-10-25
3. ~~**`build_tables.py`**~~ ✅ 2026-10-29 (6 sections; 13 agreement + 54 table checks = 67 ✓)
4. ~~**`network.py`**~~ ✅ 2026-10-30 (3 sections; `python source/network.py` → 67 ✓, five CSVs in `data/processed/`)
5. ~~**`grid_map.py`**~~ ✅ 2026-10-30 (13 sections; 36 ✓; `output/grid_map.json` 1.5 MB and `output/grid_map.html` 1.9 MB)
6. ~~**The page, P1 → P2 → P3**~~ ✅ 2026-10-30 (6.3, six stages, React; every done-when met: 1,250 substations and 1,890 corridors colored by voltage with working popups; 188 generator markers, side panel equal to `summary`, legend; area coloring, 126 ties highlighted, 16 flowgates with 8.2's tie counts, light/dark, credits, PNG)
7. ~~**Map review**~~ ✅ 2026-11-07: the team looked at `output/grid_map.html`, all good. (Kept for the record: (a) the reviewer reads the page code (3.3 layout; start with `Page.jsx`, then `GridMap.jsx` and one layer) and opens the map in Safari and at 100% zoom; (b) team calls: commit `web/grid_map/built/`, `output/`, `data/processed/`, `environment.yml`, `package*.json`; (c) choose the first item of section 11.)
8. ~~**Bus angles**~~ ✅ 2026-11-07: `angle_snapshot_deg` added to `buses.csv` (`build_tables.py`, `checks.py`, `network.py` comments); rebuild 69 + 36 ✓; `grid_map.json` and `grid_map.html` byte-identical to before.
9. **Next:** the market simulation (11 item 2, ladder in 11.1): roles and dates in `TEAM_PLAN.md`, requirements in `SCRIPT_BRIEFS.md`. Order agreed 2026-11-07: DC-OPF → results layer on the map (replaces the snapshot layer, 11 item 1) → an "ERCOT 2026" scenario (11 item 4).

**Map done (2026-10-30):** `npm run build` and `python source/network.py && python source/grid_map.py` run clean (67 + 36 ✓), and `output/grid_map.html` shows the whole grid with working popups.

---

## 8. Expected values (verified against the data on 2026-10-25)

### 8.1 Stage 2 tables
| Check | Expected |
|---|---|
| Rows | substations 1,250 · buses 2,000 · branches 3,206 · generators 544 · interfaces 16 |
| Buses | slack: exactly 1, bus 7098, angle 0° · lowest angle −73.777618° (bus 5062, North Central; added 2026-11-07) · substations used 1,250 · 984 substations have 1 bus, the largest has 16 · no missing coordinates, area or zone |
| Bus voltages (kV) | 115: 826 · 161: 453 · 13.8: 278 · 230: 152 · 500: 120 · 18: 96 · 13.2: 21 · 20: 20 · 24: 20 · 22: 14 (the low ones are generator terminals) |
| Buses per area | North Central 483 · Coast 432 · South Central 358 · South 196 · East 160 · West 147 · North 133 · Far West 91 |
| Branches | line 2,345 · transformer 861 · all in service · circuit numbers 1: 2,667 · 2: 420 · 3: 83 · 4: 23 · 5: 5 · 6: 3 · 7: 2 · 8: 2 · 9: 1 |
| Parallel circuits | 2,668 distinct bus pairs; 419 pairs have ≥ 2 circuits (957 rows); pair 7087–7127 has 9; pair 1071–1019 has only circuit 2 |
| Line voltages | 115 kV: 1,308 · 161: 669 · 230: 210 · 500: 158 · median rating 115: 221 · 161: 251 · 230: 548 · 500: 2,020 MW · 14 same-voltage (regulating) transformers |
| Generators | capacity gas 63,810 · coal 14,502 · wind 12,574 · nuclear 5,139 · hydro 2,603 · solar 782 MW, **total 99,410 MW** · fuels gas 367 · wind 87 · coal 39 · hydro 25 · solar 22 · nuclear 4 · in service (snapshot) 432 · unit number 1: 485 units |
| Interfaces | limits 561 (Far West–North) to 18,450 MW (East–North Central) |
| Areas | 1 Far West · 2 North · 3 West · 4 South · 5 North Central · 6 South Central · 7 Coast · 8 East (the names of ERCOT's 8 weather zones; ERCOT's "Southern" is "South" here) |

### 8.2 Map numbers
| Check | Expected |
|---|---|
| Ties per flowgate | Far West–North 3 · Far West–West 14 · North–West 4 · North–North Central 22 · South–West 4 · South–South Central 15 · North Central–West 10 · North Central–South 0 · North Central–South Central 6 · South Central–West 9 · Coast–South 6 · Coast–South Central 11 · Coast–East 7 · East–North 1 · East–North Central 13 · East–South Central 6 |
| Capacity by area (MW) | Far West 5,552 · North 5,936 · West 6,159 · South 8,790 · North Central 17,956 · South Central 17,047 · Coast 26,553 · East 11,416 |
| Coordinates | latitude 25.9131–35.830763, longitude −104.624514 to −94.367277 (all inside Texas) |
| Placing (added 2026-10-30) | every substation lies in exactly **one area and one zone** · 860 branches inside one substation (all transformers), 2,346 between (2,345 lines + `7161-7292 ckt 1`) · 131 ties, none inside a substation |
| Corridors (added 2026-10-30) | 1,890; **126 tie corridors**, and no corridor mixes tie and non-tie circuits · grouping by the pair as written gives **1,903** (13 substation pairs appear in both directions; e.g. corridor 15–46 holds `1019-1071 ckt 1` and `1071-1019 ckt 2`) · total rating per corridor 98–6,292 MW · per voltage 115 kV 1,006 · 161 kV 548 · 230 kV 182 · 500 kV 154 |
| Tie corridors per flowgate (added 2026-10-30) | Far West–North 3 · Far West–West **13** · North–West 4 · North–North Central 22 · South–West 4 · South–South Central 15 · North Central–West **8** · North Central–South Central 6 · South Central–West 9 · Coast–South **4** · Coast–South Central 11 · Coast–East 7 · East–North 1 · East–North Central 13 · East–South Central 6 (126; North Central–South none). The three in bold are below the tie-circuit counts above because parallel circuits share one corridor |
| Area neighbors (added 2026-10-30) | the 15 area pairs with two substations within 60 km are exactly the 15 flowgates with ties (closest: Coast–South 4.3 km); North Central and South are never within 60 km (used for the area colors, 6.3) |
| Substations by highest voltage (added 2026-10-30) | 115 kV 658 · 161 kV 391 · 230 kV 81 · 500 kV 120 (every substation has a transmission bus) |
| Generator groups (added 2026-10-30) | 188; capacity 0–4,786.72 MW; ODESSA 1 (substation 46): 10 gas units, 1,725.78 MW; the most units at one substation: 13 (substation 1105) · AUSTIN 3 (substation 740): 2 hydro units, **0 MW** |
| JSON and page (added 2026-10-30) | `output/grid_map.json` **1,466,316 bytes** (1.5 MB; 1,325,046 before the corridor names) · `web/grid_map/built/index.html` 413,533 bytes · `output/grid_map.html` **1,879,845 bytes** (1.9 MB) · `python source/grid_map.py` → 36 ✓ in about 2 s · `output/grid_map.png` 3840 × 2160 |

### 8.3 Data facts
- **Raw inputs.** `data/raw/ACTIVSg2000/case_ACTIVSg2000.m` (MATPOWER, Aug 2018, canonical): electrical data. `data/raw/ACTIVSg2000/ACTIVSg2000.aux` (PowerWorld text export, Feb 2018, older): coordinates, names, bus → substation, circuit numbers, line vs transformer, unit numbers, area/zone names, flowgates. **When they disagree, the `.m` wins**; take from the `.aux` only what the `.m` lacks, and check the fields both have.
- **`.aux` layout.** Each section is `DATA (Name, [col, …])` (the header can wrap) → `{` → one record per line → `}`. Values are separated by spaces, text is in double quotes, and `""` = empty. Spaces inside names need `shlex.split` (a plain `.split()` breaks 795 of 1,250 substation lines). `Branch` appears twice (lines, then transformers). The file has 24 `DATA` sections (we read 9); `<SUBDATA …>` blocks inside records occur only in `PWCaseInformation` and `Contingency`, which we don't read. `#` and apostrophes appear inside quoted text (e.g. `O'DONNELL`), so only double quotes group text. Bus coordinates in the `Bus` section are in `Latitude:1`/`Longitude:1`; plain `Latitude`/`Longitude` there are empty (we use the substation's).
- **IDs.** `bus_number`, `substation_id`, `area_id`, `zone_id`, `interface_id` = TAMU's numbers (buses 1001–8160, not consecutive). `branch_id`, `generator_id` = 0-based row position in the `.m`.
- **Branches.** Ratings (`RATE_A`) 19–4,352 MW, never 0; `RATE_B`/`RATE_C` are 0 on every branch (unused), as are the `.aux` rating sets `LineAMVA:1` … `:14`. Taps are 1 on all 861 transformers, 0 on all lines. No phase shifters (`SHIFT` 0 everywhere). 55 `.aux` line circuits are written with a leading space (`" 1"`); `int` conversion handles them. The `.m` and `.aux` list every pair in the same orientation. Parallel circuits never differ in reactance; 6 groups differ in resistance, rating or type, and all match in the right order. **Never deduplicate parallel circuits.**
- **What "transformer" means here** (checked 2026-10-30). TAMU doesn't define it by voltage: the `.m` marks a transformer with `TAP` ≠ 0 (`TAP = 0` = line), and the `.aux` declares it (`BranchDeviceType = "Transformer"`, with its own section: winding kV, tap control). Both agree on all 861. **840 of the 861 list the low side first** (e.g. `1006-1005`: 13.8 → 115 kV), 7 the high side first, and **14 have the same voltage on both sides** (fixed tap 1, no phase shift, so electrically identical to a line). 13 of those 14 sit inside one substation, between neighbouring bus numbers, with their own reactance. **The 14th, `7161-7292 ckt 1`, is the only transformer between two substations:** HOUSTON 5 (998; 29.9417, −95.5306) – HOUSTON 69 (1073; 29.957234, −95.503258), 3.15 km (1.96 mi) apart. It shares its corridor with three lines (ckts 2–4) with identical R, X and B (0.00143 / 0.00999 / 0.00163 pu); TAMU's snapshot puts exactly 190.36 MW on each of the four; TAMU's contingency list calls it `Transformer`. Rating: `.aux` 221.1 MW, `.m` **331.65 = 1.5 × 221.1** (so it is one of the 124 rating differences: an uprate between releases), against 300 MW per line. Most likely a labelling leftover rather than a regulating transformer, but nothing in the files says so. **Decision (2026-10-30): keep TAMU's labels** (861 transformers): stage 2 copies TAMU faithfully (section 2), the DC-OPF only uses reactance, rating and status, and relabelling would create 13 zero-length "lines" inside substations. A deliberate relabel would belong in the scenario layer (11 item 3).
- **How pandapower converts the `.m`** (run 2026-10-30 with `from pandapower.converter.pypower.from_ppc import from_ppc`; `pandapower.converter.from_ppc` does not exist). Its rule (`_branch_to_which`): a **line** when both ends have the same base kV, `TAP` is 0 or 1 and `SHIFT` is 0; a **transformer** only when `TAP` is neither 0 nor 1, or `SHIFT` ≠ 0; anything else an **impedance** element. Result for our case: **2,359 lines, 0 transformers, 847 impedances** (every TAMU tap is 1). So pandapower's element counts will never match ours; compare branches by (from bus, to bus, circuit order), not by type (11 item 2).
- **Map-side facts** (checked 2026-10-30): every substation lies in one area and one zone, so a marker can take both from any of its buses; area pairs and substation pairs must be named smaller ID first before grouping (8.2, 4.4).
- **Generator limits** (checked 2026-10-29). Gas, coal and nuclear: `PMIN` = 30% of `PMAX` on every unit, none pinned. **Wind/solar:** 97 of 109 pinned at `PMIN = PMAX = PG`; the other 12 (11 offline, 1 at its maximum) have `PMIN` = 30% of `PMAX`; `APF` = nameplate on all 109, hence the fix in `build_generators` (min 0, max `APF`). **Hydro:** 20 of 25 have `PMIN = PMAX` (18 at their snapshot output, 2 online at 0 MW); there is no fix in the files: hydro `APF` is not the nameplate (1,106 MW in all), and the older `.aux` `GenMWMax` is higher on 5 units (3,279 MW in all), but the `.m` wins. TAMU keeps hydro constant by design: the time series cover only area loads (`scenarios_ACTIVSg2000.m`) and 22 solar + 87 wind units, no hydro. So the base table keeps hydro's `PMIN`/`PMAX` as they are (2,603 MW = TAMU's scheduled output, not nameplate; hydro costs are 0). All 544 cost curves are quadratic (`MODEL` 2, `NCOST` 3); only gas and coal have `C2` > 0.
- **Voltages.** The `.aux` stores the low voltages with rounding leftovers (`13.199999809…`, `13.800000190…`); the `.m` has clean `13.2`/`13.8`, which is one reason `voltage_kv` comes from `BASE_KV` and the agreement check allows 0.01. Every line has the same voltage at both ends; only transformers change voltage.
- **Interfaces (flowgates).** Each of the 16 is "all branches crossing the border between two areas" (`"AREA 7 8"`), with one limit on their total flow, monitored `FROM -> TO` (`IntMonDir`). Compared with the sum of their ties' `.aux` ratings (`LineAMVA`): **11 equal it exactly** (so they can never bind before a line does); **2 are tighter** and can bind: Far West–West 3,599 MW vs 8,199, North Central–West 9,260 vs 11,555 (both West exports); 3 are looser (South–West, South–South Central, East–North Central); North Central–South has no ties at all. With the `.m` ratings only 9 match, so TAMU set the limits from the older `.aux` release. Whether a limit applies in one direction or both is a decision for the DC-OPF.
- **TAMU's snapshot hour** (checked 2026-11-07). It is one solved AC power flow stored in the `.m` (`PD`, `PG`, `PF`, `VA`), not one of the 8,784 time-series hours (its load, 67,109.21 MW, is above the series' peak of 66,276 MW). Load 67,109.21 MW at 1,125 buses; generation 68,724.74 MW from 430 units (gas 43,457 · wind 8,962 · coal 8,645 · nuclear 4,822 · hydro 2,436 · solar 402); so **losses 1,615.53 MW** (2.4%). Generation is the snapshot's *dispatch*; the 99,410 MW on the page is installed capacity. Nothing is congested: the most loaded corridor circuit is at 77.2%, the most loaded branch overall is an internal transformer at 91.9% (`3056-3053 ckt 1`), the busiest flowgate is Far West–West at 1,652.6 of 3,599 MW (46%).
- **Bus angles** (added 2026-11-07). `VA` (degrees) is filled on all 2,000 buses: slack bus 7098 at 0°, every other bus below −1°, the lowest −73.777618° (bus 5062). The `.aux` `BusAngle` differs from it on 1,990 buses (up to 0.61°): an older solved state, like the 124 rating differences, so the `.m` wins and there is no agreement check. **Why it was missing:** the bus columns were narrowed to the map's needs on 2026-10-25 and `VA` was missed, although `PG` and `PF`, kept as the DC-OPF's answer key, are results of the same power flow. Still left out on purpose: `VM` (0.977–1.040 pu; AC only), `QD`, `QG`, `QF`, `QT` (reactive; AC only), `PT` (to-end flow; `PF + PT` = a branch's losses), and `LAM_P` / `LAM_Q` (filled, but −2,026 to +2,705, not believable $/MWh; look into them before trusting them).
- **A DC power flow on TAMU's dispatch** (tried 2026-11-07 with scipy, outside the codebase). Solving B·θ = P with TAMU's outputs and loads as they are gives angles **38.3°** off TAMU's (median) though flows stay close (median 2.1 MW): a lossless model needs generation = load, so the 1,615.53 MW surplus lands on the slack bus and shifts the reference. With the losses spread over the loads first (load × 1.024), the angles agree to **0.34°** (median; largest 3.1°) and flows to 1.7 MW (median; 95th percentile 9.3 MW). That is the first test the DC model must pass. The MISSION corridor shows the same physics by hand: (θ_from − θ_to) / x × 100 gives −147.7 and +157.3 MW against TAMU's −153.3 and +158.7.
- **Mixed-voltage corridors can flow both ways** (checked 2026-11-07). 3 of the 27 mixed-voltage corridors carry power in opposite directions on their circuits: MISSION 4–MISSION 1 (230 kV 2 × 153.3 MW one way, 115 kV 3 × 158.7 MW back), SAN MARCOS–KYLE, SUGAR LAND 2–PASADENA 1. Not a data error: circuits at different voltages join *different buses*, each pair with its own angle difference, and the transformers in each substation separate the voltage levels (a loop flow). Circuits between the *same* two buses always agree (all 332 bus pairs with ≥ 2 circuits). Consequences for any flow layer: a corridor's net flow can hide its circuit flows (MISSION: net 169.6 MW), and net ÷ total rating understates loading (7.5% vs 63.5% per 115 kV circuit), so a corridor is colored by its **highest-loaded circuit** and its popup lists each circuit's direction.
- **Time series** (checked 2026-11-07; `data/raw/Time_Series/`, git-ignored). Both CSVs: one header line `PWOPFTimePoint…` (skip it), then 8,784 hourly rows for 2016 (`Date` `1/1/2016`, `Time` `12:00:00 AM`). **Load:** 1,350 columns `Bus <n> #<id> MW`, i.e. 1,350 loads at exactly the 1,125 buses with snapshot load (up to 5 loads per bus), MW only (`Total Mvar Load` is 0), no negatives; total 23,072–66,276 MW, mean 37,112. **Renewables:** 109 columns `Gen <bus> #<unit> MW` (22 solar, 87 wind), all matching a (`bus_number`, `unit_number`) in `generators.csv`; solar peaks at 308 MW of 782 installed, wind at 12,550 of 12,574. **3 units exceed `max_output_mw`** in the series (`Gen 3065 #1` 128.8 vs 80.5 MW, `Gen 3095 #1` 154.4 vs 120.6, `Gen 5020 #1` 153.6 vs 120.0): to settle before the year run. Nothing for thermal units, hydro, costs or line ratings: those stay fixed all year. `scenarios_ACTIVSg2000.m` holds the same load as 8 area totals per hour (hour 1 sums to 31,227.9 MW, equal to the load file's `Total MW Load`).
- **An 8-area model** (tried 2026-11-07, outside the codebase). Collapsing each area into one node, joining area pairs by their ties in parallel (1 / x_eq = Σ 1 / x), and running a DC power flow on TAMU's area injections gets the big interfaces roughly right (North–North Central 2,384 vs TAMU 2,268 MW; West–North Central 3,031 vs 3,476; North Central–East 3,270 vs 3,161; Coast–East 1,018 vs 1,006) but the small ones wrong (median error 290 MW; the direction agrees on 9 of 15). **Why South–Coast is so far off:** its six ties include two short 230 kV FANNIN–VICTORIA 3 circuits (x = 0.0030 pu each), so its parallel x_eq = 0.00122 pu is the second-strongest link of all, while the direct Coast–South Central link is 0.00279 pu. An area node has zero impedance inside it, so the model sees Coast → South → South Central (0.00122 + 0.00383 ≈ 0.0050 pu) as a good second path and sends about a third of Coast's export to South Central through South (C→S 1,277 MW, S→SC 912 MW). In the real grid, crossing South from its Coast border to its South Central border adds about 0.022 pu (an effective reactance computed from the full network), about 18 times the link itself, so almost nothing takes that path (TAMU: 118 MW the other way). The same error made South–Coast a false binding link when the limits were halved. Better zonal equivalents (zonal PTDFs from the nodal network, as in Europe's flow-based market coupling) would fix this; not needed for rung 1. Good for learning the formulation and prices; not a substitute for the nodal model.
- **Hard line limits on the full grid** (trial 2026-11-09, outside the repo, 2,000 buses, all units, `PMIN` 0, no losses). TAMU's snapshot load solves with hard limits. All 24 hours of 8/11/2016 are **infeasible** with hard limits, even at the lowest demand (about 40 GW), and the line limits alone cause it. With overloads allowed at $1,000/MWh, every hour solves, with 20–1,722 MW over on 1–40 branches; prices then run from about −$500 to $2,700, driven by the penalty. Solve time 0.12–0.17 s per hour. Cause not yet found (`SCRIPT_BRIEFS.md`, open items).
- **Other.** `baseMVA` 100. `CaseFrames` reads only blocks on its own fixed list, in `[ ]`; `mpc.genfuel`/`mpc.gentype` are `{ }` text blocks it skips (even with `allow_any_keys=True`), hence the raw-text reader. The `%` lines above each `.m` block are comments for humans; CaseFrames names the columns itself (`F_BUS`, `BR_STATUS`, …). Time-series files, `scenarios_ACTIVSg2000.m` and `contab_ACTIVSg2000.m` are not used by the map.

---

## 9. Progress
| Stage | Status | Where |
|---|---|---|
| 1. Read the `.m` | ✅ | early notebook, removed 2026-11-09 |
| 2. Notebook phase: `.aux` reader, buses, branches | ✅ | early notebook, removed 2026-11-09 |
| 2. Script `read_files.py` | ✅ 2026-10-25 · self-test prints all 14 entries with the sizes in 8.1 | `source/read_files.py`, section 5.2 |
| 2. Script `checks.py` | ✅ 2026-10-25 · 54 table checks, tested (right and wrong cases) | `source/checks.py`, section 5.4 |
| 2. Script `build_tables.py` | ✅ 2026-10-29 · 13 agreement checks; with `checks.py`, 67 ✓ / 0 ✗; every builder tested with right and wrong cases | `source/build_tables.py`, section 5.3 |
| 2. Script `network.py` | ✅ 2026-10-30 · 3 sections; every section tested with right and wrong cases (missing table → 4 files; fake failure → stop before saving, exit code 1); final `python source/network.py`: 67 ✓, 0 ✗, five CSVs in `data/processed/` that read back identical to the built tables | `source/network.py`, section 5.5 |
| Data folder moved to `data/raw/` (`.aux` out of `Misc/`) | ✅ 2026-10-30 · all six raw files byte-identical to the committed ones; paths updated in `read_files.py`, `network.py` and this file; 67 ✓ after the move. Committing the move and `data/processed/` (or a `.gitignore`) is a team call | section 5.5 |
| Raw-file viewer (`data/raw/ACTIVSg2000/raw_as_excel/`, two workbooks + `notes` sheets) | ✅ 2026-10-29 · not part of the pipeline; commit or `.gitignore` is a team call | section 10 |
| 3. Script `grid_map.py` (the JSON) | ✅ 2026-10-30 · 11 sections, 30 checks; every section tested with right and wrong cases (14 wrong cases, 6.2); final `python source/grid_map.py`: 30 ✓, 0 ✗, `output/grid_map.json` (1.3 MB) reads back with 1,250 · 1,890 · 188 · 16. Reviewer edits carried: header line shortened, one Step comment reworded. `build_page` deferred to the page | `source/grid_map.py`, section 6.2 |
| 3. `grid_map.py` extended for the page | ✅ 2026-10-30 · Section 1 `PAGE_FOLDER`; Section 6 `from_name`, `to_name`, `flowgate_name` + 2 checks; Sections 11 `build_page` (4 checks), 12 `write_page`, 13 `main` with Step 5; tested on a scratch copy with 4 new wrong cases (6.2); final run in the repo: 67 + 36 ✓, `output/grid_map.html` 1.9 MB | `source/grid_map.py`, section 6.2 |
| Tools for the page | ✅ 2026-10-30 · Node.js 22.23.4 in `ce397`; 7 npm packages pinned in `package.json` / `package-lock.json` at the root, `node_modules/` git-ignored; `environment.yml` lists the conda env | section 2 |
| 4–5. The page (React + Leaflet, `web/grid_map/`) | ✅ 2026-10-30 · six stages (6.3): stage 1 handed over in three pieces, stages 2–6 applied by Claude at the reviewer's request; every stage checked in headless Chrome (console lines, real clicks, panel = `summary`, 16 tie counts, screenshots); `output/grid_map.png` made. Not yet: Safari, a teammate's machine, the reviewer's read-through of stages 3–6 | section 6.3 |
| Repo housekeeping and GitHub | ✅ 2026-10-30 · At the reviewer's request: branch **`grid-map-page`** committed and pushed to `https://github.com/rafaa-t/CE-397_Course_Project` (GitHub's `main` held 3 unrelated commits: `README.md`, a planning document, `data/ACTIVSg2000/`, `notebooks/01_load_case.ipynb`; joined into the branch with no conflicts, so a pull request into `main` works). `.gitignore`: `node_modules/`, `.DS_Store`, `__pycache__/`, `data/raw/Time_Series/` (the time series were removed from the branch's whole history: the load file is 106.7 MB, over GitHub's limit; both files stay on disk). Local `main` still has the old history. Whether `output/` and `web/grid_map/built/` stay committed is a team call | sections 2, 5.5, 6.1 |
| Map review and bus angles | ✅ 2026-11-07 · the team reviewed `output/grid_map.html` (all good). `angle_snapshot_deg` added (hand-offs to the reviewer: `build_tables.py` Section 2, `checks.py` Section 5, `network.py` comments); wrong case tested (new column without the new checks → ✗ `columns in buses`, exit code 1, CSVs untouched); final rebuild 69 + 36 ✓, only `buses.csv` changed, the JSON and page byte-identical. Not committed (staged by the reviewer) | sections 4.2, 5.3, 5.4, 8.3 |
| DC-OPF approach | ✅ discussed 2026-11-07, scripts defined in `SCRIPT_BRIEFS.md` 2026-11-09 · no script written yet; trial runs were outside the repo. Angle fix committed by the reviewer (`40f3447`) | sections 8.3, 11 item 2, 11.1 |
| Stale files removed | ✅ 2026-11-09 · the old planning roadmap, the `_legacy/` folder (the first prototype, the superseded plan and early notebooks), `notebooks/01_load_case.ipynb` and the `data/ACTIVSg2000/` folder (three files identical to `data/raw/ACTIVSg2000/`; `ACTIVSg2000_contingencies.aux`, the only copy, moved there). All remain in git history | section 5.5 |


---

## 10. Other documents
| File | Status |
|---|---|
| `TEAM_PLAN.md` | **current**: the team's goal, roles, dates and setup; the first document to read |
| `SCRIPT_BRIEFS.md` | **current**: the shared table formats and what each new script must do |
| `PLAN.md` | **current**: the technical record (this file) |
| `environment.yml`, `package.json`, `package-lock.json` | the project's dependency lists (Python env; the page's npm packages), at the grid-model root since 2026-10-30 (section 2) |
| `data/raw/ACTIVSg2000/raw_as_excel/` | **viewer copies of the two raw files** (2026-10-29): `case_ACTIVSg2000_m.xlsx` (7 tables + scalars) and `ACTIVSg2000_aux.xlsx` (all 24 `DATA` sections), one sheet per table, every value copied as text exactly as written (only an added `(line in file)` column; `.aux` quotes removed; `SUBDATA` blocks in extra columns). A `notes` sheet in each lists the data quirks (8.3) and where to see them. Made once by a one-off export outside the codebase; no script reads them. Checked: all 461,226 non-empty cells appear verbatim in their source line |

---

## 11. After the map MVP
1. TAMU's snapshot hour as an optional layer (load per substation, TAMU's AC flows). **Postponed 2026-11-07:** it becomes a *results layer* built after the DC-OPF, drawing TAMU's hour and ours with the same code (flow per corridor colored by its highest-loaded circuit, balance per substation, flow per flowgate; 8.3). Outline from 2026-11-07, kept for then: `source/snapshot.py` with `measure_corridor_flows`, `measure_substation_balance`, `measure_flowgate_flows`, a summary and one call from `grid_map.py` Step 3; on the page a third coloring (loading %), flows in the popups, totals and flowgate flows in the side panel.
2. **Next (agreed 2026-11-07).** Rebuild the DC-OPF on this grid step by step, validated against pandapower. Tools checked 2026-11-07: `cvxpy` solvers CLARABEL, OSQP, HiGHS, SCS, SciPy (multipliers via each constraint's `dual_value`); pandapower `rundcpp` / `rundcopp`. **First test:** a DC power flow on TAMU's dispatch with the losses spread over the loads (8.3: 0.34° median angle gap). **Proposed as a first step:** an 8-area version (8 nodes, 15 links with ties, flowgate limits on the links) to learn the formulation and the prices on something small (8.3). **Rung 1 = the 8-area model (decided 2026-11-07).** Its settings, chosen to keep the fundamentals visible (each revisited for the 2,000-bus model, where the reviewer will decide how far to follow TAMU's snapshot): all 544 units available; `min_output_mw` = 0 for every unit; hydro from 0 to its `max_output_mw` (2,603 MW, $0), with a water budget only if the results look meaningless without one; wind/solar capped at the hour's time-series value and **curtailment** (available − dispatched) reported per unit and area, in both models; no losses; flowgate/link limits **in both directions** (|flow| ≤ `limit_mw`; the direction is a result); hard limits (soft limits with a penalty, like ERCOT's shadow-price caps, only if a case turns out infeasible); one hour used on every rung, probably the 2016 peak (8/11/2016 3 PM, 66,276 MW); a hub = one area (in the 8-area model each node's price *is* its hub price; averaging rules matter only for the 2,000-bus model). **Found 2026-11-07 (trial run outside the codebase):** with TAMU's limits nothing binds in the 8-area model, at the peak hour ($19.12/MWh everywhere) or at the windiest hour (3/6/2016 4 PM, wind 12,550 MW: $16.06 everywhere, no curtailment); with every link limit × 0.5 at the windiest hour, three links bind, Far West's price drops to $0 and 1,184 MW of wind/solar is curtailed. So rung 1 has a setting, `LIMIT_SCALE`, that multiplies every link limit (default 1.0; **decided 2026-11-07**). **Hard limits can be infeasible at very low scales:** the peak hour solves at 0.15 and is infeasible at 0.1 (the windiest hour still solves at 0.05); then the solver returns no prices. **Formulation discussed 2026-10-29** (single hour, lossless): minimize Σ (`cost_quadratic`·P² + `cost_linear`·P + `cost_fixed`) subject to ① power balance at **every bus** (2,000 equations; flow on a branch = (θ_from − θ_to) / `reactance_pu`), ② branch limits ±`rating_mw` (3,206), ③ generator limits `min_output_mw` ≤ P ≤ `max_output_mw` (544), ④ θ = 0 at the slack bus 7098, ⑤ flowgate limits `limit_mw` on the summed flow of each flowgate's ties (16). θ and x are what make power split by physics (shift factors); without them it becomes a transport model with no congestion (shown on a 3-bus toy in cvxpy). **Outputs to extract:** LMP = multiplier of ① at each bus; line / flowgate shadow prices = multipliers of ② / ⑤ (non-zero only when binding); generator scarcity rents from ③; shift factors are network data computed from the reactances (not multipliers), and LMP = λ_ref − Σ shadow price × shift factor. **The slack bus is only the angle reference:** in a lossless DC-OPF its choice changes no dispatch, flow or LMP, only the split of each LMP into "energy" and "congestion" parts (checked on the toy); the "absorbs the losses" role belongs to AC power flow, as in TAMU's snapshot (68,725 MW generated vs 67,109 MW load). Sign conventions differ between solvers: pin them down against pandapower. **pandapower's converter labels branches differently** (2,359 lines / 0 transformers / 847 impedances, 8.3): match branches with ours by (from bus, to bus, circuit order), never by type counts. TAMU's snapshot (`output_snapshot_mw`, `flow_snapshot_mw`) is a sanity check for the first run (same broad pattern, not identical: TAMU's is an AC power flow, not a cost minimization); `load_snapshot_mw` is the load until the time series are wired in. Open decisions waiting for it: load modeled per area or per bus; soft line limits with a penalty; **hydro** (8.3): keep it fixed at TAMU's schedule (simplest, matches TAMU's year), allow 0 to `PMAX` (curtailment only), or add a water budget (needed before hydro can rise, since it costs $0 and would otherwise run flat out); whether the 112 units offline in TAMU's snapshot are unavailable or just weren't needed; whether `PMIN` > 0 applies only to units in service; whether flowgate limits apply in one direction or both (8.3); **hub definitions** (a hub price = the average LMP of a chosen set of buses, e.g. per area, or only 500/230 kV buses like ERCOT's high-voltage hub buses). Hub prices, basis (node − hub), DART and CRR values are all LMP averages or differences, so they don't depend on the slack-bus choice.
3. **Scenario layer** (decided 2026-10-25). What-if changes go **after** `checks.py` and **before** the model, never into the raw files or `raw`, and never into the base CSVs:
   ```
   raw files → read_files → build_tables → checks → data/processed/      (the base case: verified once, never edited)
                                                          │
                      scenarios/<name>.csv ──→ apply_scenario.py → data/scenarios/<name>/   (base + the listed changes)
                                                          ▼
                                       DC-OPF → results → map   (run on the base or any scenario; compare the two)
   ```
   - **Why not before or inside `read_files`:** the raw files stay untouched (section 2), and the agreement checks would correctly flag a deliberate change (e.g. a new `BR_X` no longer equals the `.aux` `LineX`). Their job is to prove we copied TAMU faithfully.
   - **Why not in the map:** the page only draws; a change has to reach the model to matter.
   - **A change file** lists one change per row: table, element (`branch_name`, `generator_id`, `bus_number`), column, new value. Readable and reviewable by the team; many scenarios share one verified base.
   - **Examples:** line upgrade → `rating_mw`; rebuild at a higher voltage → `reactance_pu` + `rating_mw`; outage → `in_service = False`; new line or battery → a new row with a new ID. Bus voltage limits (`VMAX`/`VMIN`) aren't in our tables, and a DC-OPF ignores them (it assumes 1.0 pu everywhere); they only matter in an AC model.
   - **Already in place:** `branch_id` / `generator_id` are `.m` row positions, stable while TAMU's files are. **To keep in mind now:** `grid_map.py` reads its tables from a folder setting (default `data/processed/`), so it can draw a scenario later.
4. **An "ERCOT 2026" scenario** (discussed 2026-11-07, after the DC-OPF works on the base case). Through the scenario layer (item 3): new plants from EIA-860M (location, MW, technology, online date), each attached to the nearest substation with a transmission bus; retirements as `in_service = False`; load scaled per area from ERCOT's hourly load by weather zone (TAMU's 8 areas carry exactly those 8 names); wind/solar profiles copied from the nearest TAMU unit, scaled to the new MW. Batteries need a multi-hour model (state of charge). Real transmission can't be copied (ERCOT's network model is confidential): only stand-in lines, with reactance per km and rating from TAMU's own lines of that voltage (median 115 kV 0.00317 pu/km, 221 MW · 230 kV 0.00092, 548 MW · 500 kV 0.000156, 2,020 MW); 765 kV (the Permian plan) has no TAMU equivalent. Present the result as "TAMU's wires with a 2026-like fleet", not as ERCOT. For scale (Modo Energy, 2026): about 158 GW of non-battery capacity plus 16–19 GW of batteries, against TAMU's 99.4 GW.
5. **Long-term product vision:** a PowerSignals-style dashboard for the synthetic grid, with toggleable layers (transmission, generators, constraints, outages, nodal prices, live power); buses one color by default and colored by LMP only when that layer is on; lines colored by percent loading; a single hour, an animated range, or a whole-year summary; what-if scenarios (transmission upgrades, battery build-out) through the scenario layer (item 3); later weather-driven inputs; price products on top of the LMPs: hub prices, plant basis for PPAs, and hedging analysis such as DA-vs-RT (DART) spreads. Line ratings are assumed independent of temperature. The final product goes to the course presentation and a competition. **The map page is already built with React** (6.3), chosen with this dashboard in mind: new layers go in as new components beside `CorridorLayer.jsx`, new switches as settings in `Page.jsx`.

### 11.1 The DC-OPF ladder and trial results
Each rung adds one thing and has its own test. No rung starts before the one above it passes.

| Rung | What | Test |
|---|---|---|
| 0 | 3-bus toy in cvxpy | ✅ 2026-10-29 |
| **1** | **8-area model: DC-OPF, then a DC power flow on its dispatch** | **generation = load; flows equal between the two; energy + congestion = price** |
| 2 | 2,000-bus DC power flow | TAMU's angles (0.34° median with losses spread, 8.3) and pandapower `rundcpp` |
| 3 | 2,000-bus DC-OPF, one hour | pandapower `rundcopp` (dispatch, cost, LMPs). Ask the reviewer again which units run, `PMIN`, hydro and losses before starting |
| 4 | Prices | LMP = energy + congestion; hub prices |
| 5 | One full day | 24 solved hours; the year only if prediction goes ahead |
| 6 | The day replayed on the map | 11 item 1 |

**Scripts** (all in `source/`, none written yet; layout 3.2, rules 4.1; requirements and shared table formats in `SCRIPT_BRIEFS.md`): `time_series.py`, `area_model.py`, `full_model.py`, `dc_opf.py`, `run_market.py`, `answer_key.py`, `compare_results.py`, plus the map replay. `dc_opf.py` never mentions areas, so the 8-area and 2,000-bus models share it.

**Sign convention (checked 2026-11-09, on cases with links binding in both directions):** with ① written as `generation − net export == load`, price = −(`dual_value` of ①); link shadow price μ = (`dual_value` of the upper limit) − (`dual_value` of the lower limit); then price at a node = price at the reference − Σ μ × shift factor, exact to six decimals.

**Trial results to reproduce** (scratch code, your settings; variable cost excludes `cost_fixed`):

| Hour | `LIMIT_SCALE` | Result |
|---|---|---|
| Peak, 8/11/2016 3:00:00 PM | 1.0 | $19.12/MWh everywhere · $1,018,961/h · nothing binds or is curtailed · gas 50,552 · coal 6,301 · nuclear 5,139 · hydro 2,603 · wind 1,483 · solar 198 MW |
| Peak | 0.5 | 4 links bind (Far West–North, West–South Central, South–Coast, Coast–East) · $18.46 (Coast) to $19.67 (South) · no curtailment |
| Peak | 0.1 | **infeasible** (0.15 still solves) |
| Windiest, 3/6/2016 4:00:00 PM | 1.0 | $16.06 everywhere · no curtailment |
| Windiest | 0.5 | 3 links bind · Far West $0, West $9.27, others $15–18 · 1,184 MW curtailed |

Quick tests pass temporary folders, as elsewhere (section 3). Whether `results/` is committed or git-ignored is a team call.
