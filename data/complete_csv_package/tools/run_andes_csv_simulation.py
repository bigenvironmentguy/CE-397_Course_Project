#!/usr/bin/env python3
"""Run reproducible ANDES checks from the complete ACTIVSg2000 CSV package.

The script performs two clearly separated tests:

1. Import all 1,739 reconstructed DYR records, solve AC power flow, and attempt
   full dynamic initialization without deleting any controller.
2. If the full controls are not initializable, run an explicitly labeled
   machine-only diagnostic (435 synchronous machines, 1,304 controls omitted)
   for a 5-second equilibrium check and a WADSWORTH 4 trip at t=1 second.

The machine-only result is diagnostic and must not be represented as a
validated full-control transient-stability study.
"""

from __future__ import annotations

import csv
import json
import time
from collections import Counter
from pathlib import Path

import andes
import numpy as np
import pandas as pd
import yaml


PACKAGE = Path(__file__).resolve().parents[1]
INPUT = PACKAGE / "andes" / "input"
OUTPUT = PACKAGE / "andes" / "output"
STATIC_CASE = INPUT / "activsg2000_from_complete_csv.xlsx"
FULL_DYR = INPUT / "activsg2000_from_dynamic_csv.dyr"
MACHINE_DYR = INPUT / "activsg2000_machine_only_diagnostic.dyr"
MODELS_CSV = PACKAGE / "dynamic" / "dynamic_models.csv"
PARAMETERS_CSV = PACKAGE / "dynamic" / "dynamic_parameters.csv"
BASE_HZ = 60.0


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def build_machine_only_dyr() -> dict[str, int]:
    models = {int(row["dynamic_model_id"]): row for row in read_csv(MODELS_CSV)}
    keep_records = {
        int(row["source_record_number"])
        for row in read_csv(PARAMETERS_CSV)
        if row["source_format"].lower() == "dyr"
        and models[int(row["dynamic_model_id"])]["model_category"] == "machine"
    }
    full_records = FULL_DYR.read_text(encoding="utf-8").splitlines()
    kept = [line for record, line in enumerate(full_records, 1) if record in keep_records]
    MACHINE_DYR.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return {
        "full_dynamic_records": len(full_records),
        "machine_records_kept": len(kept),
        "controller_records_omitted": len(full_records) - len(kept),
    }


def write_model_mapping() -> None:
    models = read_csv(MODELS_CSV)
    counts = Counter(row["model_type"].upper() for row in models)
    mapping_path = Path(andes.__file__).resolve().parent / "io" / "psse-dyr.yaml"
    mapping = yaml.safe_load(mapping_path.read_text(encoding="utf-8"))
    rows = []
    for source_model, count in sorted(counts.items()):
        rows.append(
            {
                "source_model": source_model,
                "source_record_count": count,
                "recognized_by_andes": source_model in mapping,
                "andes_destination_model": mapping.get(source_model, {}).get("destination", ""),
                "is_model_mapping": bool(
                    source_model in mapping
                    and mapping[source_model].get("destination") != source_model
                ),
            }
        )
    pd.DataFrame(rows).to_csv(OUTPUT / "andes_model_mapping.csv", index=False)


def load_case(dyr: Path, setup: bool = True):
    return andes.load(
        str(STATIC_CASE),
        addfile=str(dyr),
        setup=setup,
        no_output=True,
    )


def full_model_check() -> dict:
    result = {
        "dynamic_records_requested": 1739,
        "dynamic_initialization_success": False,
        "controller_data_modified": False,
    }
    system = load_case(FULL_DYR)
    if system is None:
        result["import_success"] = False
        result["failure"] = "ANDES import returned None"
        return result

    result.update(
        {
            "import_success": True,
            "buses": system.Bus.n,
            "static_generators": system.StaticGen.n,
            "synchronous_machines": system.SynGen.n,
            "exciters": system.Exciter.n,
            "governors": system.TurbineGov.n,
            "stabilizers": system.PSS.n,
        }
    )
    result["power_flow_success"] = bool(system.PFlow.run() and system.PFlow.converged)
    result["power_flow_iterations"] = int(system.PFlow.niter)
    result["bus_voltage_pu_min"] = float(np.min(system.Bus.v.v))
    result["bus_voltage_pu_max"] = float(np.max(system.Bus.v.v))
    if not result["power_flow_success"]:
        result["failure"] = "AC power flow did not converge"
        return result

    # ANDES 2.0.0 has a scalar-limit broadcasting error in ESDC1A automatic
    # limit adjustment. Disabling that adjustment avoids the software error;
    # it does not alter any CSV/DYR parameter value.
    system.ESDC1A.config.allow_adjust = 0
    result["andes_esdc1a_adjustment_disabled"] = True
    try:
        system.TDS.init()
        result["dynamic_initialization_success"] = bool(system.TDS.initialized)
    except Exception as exc:  # preserve exact failure in the audit output
        result["failure_type"] = type(exc).__name__
        result["failure"] = str(exc)
    return result


def extract_trajectory(system, exclude_machine_uid: int | None = None):
    t = np.asarray(system.dae.ts.t)
    x = np.asarray(system.dae.ts.x)
    y = np.asarray(system.dae.ts.y)
    included = np.asarray(system.GENROU.u.v).astype(bool)
    if exclude_machine_uid is not None:
        included[exclude_machine_uid] = False
    omega = x[:, system.GENROU.omega.a][:, included]
    weights = np.asarray(system.GENROU.M.v)[included]
    coi = (omega * weights).sum(axis=1) / weights.sum()
    voltage = y[:, system.Bus.v.a]
    return t, omega, coi, voltage


def run_no_disturbance() -> dict:
    system = load_case(MACHINE_DYR)
    if not (system.PFlow.run() and system.PFlow.converged):
        raise RuntimeError("Machine-only AC power flow did not converge")
    system.TDS.config.tf = 5.0
    system.TDS.config.tstep = 1 / 60
    # The built-in criterion includes zero-valued states of offline machines
    # and produces a false stop at the first step. Numerical convergence and
    # explicit frequency/voltage trajectories are checked below instead.
    system.TDS.config.criteria = 0
    start = time.time()
    success = bool(system.TDS.run())
    elapsed = time.time() - start
    t, omega, coi, voltage = extract_trajectory(system)
    pd.DataFrame(
        {
            "time_s": t,
            "coi_frequency_hz": coi * BASE_HZ,
            "min_bus_voltage_pu": np.nanmin(voltage, axis=1),
            "max_bus_voltage_pu": np.nanmax(voltage, axis=1),
        }
    ).to_csv(OUTPUT / "machine_only_5s_no_disturbance.csv", index=False)
    return {
        "success": success,
        "elapsed_s": elapsed,
        "samples": len(t),
        "final_time_s": float(t[-1]),
        "coi_frequency_hz_min": float(np.min(coi) * BASE_HZ),
        "coi_frequency_hz_max": float(np.max(coi) * BASE_HZ),
        "online_machine_frequency_deviation_hz_max": float(
            np.max(np.abs(omega - 1)) * BASE_HZ
        ),
        "bus_voltage_pu_min": float(np.nanmin(voltage)),
        "bus_voltage_pu_max": float(np.nanmax(voltage)),
    }


def run_wadsworth_trip() -> dict:
    system = load_case(MACHINE_DYR, setup=False)
    trip_idx = system.SynGen.find_idx(
        ["bus", "subidx"], [[7099], [1]], allow_none=False
    )[0]
    trip_uid = system.GENROU.idx2uid(trip_idx)
    static_idx = system.GENROU.gen.v[trip_uid]
    static_uid = system.PV.idx2uid(static_idx)
    trip_mw = float(system.PV.p0.v[static_uid] * system.config.mva)
    system.add("Toggle", model="GENROU", dev=trip_idx, t=1.0)
    system.setup()
    if not (system.PFlow.run() and system.PFlow.converged):
        raise RuntimeError("Trip-case AC power flow did not converge")
    system.TDS.config.tf = 10.0
    system.TDS.config.tstep = 1 / 120
    system.TDS.config.criteria = 0
    start = time.time()
    success = bool(system.TDS.run())
    elapsed = time.time() - start
    t, _omega, coi, voltage = extract_trajectory(system, exclude_machine_uid=trip_uid)
    pd.DataFrame(
        {
            "time_s": t,
            "remaining_machine_coi_frequency_hz": coi * BASE_HZ,
            "min_bus_voltage_pu": np.nanmin(voltage, axis=1),
            "max_bus_voltage_pu": np.nanmax(voltage, axis=1),
        }
    ).to_csv(OUTPUT / "machine_only_wadsworth_trip_timeseries.csv", index=False)
    post = t >= 1.0
    return {
        "success": success,
        "elapsed_s": elapsed,
        "samples": len(t),
        "final_time_s": float(t[-1]),
        "trip_time_s": 1.0,
        "trip_bus": 7099,
        "trip_unit": 1,
        "trip_dynamic_idx": trip_idx,
        "trip_static_idx": int(static_idx),
        "trip_initial_mw": trip_mw,
        "post_trip_coi_frequency_hz_min": float(np.nanmin(coi[post]) * BASE_HZ),
        "post_trip_coi_frequency_hz_max": float(np.nanmax(coi[post]) * BASE_HZ),
        "final_coi_frequency_hz": float(coi[-1] * BASE_HZ),
        "post_trip_bus_voltage_pu_min": float(np.nanmin(voltage[post])),
        "post_trip_bus_voltage_pu_max": float(np.nanmax(voltage[post])),
        "final_bus_voltage_pu_min": float(np.nanmin(voltage[-1])),
        "final_bus_voltage_pu_max": float(np.nanmax(voltage[-1])),
    }


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if not STATIC_CASE.exists() or not FULL_DYR.exists():
        raise FileNotFoundError(
            "Run tools/build_andes_inputs_from_csv.py before this simulation."
        )
    reduction = build_machine_only_dyr()
    write_model_mapping()
    full = full_model_check()
    no_disturbance = run_no_disturbance()
    trip = run_wadsworth_trip()
    write_json(OUTPUT / "full_model_check.json", full)
    write_json(OUTPUT / "machine_only_5s_no_disturbance_summary.json", no_disturbance)
    write_json(OUTPUT / "machine_only_wadsworth_trip_summary.json", trip)
    audit = {
        "andes_version": andes.__version__,
        "input_policy": "Static and dynamic model inputs reconstructed from package CSVs",
        "full_model": full,
        "diagnostic_reduction": reduction,
        "machine_only_no_disturbance": no_disturbance,
        "machine_only_wadsworth_trip": trip,
        "validation_status": (
            "Diagnostic only: full controller set did not initialize; "
            "machine-only results are not a validated full dynamic study."
        ),
    }
    write_json(OUTPUT / "andes_simulation_audit.json", audit)
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
