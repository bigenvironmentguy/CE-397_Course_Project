# PLAN: from the two TAMU files to a grid map

The single source of truth for the grid-map work, written 2026-10-25. It replaces `_legacy/_REBUILD.md`, which stays only as a record (see section 10). Read this file in full at the start of every session.

**Where things stand (end of 2026-10-30):** stage 2 is finished. `source/read_files.py` (9 sections), `source/checks.py` (9 sections, 54 table checks), `source/build_tables.py` (6 sections, 13 agreement checks) and `source/network.py` (3 sections) are written, reviewed and tested: `python source/network.py` gives **67 ✓, 0 ✗** and saves the five CSVs to `data/processed/` (1,250 · 2,000 · 3,206 · 544 · 16 rows). The raw files now live in `data/raw/` (5.5). **Next: `grid_map.py`** (sections 6, 7 step 5), then the page. The overall goal stays: open `output/grid_map.html` and see the grid.

---

## 1. Goal and scope

A standalone HTML map of the TAMU ACTIVSg2000 synthetic Texas grid, built only from two raw files. Every substation, line, transformer and generator sits in the right place, and its attributes are one click away. The point is to understand the grid before running any optimization on it, and to learn how the code works while building it.

| In scope (map MVP) | Not yet |
|---|---|
| Substations, buses, lines, transformers, generators, areas, zones, flowgates | Hourly load / wind / solar time series |
| Voltage, rating, reactance, capacity, fuel, location | DC-OPF, LMPs, shadow prices, congestion |
| A side panel with counts and capacity totals | TAMU's snapshot hour as a map layer |
| One command that rebuilds everything from the raw files | What-if controls, outages, the year run |

---

## 2. Ground rules

- **No git commits** in these sessions; the repo is shared and commits are made by hand.
- **Never edit or delete raw TAMU files** (`data/raw/ACTIVSg2000/`, `data/raw/Time_Series/`; moved there from `data/` on 2026-10-30, byte-identical).
- **The scripts never depend on or mention `_attempt_1/`** (decided 2026-10-25). It stays in the repo, read-only, as an archive; looking at its code for ideas is allowed, but nothing reads, imports, compares with, writes into or names it. The checks test against the expected values in section 8, which were verified against the raw data.
- **`_legacy/_ROADMAP.md` is paused**; don't follow or edit it (section 10).
- **No personal details in repo files**; the repo is team-facing.
- **Verify against the files and installed packages, not memory.** Test every snippet against the real data before handing it over.
- **Environment:** conda env `ce397` (Python 3.13), `~/miniconda3/envs/ce397/bin/python`. Installed: `pandas`, `numpy`, `matpowercaseframes 2.1.1`, `pandapower 3.5.6`, `cvxpy 1.9.3`. Node.js is not installed and isn't needed. `openpyxl` is not in `ce397` (the miniconda base Python has it; it was used once for `data/raw/ACTIVSg2000/raw_as_excel/`, section 10). Install packages only after asking.

---

## 3. Working method

- **Claude writes the code, one file at a time and one section at a time** (a section = one function or block), and stops after each section for review. Every hand-off gives: where to paste it, the code, a plain-English explanation of what each part does and why, the expected output and a quick test. Several similar sections may be handed over together when the reviewer asks.
- **The reviewer pastes the code into the file and may edit it** (shorter comments, renamed parameters, extra notes). Before each new section, Claude reads the file on disk, runs the previous section's test on it, and carries any rename through every file.
- **Quick tests are separate one-line commands, each with its own expected output** (one command ↔ one result), run from the `grid-model` folder as `python -c "from source.<file> import ..."`. When a test needs a stand-in table that takes several lines, it is one multi-line paste (`python - <<'EOF'` … `EOF`) that prints one block. **Once a script imports another of our scripts** (`build_tables.py` imports `checks.py`), tests run from inside `source/`: `cd source`, then `python -c "from build_tables import ..."`; the `source.` prefix fails there with `ModuleNotFoundError: No module named 'checks'` (verified 2026-10-25).
- **Before any code for a new file, an outline** in format 3.1 A. Wait for an OK before writing code.
- **Reviewing a file takes about 5 minutes:** read its header, then each function's description, run it, and read the check report. Dig into a line only when it surprises you, and ask about that line.
- **Three levels of understanding.** Only the first is required:
  1. **The story:** what each function takes in, gives back, and why it exists.
  2. **The patterns:** the eight moves in section 4.3 that nearly every line is made of.
  3. **The exact syntax:** looked up only when changing something.
- **Names may be changed during review** for readability (section 4.2). The person reviewing says so, and Claude carries the rename through every file.
- **Claude verifies by running the scripts and reading their output**, never by trusting a summary.
- **Update section 9 (progress) at the end of every session.**
- **Every response follows the templates in 3.1, and every script follows the layout in 3.2** (fixed 2026-10-25, taken from `read_files.py` and `checks.py` as they are on disk). When a reply drifts from them, redo it in the template.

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

Rules: the code is tested on the real data before it is handed over; the expected outputs are copied from that run, not guessed. Claude tests on a scratch copy outside the repo (the on-disk file plus the new section, with `read_files.py`'s folder pointed at the real `grid-model`), so nothing in `source/` changes before the reviewer pastes it. The reviewer's edits so far: shorter step comments, no comments on the import lines, and merging steps that do the same job (e.g. both merges of `build_buses` in one Step 2); Claude keeps that style. Several similar sections may be handed over together only when the reviewer asks; then each keeps its own `####` title, code block and table, and new ideas are explained once.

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

---

## 4. Conventions

### 4.1 Legibility rules for every script
Understandability comes before speed, brevity or cleverness.

1. **Every file opens with a header** saying which question the file answers, where it sits in the pipeline, and what it reads and writes, followed by a small call map of the file's functions. The header and the imports are an unnumbered opening; the first block of code after the imports is `# SECTION 1 - TITLE IN CAPITALS ----`, and each later block gets the next number.
2. **Every function opens with a description** in plain English, in four parts: *What*, *Input*, *Output*, *Why*.
3. **Inside a function, numbered steps** (`# Step 1: ...`), mirroring the notebook cell titles where a notebook did the same work.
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
| `buses` | `bus_number, bus_name, voltage_kv, area_id, area, zone_id, zone, substation_id, is_slack, load_snapshot_mw, latitude, longitude` |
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

### 4.4 Traps hit during the notebook phase (each one gets a comment where it matters)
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
| 3 `read_aux_section(aux_text, section_name, which=1)` | the notebook's function, logic unchanged (marker with trailing comma → header between `[ ]` → rows between `{ }` → `shlex.split`) |
| 4 `read_fuel_types(case_text)` | the notebook-01 cut: two `.split()`s around `mpc.genfuel = {` … `};`, then `re.findall(r"'([^']*)'", block)`. Renames `ng` → `gas`. 544 fuels in generator order |
| 5 `convert_columns(table, integer_columns, float_columns)` | the cell-9 loop, written once; works on a copy |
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
| `build_buses(raw)` | notebook cells 10–14. Trim `buses_aux` to 6 columns (`BusNum, BusName, SubNum, AreaNum, ZoneNum, BusNomVolt`) and `subs_aux` to 3 (`SubNum, Latitude, Longitude`). Merge ① `buses_m` ← bus info on `BUS_I`↔`BusNum`, `validate="one_to_one"`; merge ② ← coordinates `on="SubNum"`, `validate="many_to_one"`. Rename; `area`/`zone` via `.map` on lookups from `area_aux`/`zone_aux`; `is_slack = BUS_TYPE == 3`; round; select. Script names for the notebook's intermediates: `new_buses_aux` → `bus_info_aux`, `result_1` → `buses_with_aux_info`, `result_2` → `buses_with_coordinates` | missing bus info · missing coordinates · `AreaNum`≠`BUS_AREA` · `ZoneNum`≠`ZONE` · \|`BusNomVolt`−`BASE_KV`\| > 0.01 |
| `build_branches(raw)` | notebook cells 16–19. Stack `lines_aux` + `xfrms_aux` (rename `LineR:1`/`LineX:1` → `LineR`/`LineX` first; `ignore_index=True`). Sort the `.aux` by (from, to, circuit); `pair_repeat = groupby([from, to]).cumcount()` on both sides, with the `.m` kept in file order. `branch_id` = `.m` row position. Merge on (from, to, `pair_repeat`), `validate="one_to_one"`. Rename; `branch_type = BranchDeviceType.str.lower()`; `in_service = BR_STATUS == 1`; `branch_name = "{from}-{to} ckt {circuit}"`; select | unmatched · row order changed · transformer ⇔ `TAP != 0` · \|`BR_R`−`LineR`\| > 1e-6 · \|`BR_X`−`LineX`\| > 1e-6. **Informational:** `RATE_A` vs `LineAMVA` differ on **124** branches (two releases; the `.m` wins) |
| `build_generators(raw)` | `.m` and `.aux` list units in the **same order**, so `unit_number = GenID` attaches by position (no merge: bus number isn't unique per unit). `fuel` from `read_fuel_types`. **Wind/solar gotcha:** for 97 of 109 wind/solar units the `.m` pins `PMAX = PMIN = PG` (the snapshot output); `APF` holds the nameplate for all 109. So for wind/solar `min_output_mw = 0`, `max_output_mw = APF`; for every other fuel `PMIN`, `PMAX` (`np.where`, a per-row choice). **Hydro stays as TAMU has it** (pinned on 20 of 25; no fix exists in the files, 8.3). Costs from `generator_costs_m` `C2, C1, C0` | `.aux` `BusNum` order ≠ `.m` `GEN_BUS` order (0 rows) |
| `build_interfaces(raw)` | a `for` loop splits each `IntElementDesc:1` (`"AREA 7 8"`) into words → `from_area_id = 7`, `to_area_id = 8` (`int()` here: the one type conversion outside `read_files.py`, because the numbers exist only after the split). Merge onto `interfaces_aux` (trimmed to `IntNum, FGName, FGLimA`) on `FGName`; `limit_mw = FGLimA`; area names via the area lookup; sort by `interface_id` and `reset_index(drop=True)` (the `.aux` lists them 13, 11, 12, …) | first word is always `AREA` |

### 5.4 `checks.py`: how we know the tables are right ✅ written 2026-10-25
| Section | What it does |
|---|---|
| 1 `FAILED_CHECKS` | a list at the top of the file; `check()` adds every ✗ to it. Python loads a file once per run, so `build_tables.py` and `network.py` share the same list |
| 2 `check(description, actual, expected)` | prints `  ✓ rows in buses: 2000`, or `  ✗ rows in buses: expected 2000, got 1998` (no thousands commas, on purpose), and remembers failures. `actual` must be one value, a list or a dict, never a whole column |
| 3 `stop_if_any_failed()` | all passed → `All checks passed.` and the program carries on; any failed → lists them and `sys.exit(1)` **before saving**, so `network.py && grid_map.py` stops too |
| 4–8 `check_substations_table(substations)`, `check_buses_table(buses)`, `check_branches_table(branches, buses)`, `check_generators_table(generators)`, `check_interfaces_table(interfaces)` | one checker per finished table (mirrors the builders): rows, column names and order, no repeats, nothing missing, and the values in sections 8.1–8.2. Counts per voltage/area/fuel/circuit are compared as whole dicts. 8 + 10 + 17 + 10 + 9 = **54 checks** |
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

Console output of `python source/network.py | grep -v "✓"` (19 lines; checked 2026-10-30): `Step 1 of 4: reading the raw files`; `Step 2 of 4: building the five tables`, then the headings `Buses (.m vs .aux)`, `Branches (.m vs .aux)`, `Generators (.m vs .aux)`, `Interfaces (.aux)` (13 agreement checks: 5 + 6 incl. the 124 rating differences + 1 + 1); `Step 3 of 4: checking the finished tables`, then `Substations`, `Buses`, `Branches`, `Generators`, `Interfaces` (54 table checks) and `All checks passed.`; `Step 4 of 4: saving` and the five file lines (1,250 · 2,000 · 3,206 · 544 · 16 rows). `| grep -c "✓"` gives **67**. Runs in about 1 s; a second run overwrites the CSVs without error. Run it in the `ce397` env: the base miniconda `python` has no `matpowercaseframes`.

**Data folder layout (since 2026-10-30):** `data/raw/ACTIVSg2000/` (`case_ACTIVSg2000.m`, `ACTIVSg2000.aux` — no longer in `Misc/` —, `contab_…`, `scenarios_…`, `raw_as_excel/`), `data/raw/Time_Series/`, and `data/processed/` (the five CSVs, about 0.5 MB). There is no `.gitignore`, so whether `data/processed/` is committed or ignored is a team call.

---

## 6. Stages 3–5: the map

### 6.1 Layout
```
source/grid_map.py           How do we turn the five tables into a map?  (python source/grid_map.py)
web/grid_map/template.html   page skeleton with three placeholders
web/grid_map/grid_map.js     draws the map; no calculations
web/grid_map/styles.css      looks
output/grid_map.json         everything the page shows (written by grid_map.py)
output/grid_map.html         the finished map: one file, opens in any browser
```
The full rebuild is `python source/network.py && python source/grid_map.py`. Notebook `03_map_geometry` is skipped; `grid_map.py` prints its own check report instead.

### 6.2 `grid_map.py`: Python does every calculation
Reads the five CSVs (not the notebook or network code), so the map side depends only on files on disk. The folder is a setting at the top of the file (default `data/processed/`), so the same script can later draw a scenario (section 11, item 3).

| Function | What it computes | Expected |
|---|---|---|
| `place_branches` | `from_substation`, `to_substation` via the bus table; `is_internal` = both ends in one substation | 860 internal (all transformers); 2,346 between substations = 2,345 lines + 1 transformer (`7161-7292 ckt 1`, a 115/115 kV transformer between HOUSTON 5 and HOUSTON 69, drawn as a line) |
| `build_corridors` | group between-substation branches by the unordered substation pair (`np.minimum`/`np.maximum`): coordinates of both ends, circuit count, total rating, list of circuits | **1,890 corridors.** Circuits per corridor: 1 → 1,535 · 2 → 291 · 3 → 42 · 4 → 15 · 5 → 4 · 6 → 1 · 8 → 1 · 9 → 1 |
| | **voltage of a corridor = its highest circuit voltage.** 27 corridors mix voltages (115+230: 11 · 230+500: 9 · 115+500: 4 · 161+230, 161+500, 115+161: 1 each); the popup lists every circuit with its own kV | |
| `build_substation_markers` | name, coordinates, area, zone, voltage levels, buses, internal transformers, generators; `has_transformer` from **internal** transformers | 1,250 markers; **266** with a transformer (square marker) |
| `build_generator_markers` | group units by (substation, fuel): capacity, unit count | **188 groups at 188 substations** (one fuel per generating substation); capacities add to 99,410 MW |
| `find_area_ties` | `is_tie` = the two ends are in different areas; assign each tie to the flowgate with the same area pair | **131 ties** across 15 area pairs, all covered by a flowgate. North Central–South has **0** ties (defined by TAMU, but no branch joins areas 5 and 4). Ties per flowgate in 8.2 |
| `build_summary` | counts; capacity by fuel and by area; flowgate limits and tie counts | capacity by area in 8.2 |
| `write_map_data` | everything above → `output/grid_map.json` | `json.load` reads it back with the same counts |
| `build_page` | read `template.html`; replace `/*__STYLES__*/` with `styles.css`, `/*__SCRIPT__*/` with `grid_map.js`, and `/*__DATA__*/null` with the JSON (escape `</` as `<\/`); write `output/grid_map.html` | — |

**JSON shape** (corridors carry their own coordinates, so the JavaScript never looks anything up):
```
summary          counts, capacity_by_fuel, capacity_by_area
substations      [{id, name, latitude, longitude, area, zone, voltages_kv, has_transformer,
                   buses: [...], transformers: [...], generators: [...]}]
corridors        [{from_substation, to_substation, coordinates: [[lat, lon], [lat, lon]],
                   voltage_kv, total_rating_mw, is_tie, circuits: [{branch_name, voltage_kv,
                   branch_type, rating_mw, reactance_pu}]}]
generator_groups [{substation_id, fuel, capacity_mw, unit_count, latitude, longitude}]
interfaces       [{interface_name, from_area, to_area, limit_mw, tie_count}]
```

### 6.3 The page (Claude writes it; reviewed piece by piece)
Leaflet `1.9.4` from `unpkg.com`, the canvas renderer, and keyless Esri tiles: `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}` (`World_Dark_Gray_Base` for dark).

| Priority | Piece | Content |
|---|---|---|
| **P1: the map appears** | template + base map | header, map, side panel; Texas in view |
| | transmission layer | 1,890 corridors colored by voltage (500 / 230 / 161 / 115 kV), width by total rating; 1,250 substations (circle, or square with a transformer) |
| | popups | substation: name, area, zone, buses with kV, transformers, generators. Corridor: each circuit with kV, type, rating, reactance |
| **P2** | generators layer | one marker per (substation, fuel) group; color **and** shape by fuel, size by capacity; toggle on/off |
| | side panel | grid counts, capacity by fuel and by area, legend |
| **P3** | areas layer | substations colored by area; tie lines highlighted; 16 flowgates with limits and tie counts |
| | styling | light/dark themes, colorblind-safe palette, labels from substation names |

---

## 7. Agenda and done-when
1. ~~**`read_files.py`**~~ ✅ 2026-10-25
2. ~~**`checks.py`**~~ ✅ 2026-10-25
3. ~~**`build_tables.py`**~~ ✅ 2026-10-29 (6 sections; 13 agreement + 54 table checks = 67 ✓)
4. ~~**`network.py`**~~ ✅ 2026-10-30 (3 sections; `python source/network.py` → 67 ✓, five CSVs in `data/processed/`)
5. **`grid_map.py`** → run its check report → JSON written.
6. **Page P1** → `python source/grid_map.py` → open `output/grid_map.html`.
7. P2, then P3, as time allows.

**Next session done when:** step 5 is finished (`grid_map.py` outline in format 3.1 A, then section by section; its check report matches 6.2 and 8.2, and `output/grid_map.json` is written). **Map done when:** `python source/network.py && python source/grid_map.py` runs clean, and `output/grid_map.html` shows the 1,250 substations and 1,890 corridors colored by voltage, with working popups. If time runs short, cut P3, then P2, never P1.

---

## 8. Expected values (verified against the data on 2026-10-25)

### 8.1 Stage 2 tables
| Check | Expected |
|---|---|
| Rows | substations 1,250 · buses 2,000 · branches 3,206 · generators 544 · interfaces 16 |
| Buses | slack: exactly 1, bus 7098 · substations used 1,250 · 984 substations have 1 bus, the largest has 16 · no missing coordinates, area or zone |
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

### 8.3 Data facts
- **Raw inputs.** `data/raw/ACTIVSg2000/case_ACTIVSg2000.m` (MATPOWER, Aug 2018, canonical): electrical data. `data/raw/ACTIVSg2000/ACTIVSg2000.aux` (PowerWorld text export, Feb 2018, older): coordinates, names, bus → substation, circuit numbers, line vs transformer, unit numbers, area/zone names, flowgates. **When they disagree, the `.m` wins**; take from the `.aux` only what the `.m` lacks, and check the fields both have.
- **`.aux` layout.** Each section is `DATA (Name, [col, …])` (the header can wrap) → `{` → one record per line → `}`. Values are separated by spaces, text is in double quotes, and `""` = empty. Spaces inside names need `shlex.split` (a plain `.split()` breaks 795 of 1,250 substation lines). `Branch` appears twice (lines, then transformers). The file has 24 `DATA` sections (we read 9); `<SUBDATA …>` blocks inside records occur only in `PWCaseInformation` and `Contingency`, which we don't read. `#` and apostrophes appear inside quoted text (e.g. `O'DONNELL`), so only double quotes group text. Bus coordinates in the `Bus` section are in `Latitude:1`/`Longitude:1`; plain `Latitude`/`Longitude` there are empty (we use the substation's).
- **IDs.** `bus_number`, `substation_id`, `area_id`, `zone_id`, `interface_id` = TAMU's numbers (buses 1001–8160, not consecutive). `branch_id`, `generator_id` = 0-based row position in the `.m`.
- **Branches.** Ratings (`RATE_A`) 19–4,352 MW, never 0; `RATE_B`/`RATE_C` are 0 on every branch (unused), as are the `.aux` rating sets `LineAMVA:1` … `:14`. Taps are 1 on all 861 transformers, 0 on all lines. No phase shifters (`SHIFT` 0 everywhere). 55 `.aux` line circuits are written with a leading space (`" 1"`); `int` conversion handles them. The `.m` and `.aux` list every pair in the same orientation. Parallel circuits never differ in reactance; 6 groups differ in resistance, rating or type, and all match in the right order. **Never deduplicate parallel circuits.**
- **Generator limits** (checked 2026-10-29). Gas, coal and nuclear: `PMIN` = 30% of `PMAX` on every unit, none pinned. **Wind/solar:** 97 of 109 pinned at `PMIN = PMAX = PG`; the other 12 (11 offline, 1 at its maximum) have `PMIN` = 30% of `PMAX`; `APF` = nameplate on all 109, hence the fix in `build_generators` (min 0, max `APF`). **Hydro:** 20 of 25 have `PMIN = PMAX` (18 at their snapshot output, 2 online at 0 MW); there is no fix in the files: hydro `APF` is not the nameplate (1,106 MW in all), and the older `.aux` `GenMWMax` is higher on 5 units (3,279 MW in all), but the `.m` wins. TAMU keeps hydro constant by design: the time series cover only area loads (`scenarios_ACTIVSg2000.m`) and 22 solar + 87 wind units, no hydro. So the base table keeps hydro's `PMIN`/`PMAX` as they are (2,603 MW = TAMU's scheduled output, not nameplate; hydro costs are 0). All 544 cost curves are quadratic (`MODEL` 2, `NCOST` 3); only gas and coal have `C2` > 0.
- **Voltages.** The `.aux` stores the low voltages with rounding leftovers (`13.199999809…`, `13.800000190…`); the `.m` has clean `13.2`/`13.8`, which is one reason `voltage_kv` comes from `BASE_KV` and the agreement check allows 0.01. Every line has the same voltage at both ends; only transformers change voltage.
- **Interfaces (flowgates).** Each of the 16 is "all branches crossing the border between two areas" (`"AREA 7 8"`), with one limit on their total flow, monitored `FROM -> TO` (`IntMonDir`). Compared with the sum of their ties' `.aux` ratings (`LineAMVA`): **11 equal it exactly** (so they can never bind before a line does); **2 are tighter** and can bind: Far West–West 3,599 MW vs 8,199, North Central–West 9,260 vs 11,555 (both West exports); 3 are looser (South–West, South–South Central, East–North Central); North Central–South has no ties at all. With the `.m` ratings only 9 match, so TAMU set the limits from the older `.aux` release. Whether a limit applies in one direction or both is a decision for the DC-OPF.
- **Other.** `baseMVA` 100. `CaseFrames` reads only blocks on its own fixed list, in `[ ]`; `mpc.genfuel`/`mpc.gentype` are `{ }` text blocks it skips (even with `allow_any_keys=True`), hence the raw-text reader. The `%` lines above each `.m` block are comments for humans; CaseFrames names the columns itself (`F_BUS`, `BR_STATUS`, …). Time-series files, `scenarios_ACTIVSg2000.m` and `contab_ACTIVSg2000.m` are not used by the map.

---

## 9. Progress
| Stage | Status | Where |
|---|---|---|
| 1. Read the `.m` | ✅ | `_notebooks/01_load_case.ipynb` |
| 2. Notebook phase: `.aux` reader, buses, branches | ✅ both matched the archived prototype's tables | `_notebooks/02_read_aux.ipynb` (cells 0–19) |
| 2. Script `read_files.py` | ✅ 2026-10-25 · self-test prints all 14 entries with the sizes in 8.1 | `source/read_files.py`, section 5.2 |
| 2. Script `checks.py` | ✅ 2026-10-25 · 54 table checks, tested (right and wrong cases) | `source/checks.py`, section 5.4 |
| 2. Script `build_tables.py` | ✅ 2026-10-29 · 13 agreement checks; with `checks.py`, 67 ✓ / 0 ✗; every builder tested with right and wrong cases | `source/build_tables.py`, section 5.3 |
| 2. Script `network.py` | ✅ 2026-10-30 · 3 sections; every section tested with right and wrong cases (missing table → 4 files; fake failure → stop before saving, exit code 1); final `python source/network.py`: 67 ✓, 0 ✗, five CSVs in `data/processed/` that read back identical to the built tables | `source/network.py`, section 5.5 |
| Data folder moved to `data/raw/` (`.aux` out of `Misc/`) | ✅ 2026-10-30 · all six raw files byte-identical to the committed ones; paths updated in `read_files.py`, `network.py` and this file; 67 ✓ after the move. Committing the move and `data/processed/` (or a `.gitignore`) is a team call | section 5.5 |
| Raw-file viewer (`data/raw/ACTIVSg2000/raw_as_excel/`, two workbooks + `notes` sheets) | ✅ 2026-10-29 · not part of the pipeline; commit or `.gitignore` is a team call | section 10 |
| 3–5. Map: `grid_map.py`, page, HTML | ⬜ **next** | section 6 |
| Docs: `_REBUILD.md`, `Clarifying_Questions.md`, `_ROADMAP.md` moved to `_legacy/` (2026-10-25); notebooks moved to `_notebooks/` | ✅ moved; `_ROADMAP.md`'s future is still a team decision | section 10 |

The notebooks stay as a learning record; they are not part of the pipeline.

---

## 10. Other documents
| File | Status |
|---|---|
| `PLAN.md` | **current**: the only document to follow |
| `_legacy/_REBUILD.md` | superseded by this file on 2026-10-25; everything still valid was carried over. Kept as a record |
| `_legacy/Clarifying_Questions.md` | answers from 2026-10-24 that shaped `_attempt_1`. The long-term product vision is carried over in section 11; partly contradicts the current approach (it has JavaScript preparing data; now Python does all calculation, and scenarios go through the scenario layer). Kept as a record |
| `_legacy/_ROADMAP.md` | the team's congestion-prediction plan, paused (status as of 2026-10-14). Team-shared, so retiring it is a team decision. Its notebook names (`01_load_case`, `02_one_hour`) mean different things than today's notebooks |
| `_attempt_1/README.md` | describes the archived prototype; accurate |
| `data/raw/ACTIVSg2000/raw_as_excel/` | **viewer copies of the two raw files** (2026-10-29): `case_ACTIVSg2000_m.xlsx` (7 tables + scalars) and `ACTIVSg2000_aux.xlsx` (all 24 `DATA` sections), one sheet per table, every value copied as text exactly as written (only an added `(line in file)` column; `.aux` quotes removed; `SUBDATA` blocks in extra columns). A `notes` sheet in each lists the data quirks (8.3) and where to see them. Made once by a one-off export outside the codebase; no script reads them. Checked: all 461,226 non-empty cells appear verbatim in their source line |

---

## 11. After the map MVP
1. TAMU's snapshot hour as an optional layer (load per substation, TAMU's AC flows).
2. Rebuild the DC-OPF on this grid step by step, validated against pandapower. **Formulation discussed 2026-10-29** (single hour, lossless): minimize Σ (`cost_quadratic`·P² + `cost_linear`·P + `cost_fixed`) subject to ① power balance at **every bus** (2,000 equations; flow on a branch = (θ_from − θ_to) / `reactance_pu`), ② branch limits ±`rating_mw` (3,206), ③ generator limits `min_output_mw` ≤ P ≤ `max_output_mw` (544), ④ θ = 0 at the slack bus 7098, ⑤ flowgate limits `limit_mw` on the summed flow of each flowgate's ties (16). θ and x are what make power split by physics (shift factors); without them it becomes a transport model with no congestion (shown on a 3-bus toy in cvxpy). **Outputs to extract:** LMP = multiplier of ① at each bus; line / flowgate shadow prices = multipliers of ② / ⑤ (non-zero only when binding); generator scarcity rents from ③; shift factors are network data computed from the reactances (not multipliers), and LMP = λ_ref − Σ shadow price × shift factor. **The slack bus is only the angle reference:** in a lossless DC-OPF its choice changes no dispatch, flow or LMP, only the split of each LMP into "energy" and "congestion" parts (checked on the toy); the "absorbs the losses" role belongs to AC power flow, as in TAMU's snapshot (68,725 MW generated vs 67,109 MW load). Sign conventions differ between solvers: pin them down against pandapower. TAMU's snapshot (`output_snapshot_mw`, `flow_snapshot_mw`) is a sanity check for the first run (same broad pattern, not identical: TAMU's is an AC power flow, not a cost minimization); `load_snapshot_mw` is the load until the time series are wired in. Open decisions waiting for it: load modeled per area or per bus; soft line limits with a penalty; **hydro** (8.3): keep it fixed at TAMU's schedule (simplest, matches TAMU's year), allow 0 to `PMAX` (curtailment only), or add a water budget (needed before hydro can rise, since it costs $0 and would otherwise run flat out); whether the 112 units offline in TAMU's snapshot are unavailable or just weren't needed; whether `PMIN` > 0 applies only to units in service; whether flowgate limits apply in one direction or both (8.3); **hub definitions** (a hub price = the average LMP of a chosen set of buses, e.g. per area, or only 500/230 kV buses like ERCOT's high-voltage hub buses). Hub prices, basis (node − hub), DART and CRR values are all LMP averages or differences, so they don't depend on the slack-bus choice.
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
4. **Long-term product vision** (from `_legacy/Clarifying_Questions.md`): a PowerSignals-style dashboard for the synthetic grid, with toggleable layers (transmission, generators, constraints, outages, nodal prices, live power); buses one color by default and colored by LMP only when that layer is on; lines colored by percent loading; a single hour, an animated range, or a whole-year summary; what-if scenarios (transmission upgrades, battery build-out) through the scenario layer (item 3); later weather-driven inputs; price products on top of the LMPs: hub prices, plant basis for PPAs, and hedging analysis such as DA-vs-RT (DART) spreads. Line ratings are assumed independent of temperature. The final product goes to the course presentation and a competition.
5. Revisit `_legacy/_ROADMAP.md` with the team.
