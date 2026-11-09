# Script Briefs

The detail behind `TEAM_PLAN.md`. Read the formats below, then only your own role's scripts. Each brief says what a script must do and how to know it works; how you write it is up to you.

## Extra setup for some roles

- **Anyone running the market (Roles A and B):** download `ACTIVISg2000_load_time_series_MW.csv` and `ACTIVISg2000_renewable_time_series_MW.csv` from TAMU's ACTIVSg2000 page (electricgrids.engr.tamu.edu) into `data/raw/Time_Series/`. They are too large for GitHub.
- **Map replay (Role C):** with the environment active, run `npm ci` once.

## Words used here

| Term | Meaning |
|---|---|
| Node | A point where power enters or leaves. The full grid has 2,000 (called buses); the small model has 8, one per region |
| Link | A connection between two nodes (a line or transformer), with a maximum power it can carry |
| Flowgate | A group of links with one combined limit |
| Power flow | Given a dispatch, works out where the power goes |
| DC-OPF | Finds the cheapest dispatch that respects every limit, and gives the prices |
| Nodal price (LMP) | The cost of one more MW at a node: an energy part plus a congestion part |
| Shift factor | How much of 1 MW injected at a node ends up on a given link |

## 1. The shared formats

These tables are what connect everyone's work. Column names must match exactly.

**Inputs for a day** (`time_series.py`). `hour_start` looks like `2016-08-11 15:00`.

| Table | Columns |
|---|---|
| `loads` | `hour_start, bus_number, load_mw` |
| `renewables` | `hour_start, bus_number, unit_number, available_mw` |

**The model for one hour** (from `area_model.py` or `full_model.py`, into `dc_opf.py`)

| Table | Columns |
|---|---|
| `nodes` | `node_id, node_name, load_mw, is_reference` (exactly one reference node) |
| `links` | `link_id, link_name, from_node, to_node, reactance_pu, limit_mw` |
| `generators` | `generator_id, node_id, fuel, min_output_mw, max_output_mw, cost_quadratic, cost_linear` |
| `flowgates` | `flowgate_name, limit_mw` (empty in the 8-node model) |
| `flowgate_members` | `flowgate_name, link_id, direction` (+1 or −1; empty in the 8-node model) |

**Results** (from `run_market.py`, into `results/<run_name>/`, one row per item per hour)

| File | Columns |
|---|---|
| `node_results.csv` | `hour_start, node_id, load_mw, generation_mw, price, energy_price, congestion_price` |
| `link_results.csv` | `hour_start, link_id, flow_mw, limit_mw, shadow_price` |
| `generator_results.csv` | `hour_start, generator_id, fuel, output_mw, available_mw, curtailed_mw` |

Prices are in $/MWh. A positive `flow_mw` runs from `from_node` to `to_node`.

## 2. What each script must do

### Role B

**`time_series.py`: what does the grid need from one day of 2016?**
- **Read** both time-series files. Skip their extra first line (`PWOPFTimePoint...`); each then has 8,784 rows.
- **Select** the 24 rows of a date. Dates are written like `8/11/2016`, times like `3:00:00 PM`.
- **Loads:** columns are named `Bus 1001 #1 MW`. Add up the loads on the same bus.
- **Renewables:** columns are named `Gen 1011 #1 MW` (bus, then unit).
- **Must pass for 8/11/2016 at 3 PM:** 1,125 buses; total load 66,275.70 MW; 109 units; solar 198.28 MW; wind 1,482.56 MW.

**`area_model.py`: how do we shrink the grid to 8 regions?**
- **Nodes:** one per area, with load = the sum of its buses. The reference is Coast, the area containing bus 7098.
- **Links:** a tie is a branch whose two buses are in different areas. Combine each area pair's ties in parallel: 1 / x = sum of (1 / each tie's reactance).
- **Link limit:** that pair's limit in `interfaces.csv` × `LIMIT_SCALE`, a setting that defaults to 1.
- **Generators:** all 544 units, each at its area's node. Minimum output 0. Wind and solar maximum = that hour's available MW. Everything else = `max_output_mw`.
- **Must pass:** 131 ties; 15 links (North Central–South has a limit but no ties, so no link); 544 units; 87,734.62 MW available at 3 PM on 8/11/2016.

**`full_model.py`: the same tables at full size**
- **Nodes:** the 2,000 buses, with loads from the hour. The reference is bus 7098.
- **Links:** the 3,206 branches, using `reactance_pu` and `rating_mw`.
- **Generators:** the 544 units, at their own buses.
- **Flowgates:** the 16 rows of `interfaces.csv`. Members are the ties between those two areas. Direction is +1 if the tie runs from `from_area` to `to_area`, −1 if the other way.

### Role A

**`dc_opf.py`: what is the cheapest dispatch, and what does power cost at each node?** It must never mention areas, so it works for any size of grid.
- **Minimize** the sum over units of `cost_quadratic`·P² + `cost_linear`·P.
- **Subject to:**
  1. At each node: generation − power sent out = load.
  2. On each link: −limit ≤ flow ≤ limit, where flow = (angle at from_node − angle at to_node) / reactance × 100.
  3. For each unit: minimum ≤ P ≤ maximum.
  4. Angle at the reference node = 0.
  5. For each flowgate: −limit ≤ sum of (direction × member flow) ≤ limit.
- **Return** dispatch, angles, flows, node prices (the multipliers of 1) and link shadow prices (the multipliers of 2).
- **Split each price:** energy part = the reference node's price; congestion part = the rest. Check it against shift factors: price = reference price − sum of (shadow price × shift factor).
- **Also include a power flow:** with dispatch fixed, compute angles and flows. Fed the market's dispatch, it must give the same flows.
- **Must pass the 3-node test:** three links of reactance 0.1 (1–3, 1–2, 2–3). Link 1–3 limited to 80 MW; the others unlimited. Node 1 has a $10/MWh unit and node 2 a $30/MWh unit, each up to 200 MW. Node 3 has 150 MW of load. Reference = node 1. **Answer:** outputs 90 and 60 MW; flows 80, 10 and 70 MW; prices $10, $30 and $50; shadow price on link 1–3 of 60 in size; total cost $2,700/h.

**`run_market.py`: runs a day from start to finish**
- **Settings at the top:** `MODEL` (area or full), `DATE`, `LIMIT_SCALE`, `RUN_NAME`.
- **Steps:** for each of the 24 hours, build the model, solve it, split the prices, check them. Stop before saving if any check failed. Write the shared-format results.
- **Must pass (8-node model, `LIMIT_SCALE` 1):** 8/11/2016 3 PM gives $19.12/MWh at all nodes, with nothing congested or curtailed. At `LIMIT_SCALE` 0.5 that hour has four full links and prices from $18.46 (Coast) to $19.67 (South). 3/6/2016 4 PM at 0.5 gives $0 in Far West and 1,184 MW curtailed.

### Role C

**`answer_key.py`: the independent answer**
- Run the `pandapower` package's own power flow (`rundcpp`) and market (`rundcopp`) on TAMU's case file, and save flows, angles and prices. It uses none of our code.
- Match branches by from-bus, to-bus and circuit order. pandapower labels branch types differently from ours.

**`compare_results.py`: are we right?**
- Compare our 2,000-node results with the answer key and with the flows and angles TAMU stored in `data/processed/`.
- Report the typical and the largest differences, and list the worst items.
- TAMU's stored hour includes losses and ours doesn't, so expect small differences. Spread the losses over the loads first (load × 1.024) when comparing against TAMU.

**Map replay: the day on the map**
- **Start now:** hand-make `results/sample/` with the shared-format columns (a few nodes and links, two hours).
- **Add** the day's results to the map data, a time slider with play and pause, lines colored by how full they are, and nodes colored by price.
- A line is as full as its busiest circuit. Show curtailment in the side panel.
- The map's code is in `web/grid_map/source/`. `npm run dev` previews it live; add a new layer beside `CorridorLayer.jsx`.

**Slides:** the story of the problem, the method, the proof and a demo. Everyone contributes their part.

## 3. Open items to decide on Nov 20

1. **Line limits on the full grid.** With strict limits, all 24 hours of 8/11/2016 had no solution in a trial run: the hourly loads overload some local lines even at lowest demand. Allowing small overloads at a penalty works (about 20–1,700 MW on 1–40 branches per hour), but then the highest prices reflect the penalty we pick. Choose the penalty, and find out why this happens.
2. **Full-grid settings.** The 8-node model uses all units, no minimum outputs, hydro up to its maximum and no losses. Keep these for the full grid, or follow TAMU more closely?
3. **Map time step.** TAMU's data is hourly, so the map changes once per simulated hour. Shorter steps would need estimated in-between values.
4. **Which day to demo,** and how to compute regional hub prices on the full grid.
