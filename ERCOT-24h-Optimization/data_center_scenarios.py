"""Run reproducible hourly data-center scenarios on the Texas2k DC-OPF.

The data-center shape is derived from measured Frontier facility power on
2023-07-12. It is added to the already-scaled load at one existing bus. These
are independent hourly DC-OPF snapshots, not a dynamic or five-minute model.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import DEFAULT_PROFILE, _read
from optimizer import solve_24h


ROOT = Path(__file__).resolve().parent
PROFILE_PATH = ROOT / "data" / "frontier_2023-07-12_hourly.csv"
DEFAULT_SOURCE = ROOT / "Optimization.zip"
DEFAULT_BUS_NUMBER = 5385

DATASET_DOI = "https://doi.org/10.6084/m9.figshare.24391240.v4"
DATASET_LICENSE = "CC BY 4.0"

SCENARIOS = {
    "profile_150": {
        "description": "Frontier daily shape scaled to a 150 MW peak",
        "mode": "profile",
        "capacity_mw": 150.0,
        "generator_outages": [],
    },
    "profile_300": {
        "description": "Frontier daily shape scaled to a 300 MW peak stress case",
        "mode": "profile",
        "capacity_mw": 300.0,
        "generator_outages": [],
    },
    "peak_pickup_150": {
        "description": "150 MW facility connects at system-peak hour 17 and remains online",
        "mode": "pickup",
        "capacity_mw": 150.0,
        "pickup_hour": 17,
        "generator_outages": [],
    },
    "profile_150_n1": {
        "description": "150 MW Frontier profile plus all-day outage of generator 379",
        "mode": "profile",
        "capacity_mw": 150.0,
        "generator_outages": [379],
    },
}


def load_frontier_profile(path: Path = PROFILE_PATH) -> pd.DataFrame:
    """Read and validate the 24-hour derived Frontier profile."""
    profile = pd.read_csv(path)
    required = {
        "simulation_hour",
        "source_hour_start",
        "frontier_total_power_mw",
        "normalized_to_day_peak",
    }
    missing = required.difference(profile.columns)
    if missing:
        raise ValueError(f"Profile is missing columns: {sorted(missing)}")
    if profile["simulation_hour"].tolist() != list(range(1, 25)):
        raise ValueError("Profile must contain simulation hours 1 through 24 in order")
    values = profile["normalized_to_day_peak"].to_numpy(float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Normalized profile must contain positive finite values")
    if not np.isclose(values.max(), 1.0, atol=1e-6):
        raise ValueError("Normalized profile must have a peak of 1.0")
    return profile


def data_center_load(spec: dict, profile: pd.DataFrame) -> np.ndarray:
    """Build the hypothetical facility's 24 hourly MW values."""
    capacity = float(spec["capacity_mw"])
    if not np.isfinite(capacity) or capacity <= 0:
        raise ValueError("Data-center capacity must be positive and finite")
    if spec["mode"] == "profile":
        return capacity * profile["normalized_to_day_peak"].to_numpy(float)
    if spec["mode"] == "pickup":
        pickup_hour = int(spec["pickup_hour"])
        if pickup_hour not in range(1, 25):
            raise ValueError("Pickup hour must be between 1 and 24")
        load = np.zeros(24)
        load[pickup_hour - 1 :] = capacity
        return load
    raise ValueError(f"Unsupported data-center mode: {spec['mode']}")


def connection_bus(source: Path, bus_number: int) -> pd.Series:
    """Return one validated connection bus from the supplied case."""
    buses = _read(source, "buses")
    rows = buses.loc[buses["bus_number"].eq(bus_number)]
    if len(rows) != 1:
        raise ValueError(f"Expected one bus {bus_number}, found {len(rows)}")
    bus = rows.iloc[0]
    if not np.isfinite(float(bus["real_load_mw"])) or float(bus["real_load_mw"]) < 0:
        raise ValueError(f"Bus {bus_number} has invalid base load")
    return bus


def additive_load_changes(
    bus: pd.Series,
    facility_mw: np.ndarray,
    system_profile: np.ndarray = DEFAULT_PROFILE,
) -> tuple[list[dict], np.ndarray]:
    """Convert an additive facility load into the optimizer's absolute edits.

    The optimizer's ``bus_load`` edit replaces a bus's load after the base load
    has been scaled. These edits explicitly preserve that scaled base load and
    add the data-center demand.
    """
    facility_mw = np.asarray(facility_mw, dtype=float)
    system_profile = np.asarray(system_profile, dtype=float)
    if facility_mw.shape != (24,) or system_profile.shape != (24,):
        raise ValueError("Expected 24 hourly facility and system values")
    if not np.isfinite(facility_mw).all() or (facility_mw < 0).any():
        raise ValueError("Facility load must contain nonnegative finite values")
    base_load = float(bus["real_load_mw"]) * system_profile
    total_bus_load = base_load + facility_mw
    changes = [
        {
            "kind": "bus_load",
            "id": int(bus["bus_number"]),
            "value": float(total_bus_load[hour - 1]),
            "hours": [hour],
        }
        for hour in range(1, 25)
    ]
    return changes, base_load


def run_data_center_scenario(
    name: str,
    source: Path,
    output_dir: Path,
    bus_number: int = DEFAULT_BUS_NUMBER,
    solver_path: str | None = None,
) -> dict:
    """Run one named scenario and save its data-center-specific inputs."""
    spec = SCENARIOS[name]
    profile = load_frontier_profile()
    bus = connection_bus(source, bus_number)
    facility_mw = data_center_load(spec, profile)
    changes, base_bus_load = additive_load_changes(bus, facility_mw)

    result = solve_24h(
        source=source,
        output_dir=output_dir,
        scenario=f"data_center_{name}",
        profile=DEFAULT_PROFILE,
        changes=changes,
        generator_outages=spec["generator_outages"],
        solver_path=solver_path,
    )

    load_table = pd.DataFrame(
        {
            "hour": np.arange(1, 25),
            "system_load_multiplier": DEFAULT_PROFILE,
            "base_bus_load_mw": base_bus_load,
            "data_center_load_mw": facility_mw,
            "total_bus_load_mw": base_bus_load + facility_mw,
        }
    )
    load_table.to_csv(output_dir / "data_center_load_24h.csv", index=False)

    metadata = {
        "scenario": name,
        "description": spec["description"],
        "model_resolution": "24 independent hourly lossless DC-OPF snapshots",
        "dynamic_simulation": False,
        "connection_bus": {
            "bus_number": int(bus["bus_number"]),
            "bus_name": str(bus["bus_name"]),
            "base_voltage_kv": float(bus["base_voltage_kv"]),
            "area": str(bus["area_name"]),
            "latitude": float(bus["latitude"]),
            "longitude": float(bus["longitude"]),
            "unscaled_base_load_mw": float(bus["real_load_mw"]),
        },
        "data_center": {
            "mode": spec["mode"],
            "capacity_mw": float(spec["capacity_mw"]),
            "pickup_hour": spec.get("pickup_hour"),
            "hourly_load_mw": facility_mw.tolist(),
        },
        "generator_outages": spec["generator_outages"],
        "profile_source": {
            "dataset": "Frontier HPC & Facility Data",
            "source_day": "2023-07-12",
            "aggregation": "mean of six measured 10-minute total-facility-power readings per hour",
            "doi": DATASET_DOI,
            "license": DATASET_LICENSE,
        },
    }
    (output_dir / "data_center_scenario.json").write_text(
        json.dumps(metadata, indent=2) + "\n"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=[*SCENARIOS, "all"])
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-root", type=Path, default=ROOT / "data_center_results")
    parser.add_argument("--bus-number", type=int, default=DEFAULT_BUS_NUMBER)
    parser.add_argument("--solver-path")
    args = parser.parse_args()

    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    summaries = []
    for name in names:
        output_dir = args.output_root / name
        print(f"Running {name}: {SCENARIOS[name]['description']}", flush=True)
        result = run_data_center_scenario(
            name=name,
            source=args.source,
            output_dir=output_dir,
            bus_number=args.bus_number,
            solver_path=args.solver_path,
        )
        summary = result["summary"].iloc[0].to_dict()
        summary["scenario"] = name
        summary["connection_bus"] = args.bus_number
        summary["data_center_peak_mw"] = SCENARIOS[name]["capacity_mw"]
        summaries.append(summary)

    comparison = pd.DataFrame(summaries)
    args.output_root.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(args.output_root / "scenario_comparison.csv", index=False)
    print(comparison.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
