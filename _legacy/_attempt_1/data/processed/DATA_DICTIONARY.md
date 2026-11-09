# Processed data — data dictionary

Clean tables built from TAMU's ACTIVSg2000 synthetic Texas grid by `src/extract.py`.
Do not edit these by hand; change the script (or, for what-if scenarios, a copy of a table) and rerun.

```
python src/extract.py        # from the grid-model folder; rebuilds every file here and runs 14 consistency checks
```

## Where each table comes from

| Source file | Release | Used for |
|---|---|---|
| `data/ACTIVSg2000/case_ACTIVSg2000.m` | MATPOWER case, Aug 9 2018 (canonical) | Network: impedances, ratings, generator limits, cost curves, fuels, snapshot load |
| `data/ACTIVSg2000/Misc/ACTIVSg2000.aux` | PowerWorld text export, Feb 3 2018 | Only fields that did not change between releases: coordinates, names, substations, areas, zones, circuit IDs, line-vs-transformer flag, unit IDs, the 16 interfaces |
| `data/Time_Series/ACTIVISg2000_load_time_series_MW.csv` | 2016 hourly | `load_hourly.csv` |
| `data/Time_Series/ACTIVISg2000_renewable_time_series_MW.csv` | 2016 hourly | `renewables_hourly.csv` |
| `data/ACTIVSg2000/scenarios_ACTIVSg2000.m` | Oct 2017 | Cross-check of hourly load by area only |

The two releases share the same buses, branches (same bus pairs and orientation), and generator order; `extract.py` stops with an error if that ever stops being true. They differ in 124 line ratings and 410 cost curves; we always use the Aug 2018 values.

## ID conventions
- **`bus_num`** -> TAMU's bus number (1001–8160, not consecutive). Also the column names of `load_hourly.csv`.
- **`branch_id`, `gen_id`** -> 0-based row position in the `.m` file. `gen_id` values are the column names of `renewables_hourly.csv`.
- **`substation_id`, `area_id`, `zone_id`, `interface_id`** -> TAMU's own numbers.
- **Units** -> MW, kV, per-unit on a 100 MVA base (`*_pu`), $/h and $/MWh for costs.

## `substations.csv` — 1,250 rows, one per substation (the points on the map)
| Column | Meaning |
|---|---|
| `substation_id` | TAMU substation number (1–1250) |
| `name` | Substation name, e.g. `ODESSA 2` |
| `lat`, `lon` | Location (degrees). Every bus in the substation shares it |

## `buses.csv` — 2,000 rows, one per bus (electrical node; one per voltage level in a substation)
| Column | Meaning |
|---|---|
| `bus_num` | TAMU bus number |
| `name` | Bus name: substation name + an index, e.g. `O DONNELL 1 1` |
| `kv` | Nominal voltage. Transmission 500 / 230 / 161 / 115 kV; 13.2–24 kV buses are generator terminals |
| `area_id`, `area` | One of 8 areas: Far West, North, West, South, North Central, South Central, Coast, East |
| `zone_id`, `zone` | One of 28 named zones, e.g. Houston, Austin, Panhandle |
| `substation_id` | Substation the bus sits in |
| `is_slack` | `True` for bus 7098 only, the angle reference (θ = 0) of the DC-OPF |
| `load_snapshot_mw` | Load in TAMU's single snapshot (total 67,109 MW); 1,125 buses carry load |
| `lat`, `lon` | Copied from the substation |

## `branches.csv` — 3,206 rows, one per line or transformer
| Column | Meaning |
|---|---|
| `branch_id` | 0-based row in the `.m` file |
| `name` | `from-to ckt n`, e.g. `1001-1064 ckt 2` |
| `from_bus`, `to_bus` | End buses; positive flow means from → to |
| `circuit` | Circuit number (1–8). 957 rows share a bus pair with another row: these are **parallel circuits, not duplicates** |
| `type` | `line` (2,345) or `transformer` (861, both ends in the same substation) |
| `r_pu` | Resistance (losses). Not used by the DC-OPF |
| `x_pu` | Reactance: lower x draws more flow. Used by the DC-OPF |
| `b_pu` | Line charging (AC only). Not used by the DC-OPF |
| `tap` | 0 = line, 1 = transformer at nominal tap. No phase shifters exist |
| `rate_mw` | Normal rating (MVA, treated as MW in DC), 19–4,352. **The congestion limit.** TAMU gives no emergency ratings |
| `in_service` | All `True` in the base case; set to `False` to model an outage |
| `pf_snapshot_mw` | Flow in TAMU's AC snapshot; cross-check only |

## `generators.csv` — 544 rows, one per generating unit
| Column | Meaning |
|---|---|
| `gen_id` | 0-based row in the `.m` file |
| `bus_num` | Bus the unit connects to |
| `unit_id` | Unit number at that bus (matches `#n` in TAMU's renewable CSV) |
| `fuel` | gas (367 units, 63.8 GW) · coal (39, 14.5 GW) · wind (87, 12.6 GW) · nuclear (4, 5.1 GW) · hydro (25, 2.6 GW) · solar (22, 0.8 GW) |
| `in_service` | On/off **in TAMU's snapshot** (432 on). Hourly runs currently ignore this (see assumptions) |
| `p_min_mw` | Minimum output when on. 0 for wind/solar |
| `p_max_mw` | Capacity. **For wind/solar this is the nameplate**, taken from the `.m`'s `apf` column (the `.m` pins their PMAX = PMIN = snapshot output) |
| `p_snapshot_mw` | Output in TAMU's snapshot |
| `c2`, `c1`, `c0` | Cost curve: cost ($/h) = c2·P² + c1·P + c0, P in MW. Marginal cost = 2·c2·P + c1. Wind/solar cost 0 |

No ramp rates, start-up costs, or reserve data exist in the TAMU files (all zero).

## `interfaces.csv` — 16 rows, one per flowgate
| Column | Meaning |
|---|---|
| `interface_id`, `name` | TAMU interface, e.g. `Coast-East` |
| `from_area_id`, `from_area`, `to_area_id`, `to_area` | The two areas. The interface = **every** branch tying them; flow is positive from → to |
| `limit_mw` | TAMU's MW limit (561 to 18,450) |

## `load_hourly.csv` — 8,784 rows (every hour of 2016, a leap year) × 1,125 bus columns
- **`timestamp`** -> hour beginning, `YYYY-MM-DD HH:MM`, as given by TAMU (time zone not stated).
- **One column per load bus** (`bus_num`), in MW. TAMU lists 1,350 individual loads; several share a bus and are summed here.
- **Checked** -> the bus columns add up to TAMU's `Total MW Load` every hour; hourly totals match `scenarios_ACTIVSg2000.m`. That file puts one small load in a different area (areas 5 and 6 differ by ≤ 4 MW).
- **Caution** -> TAMU's per-bus series are not shaped like the snapshot. About 100 buses peak at more than 5× their snapshot load, beyond what their radial lines or transformers can carry. The DC-OPF therefore defaults to **area-scaled** load: each area's hourly total is split across its buses in snapshot proportions, as `scenarios_ACTIVSg2000.m` does. See `load_mode` in `src/dcopf.py`.

## `renewables_hourly.csv` — 8,784 rows × 109 columns (every wind and solar unit)
- **`timestamp`** -> same convention as above.
- **One column per unit** (`gen_id`) -> available MW that hour (the most it could produce; the OPF may curtail).
- **Three wind units exceed nameplate** -> `gen_id` 91, 100 and 181 peak about 28% above `p_max_mw`. The series is kept as-is.
