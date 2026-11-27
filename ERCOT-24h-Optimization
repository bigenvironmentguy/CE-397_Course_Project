# ERCOT 24-Hour DC Optimal Power Flow

A Python framework for evaluating economic dispatch on the synthetic Texas2k Series24 Case 1 transmission network under normal and modified operating conditions. The model minimizes quadratic generation costs using Pyomo and IPOPT while enforcing nodal power balance, generator limits and DC transmission flow limits.

## Repository structure

```text
.
├── README.md
├── Optimization.zip
├── optimizer.py
├── engine.py
├── examples.py
├── verify.py
├── requirements.txt
├── .gitignore
└── reference/
    ├── snapshot_dc_opf.py
    ├── early_generic_dc_opf.py
    ├── sequential_24h_ipopt_fixed.py
    └── sequential_24h_ipopt_n1.py
```

`optimizer.py` is the main scenario interface; `engine.py` contains the optimization formulation. `examples.py` provides runnable scenarios, and `verify.py` checks benchmark reproduction. The reference directory preserves earlier implementations. Keep the supplied input archive unchanged.

## Installation

Download or clone the repository and open a terminal in the directory containing `optimizer.py`. An isolated Conda environment is recommended:

```bash
conda create -n ercot-opf -c conda-forge python=3.11 ipopt pip
conda activate ercot-opf
python -m pip install -r requirements.txt
```

For optional notebook use:

```bash
python -m pip install jupyter matplotlib
jupyter notebook
```

Check solver availability:

```python
import pyomo.environ as pyo
print(pyo.SolverFactory("ipopt").available(exception_flag=False))
```

The expected output is `True`. If IPOPT is not detected, install a compatible executable and pass its local path using `solver_path` in Python or `--solver-path` on the command line. No machine-specific path is required when IPOPT is on PATH.

## Quick start

Run the normal and generator-outage scenarios from the repository directory:

```bash
python examples.py normal
python examples.py n1
```

Alternatively, use Python or Jupyter:

```python
from optimizer import solve_24h
from examples import SCENARIOS
import numpy as np

solver_path = None  # Set to a local IPOPT executable only if needed.

normal = solve_24h(source="Optimization.zip", scenario="normal",
                   solver_path=solver_path, output_dir="results_normal")
n1 = solve_24h(source="Optimization.zip", scenario="n1",
               generator_outages=[379], solver_path=solver_path,
               output_dir="results_n1")

display(normal["summary"])  # Jupyter
```

Use a fresh output directory for each run. The N-1 case removes WADSWORTH 4 (generator ID 379, MATLAB row 380, bus 7099) for all 24 hours and reoptimizes dispatch.

## Example scenarios

Run any of the following individually with `python examples.py SCENARIO`, replacing `SCENARIO` with the name in the table. An optional `--output-dir` selects a new results directory.

| Scenario | Modification |
|---|---|
| `normal` | Original prescribed commitment and default hourly demand |
| `n1` | Generator 379 unavailable all day |
| `high_demand` | Increase system demand by 10% |
| `line_outage` | Remove branch 611 |
| `combined` | Remove generator 379 and branch 611; increase demand by 5% |
| `temporary_outage` | Remove generator 379 during hours 12–18 |
| `line_upgrade` | Set branch 611 rating to 250 MW |
| `low_wind` | Limit wind availability to 80% of PMAX |
| `local_load` | Set bus 7099 demand to 100 MW in hour 17 |
| `capacity` | Set generator 379 PMAX to 1,354.3 MW |

In Python, the same configurations are available through `SCENARIOS`:

```python
upgrade = solve_24h(scenario="line_upgrade", output_dir="results_upgrade",
                    solver_path=solver_path, **SCENARIOS["line_upgrade"])
```

Examples are illustrative, not guaranteed feasible.

## Custom scenarios

The following inputs can be changed without editing the optimization engine:

| Argument | Meaning |
|---|---|
| `profile` | 24 positive hourly demand multipliers |
| `demand_multiplier` | Additional system-wide demand scaling |
| `generator_outages` | Original generator IDs to remove |
| `branch_outages` | Original branch IDs to remove |
| `wind_availability`, `solar_availability` | 24 hourly fractions between 0 and 1 |
| `renewable_zero_min` | Set renewable PMIN to zero by default |
| `changes` | Ordered individual component edits |

Each edit specifies `kind`, `id`, `value`, and optionally `hours` (1–24 inclusive). Omit `hours` to apply the change all day.

| Edit kind | Component ID | Replacement value |
|---|---|---|
| `generator_status` | Generator ID | Boolean |
| `branch_status` | Branch ID | Boolean |
| `pmin`, `pmax` | Generator ID | MW |
| `rating` | Branch ID | MW (DC approximation) |
| `bus_load` | Bus number | MW |
| `c2` | Generator ID | Quadratic cost coefficient, $/(MW²·h) |
| `c1` | Generator ID | Linear cost coefficient, $/MWh |
| `c0` | Generator ID | Constant cost coefficient, $/h |

```python
custom = solve_24h(
    scenario="custom",
    output_dir="results_custom",
    solver_path=solver_path,
    changes=[
        {"kind": "generator_status", "id": 379, "value": False,
         "hours": list(range(12, 19))},
        {"kind": "rating", "id": 611, "value": 250},
        {"kind": "bus_load", "id": 4192, "value": 500, "hours": [17]},
    ],
)
```

IDs refer to the original CSV identifiers, not filtered row positions. Numeric edits are absolute replacements, not increments. Bus load edits replace the already scaled hourly demand. Later edits override earlier edits; renewable availability scales edited PMAX. Preserve convex quadratic costs and consistent generator limits.

### Custom demand and renewable profiles

```python
profile = np.array([
    .73, .70, .68, .67, .68, .71, .76, .81,
    .85, .88, .90, .92, .94, .96, .98, .99,
    1.00, .99, .97, .94, .89, .84, .79, .75
])

result = solve_24h(scenario="custom_profile", profile=profile,
                   wind_availability=np.full(24, .8),
                   solver_path=solver_path, output_dir="results_profile")
```

Use `np.ones(24)` for constant snapshot demand. The default profile is illustrative, not historical.

## Outputs

| File | Contents |
|---|---|
| `summary.csv` | Daily cost, energy, peak demand, solver status and validation errors |
| `hourly_summary.csv` | Hourly costs, demand and operating metrics |
| `dispatch_24h.csv` | Generator dispatch and prescribed status |
| `bus_lmps_24h.csv` | Bus demand, voltage angles and LMPs |
| `branch_flows_24h.csv` | Branch flows, ratings and loading |
| `scenario.json` | Scenario input configuration |

The function also returns DataFrames under `summary`, `hourly`, `dispatch`, `buses`, and `branches`. Offline generators and branches remain in the output with zero generation or flow; offline loading is blank. Failed hours raise an exception rather than reporting a completed scenario.

## Original snapshot model

Run the matched-data single-hour reference model from the repository directory:

```bash
python reference/snapshot_dc_opf.py --zip Optimization.zip
```

Or in Python:

```python
from reference.snapshot_dc_opf import solve_snapshot
snapshot = solve_snapshot(source="Optimization.zip", solver_path=solver_path,
                          output_dir="snapshot_results")
```

The earlier generic reference script may require a different CSV schema.

## Benchmark verification

```bash
python verify.py
```

Or use `from verify import verify` followed by `verify(solver_path=solver_path)` in Python. Use fresh `verify_normal` and `verify_n1` directories. The verification script reruns both 24-hour cases and compares hour 17 and daily cost against established targets.

| Metric | Normal | N-1 |
|---|---:|---:|
| Peak demand (MW) | 67,109.21 | 67,109.21 |
| Peak hourly cost ($/h) | 1,188,611.860 | 1,202,586.131 |
| Five-minute equivalent cost ($) | 99,050.988 | 100,215.511 |
| Peak load-weighted LMP ($/MWh) | 18.443 | 18.618 |
| Peak median LMP ($/MWh) | 18.420 | 18.610 |
| Peak minimum LMP ($/MWh) | 8.206 | 15.217 |
| Peak maximum LMP ($/MWh) | 21.696 | 19.698 |
| Daily cost ($, rounded) | 24,185,170 | 24,486,200 |
| Daily demand (MWh) | 1,364,330.24 | 1,364,330.24 |
| WADSWORTH 4 output (MW) | 1,354.30 | 0 |

These targets come from previously validated models. The consolidated wrapper has been syntax checked but has not been numerically verified here. Run the verification and test new scenario options before drawing conclusions.

## Assumptions and limitations

- Synthetic 2,000-bus network with 544 generators; 431 originally online.
- Independent hourly, lossless DC-OPF using original quadratic costs and RATE_A limits.
- Prescribed commitment; no optimized startups, shutdowns, minimum up/down times or inter-hour ramping in the default framework.
- Renewable PMIN defaults to zero; availability defaults to original PMAX.
- One angle reference per active electrical island; no automatic load shedding or constraint relaxation.
- No interface constraints, AC voltage magnitude or reactive power constraints, or transient stability analysis.
- The outage case is corrective reoptimization, not preventive security-constrained OPF.

Solver iteration limits or numerical failures do not by themselves prove infeasibility. Inspect solver status and constraint residuals before interpreting results.

## Data provenance

Use the supplied matched Texas2k Series24 Case 1 archive and its internal documentation as the authoritative data source. This is a synthetic grid model, not a representation of current ERCOT operations. Confirm redistribution permissions for the supplied data and code before publishing a public repository.
