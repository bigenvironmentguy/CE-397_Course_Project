#!/usr/bin/env python3
"""Run a CSV-native ACTIVSg2000 DC-OPF and dynamic inertia screen.

This runner deliberately does not claim to be an AC or full transient-stability
simulation. The cleaned network CSVs do not contain the reactive-power and
voltage-control fields needed to initialize one. Dynamic machine data are used
for coverage, aggregate inertia, and initial RoCoF calculations.
"""

from __future__ import annotations

import csv
import math
import statistics
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix


ROOT = Path(__file__).resolve().parent
BASE_MVA = 100.0
FREQUENCY_HZ = 60.0
SEGMENTS_PER_GENERATOR = 32
OUTAGE_BUS = 7099
OUTAGE_UNIT = "1"


def read_csv(name: str) -> list[dict[str, str]]:
    with (ROOT / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def as_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "yes", "active", "1"}


def normalize_unit(value: str) -> str:
    value = str(value).strip()
    return value[:-2] if value.endswith(".0") else value


def build_dynamic_data(models, parameters):
    by_model = defaultdict(dict)
    for row in parameters:
        if row.get("source_format", "aux") != "aux":
            continue
        value = row["numeric_value"]
        if value != "":
            parsed = float(value)
        elif row["boolean_value"] != "":
            parsed = as_bool(row["boolean_value"])
        else:
            parsed = row["text_value"]
        by_model[int(row["dynamic_model_id"])][row["parameter_name"]] = parsed

    machines = {}
    for row in models:
        if row["model_category"] != "machine":
            continue
        generator_id = int(row["generator_id"])
        params = by_model[int(row["dynamic_model_id"])]
        machines[generator_id] = {
            "dynamic_model_id": int(row["dynamic_model_id"]),
            "model_type": row["model_type"],
            "h_seconds": float(params["tsh"]),
            "damping": float(params.get("tsd", 0.0)),
            "mva_base": float(row["mva_base"]),
            "in_service": as_bool(row["in_service"]),
        }
    return machines


def solve_dc_opf(buses, branches, generators, outage=None):
    bus_numbers = [int(row["bus_number"]) for row in buses]
    bus_index = {number: index for index, number in enumerate(bus_numbers)}
    nb = len(buses)
    load = np.array([float(row["load_snapshot_mw"]) for row in buses])

    online = []
    for row in generators:
        enabled = as_bool(row["in_service"])
        key = (int(row["bus_number"]), normalize_unit(row["unit_number"]))
        if outage and key == outage:
            enabled = False
        online.append(enabled)

    fixed_bus_generation = np.zeros(nb)
    segment_specs = []
    constant_cost = 0.0
    for gen_index, row in enumerate(generators):
        if not online[gen_index]:
            continue
        pmin = float(row["min_output_mw"])
        pmax = float(row["max_output_mw"])
        a = float(row["cost_quadratic"])
        b = float(row["cost_linear"])
        c0 = float(row["cost_fixed"])
        bus = bus_index[int(row["bus_number"])]
        fixed_bus_generation[bus] += pmin
        constant_cost += a * pmin * pmin + b * pmin + c0
        available = max(0.0, pmax - pmin)
        if available <= 1e-10:
            continue
        width = available / SEGMENTS_PER_GENERATOR
        for segment in range(SEGMENTS_PER_GENERATOR):
            midpoint = pmin + (segment + 0.5) * width
            slope = 2.0 * a * midpoint + b
            segment_specs.append((gen_index, bus, width, slope))

    nseg = len(segment_specs)
    nvar = nb + nseg
    objective = np.zeros(nvar)
    bounds = [(None, None)] * nb + [(0.0, spec[2]) for spec in segment_specs]
    slack_candidates = [i for i, row in enumerate(buses) if as_bool(row["is_slack"])]
    slack = slack_candidates[0] if slack_candidates else 0
    bounds[slack] = (0.0, 0.0)

    eq_rows, eq_cols, eq_data = [], [], []
    ub_rows, ub_cols, ub_data, ub_rhs = [], [], [], []
    branch_coefficients = []
    active_branch_rows = []
    for branch_index, row in enumerate(branches):
        if not as_bool(row["in_service"]):
            branch_coefficients.append(None)
            continue
        f = bus_index[int(row["from_bus_number"])]
        t = bus_index[int(row["to_bus_number"])]
        x = float(row["reactance_pu"])
        tap = float(row["tap_ratio"])
        if abs(tap) < 1e-12:
            tap = 1.0
        coefficient = BASE_MVA / (x * tap)
        branch_coefficients.append((f, t, coefficient))
        active_branch_rows.append(branch_index)

        for row_index, col_index, value in (
            (f, f, coefficient), (f, t, -coefficient),
            (t, t, coefficient), (t, f, -coefficient),
        ):
            eq_rows.append(row_index)
            eq_cols.append(col_index)
            eq_data.append(value)

        rating = float(row["rating_mw"])
        constraint = len(ub_rhs)
        ub_rows.extend([constraint, constraint])
        ub_cols.extend([f, t])
        ub_data.extend([coefficient, -coefficient])
        ub_rhs.append(rating)
        constraint = len(ub_rhs)
        ub_rows.extend([constraint, constraint])
        ub_cols.extend([f, t])
        ub_data.extend([-coefficient, coefficient])
        ub_rhs.append(rating)

    for segment_index, (gen_index, bus, width, slope) in enumerate(segment_specs):
        variable = nb + segment_index
        eq_rows.append(bus)
        eq_cols.append(variable)
        eq_data.append(-1.0)
        objective[variable] = slope

    aeq = coo_matrix((eq_data, (eq_rows, eq_cols)), shape=(nb, nvar)).tocsr()
    beq = fixed_bus_generation - load
    aub = coo_matrix((ub_data, (ub_rows, ub_cols)), shape=(len(ub_rhs), nvar)).tocsr()
    result = linprog(
        objective,
        A_ub=aub,
        b_ub=np.array(ub_rhs),
        A_eq=aeq,
        b_eq=beq,
        bounds=bounds,
        method="highs",
        options={"dual_feasibility_tolerance": 1e-8, "primal_feasibility_tolerance": 1e-8},
    )
    if not result.success:
        raise RuntimeError(f"DC-OPF failed: {result.message}")

    theta = result.x[:nb]
    dispatch = np.zeros(len(generators))
    for index, row in enumerate(generators):
        if online[index]:
            dispatch[index] = float(row["min_output_mw"])
    for segment_index, (gen_index, _bus, _width, _slope) in enumerate(segment_specs):
        dispatch[gen_index] += result.x[nb + segment_index]

    actual_cost = 0.0
    for index, row in enumerate(generators):
        if not online[index]:
            continue
        pg = dispatch[index]
        actual_cost += (
            float(row["cost_quadratic"]) * pg * pg
            + float(row["cost_linear"]) * pg
            + float(row["cost_fixed"])
        )

    lmp = -np.asarray(result.eqlin.marginals)
    flows = np.zeros(len(branches))
    for branch_index, data in enumerate(branch_coefficients):
        if data is None:
            continue
        f, t, coefficient = data
        flows[branch_index] = coefficient * (theta[f] - theta[t])

    return {
        "success": True,
        "message": result.message,
        "dispatch": dispatch,
        "lmp": lmp,
        "flows": flows,
        "theta": theta,
        "cost_per_hour": actual_cost,
        "load_mw": float(load.sum()),
        "generation_mw": float(dispatch.sum()),
        "online": online,
    }


def inertia_metrics(generators, machines, dispatch, online):
    energy = 0.0
    covered_output = 0.0
    covered_capacity = 0.0
    total_output = 0.0
    total_capacity = 0.0
    machine_count = 0
    for index, row in enumerate(generators):
        if not online[index]:
            continue
        total_output += dispatch[index]
        total_capacity += float(row["max_output_mw"])
        machine = machines.get(int(row["generator_id"]))
        if not machine or not machine["in_service"]:
            continue
        machine_count += 1
        energy += machine["h_seconds"] * machine["mva_base"]
        covered_output += dispatch[index]
        covered_capacity += float(row["max_output_mw"])
    return {
        "machine_count": machine_count,
        "inertia_mw_s": energy,
        "covered_output_mw": covered_output,
        "output_coverage_pct": 100.0 * covered_output / total_output if total_output else 0.0,
        "covered_capacity_mw": covered_capacity,
        "capacity_coverage_pct": 100.0 * covered_capacity / total_capacity if total_capacity else 0.0,
    }


def write_csv(name, fieldnames, rows):
    with (ROOT / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {name}: {len(rows)} rows")


def main():
    buses = read_csv("buses.csv")
    branches = read_csv("branches.csv")
    generators = read_csv("generators.csv")
    models = read_csv("dynamic_models.csv")
    parameters = read_csv("dynamic_parameters.csv")
    machines = build_dynamic_data(models, parameters)

    baseline = solve_dc_opf(buses, branches, generators)
    outage = solve_dc_opf(buses, branches, generators, outage=(OUTAGE_BUS, OUTAGE_UNIT))
    baseline_inertia = inertia_metrics(
        generators, machines, baseline["dispatch"], baseline["online"]
    )
    outage_inertia = inertia_metrics(
        generators, machines, outage["dispatch"], outage["online"]
    )

    outage_index = next(
        index
        for index, row in enumerate(generators)
        if int(row["bus_number"]) == OUTAGE_BUS and normalize_unit(row["unit_number"]) == OUTAGE_UNIT
    )
    lost_mw = baseline["dispatch"][outage_index]
    initial_rocof = -FREQUENCY_HZ * lost_mw / (2.0 * outage_inertia["inertia_mw_s"])

    loads = np.array([float(row["load_snapshot_mw"]) for row in buses])
    baseline_weighted_lmp = float(np.dot(loads, baseline["lmp"]) / loads.sum())
    outage_weighted_lmp = float(np.dot(loads, outage["lmp"]) / loads.sum())

    def congestion_count(solution):
        return sum(
            1
            for row, flow in zip(branches, solution["flows"])
            if as_bool(row["in_service"])
            and abs(abs(flow) - float(row["rating_mw"])) <= 1e-4
        )

    summary_rows = []
    metrics = [
        ("solver_status", "text", "optimal", "optimal", "", "HiGHS lossless DC-OPF"),
        ("load", "MW", baseline["load_mw"], outage["load_mw"], outage["load_mw"] - baseline["load_mw"], "Fixed snapshot load"),
        ("generation", "MW", baseline["generation_mw"], outage["generation_mw"], outage["generation_mw"] - baseline["generation_mw"], "Lossless balance"),
        ("production_cost", "USD/hour", baseline["cost_per_hour"], outage["cost_per_hour"], outage["cost_per_hour"] - baseline["cost_per_hour"], "Quadratic cost evaluated at LP dispatch"),
        ("five_minute_cost", "USD/5 min", baseline["cost_per_hour"] / 12.0, outage["cost_per_hour"] / 12.0, (outage["cost_per_hour"] - baseline["cost_per_hour"]) / 12.0, "Hourly production cost divided by 12"),
        ("load_weighted_lmp", "USD/MWh", baseline_weighted_lmp, outage_weighted_lmp, outage_weighted_lmp - baseline_weighted_lmp, "Equality-constraint marginal values"),
        ("median_lmp", "USD/MWh", float(np.median(baseline["lmp"])), float(np.median(outage["lmp"])), float(np.median(outage["lmp"]) - np.median(baseline["lmp"])), "Across all buses"),
        ("minimum_lmp", "USD/MWh", float(np.min(baseline["lmp"])), float(np.min(outage["lmp"])), float(np.min(outage["lmp"]) - np.min(baseline["lmp"])), "Across all buses"),
        ("maximum_lmp", "USD/MWh", float(np.max(baseline["lmp"])), float(np.max(outage["lmp"])), float(np.max(outage["lmp"]) - np.max(baseline["lmp"])), "Across all buses"),
        ("binding_branches", "count", congestion_count(baseline), congestion_count(outage), congestion_count(outage) - congestion_count(baseline), "At RATE_A within 0.0001 MW"),
        ("dynamic_machine_count", "count", baseline_inertia["machine_count"], outage_inertia["machine_count"], outage_inertia["machine_count"] - baseline_inertia["machine_count"], "Online generators with converted machine model"),
        ("dynamic_output_coverage", "percent", baseline_inertia["output_coverage_pct"], outage_inertia["output_coverage_pct"], outage_inertia["output_coverage_pct"] - baseline_inertia["output_coverage_pct"], "Share of optimized generation covered by machine models"),
        ("inertia_energy", "MW*s", baseline_inertia["inertia_mw_s"], outage_inertia["inertia_mw_s"], outage_inertia["inertia_mw_s"] - baseline_inertia["inertia_mw_s"], "Sum of H times machine MVA base"),
        ("initial_rocof", "Hz/s", 0.0, initial_rocof, initial_rocof, "Inertia-only initial estimate after generator trip"),
    ]
    for metric, units, base, event, difference, notes in metrics:
        summary_rows.append(
            {
                "metric": metric,
                "units": units,
                "baseline": base,
                "n_1_outage": event,
                "difference": difference,
                "notes": notes,
            }
        )
    write_csv(
        "simulation_summary.csv",
        ["metric", "units", "baseline", "n_1_outage", "difference", "notes"],
        summary_rows,
    )

    dispatch_rows = []
    for index, row in enumerate(generators):
        generator_id = int(row["generator_id"])
        machine = machines.get(generator_id)
        dispatch_rows.append(
            {
                "generator_id": generator_id,
                "bus_number": int(row["bus_number"]),
                "unit_number": normalize_unit(row["unit_number"]),
                "fuel": row["fuel"],
                "baseline_dispatch_mw": baseline["dispatch"][index],
                "n_1_dispatch_mw": outage["dispatch"][index],
                "dispatch_change_mw": outage["dispatch"][index] - baseline["dispatch"][index],
                "is_outage_generator": int(row["bus_number"]) == OUTAGE_BUS and normalize_unit(row["unit_number"]) == OUTAGE_UNIT,
                "has_dynamic_machine": bool(machine),
                "machine_model": machine["model_type"] if machine else "",
                "inertia_h_seconds": machine["h_seconds"] if machine else "",
                "machine_mva_base": machine["mva_base"] if machine else "",
            }
        )
    write_csv(
        "simulation_dispatch.csv",
        [
            "generator_id", "bus_number", "unit_number", "fuel", "baseline_dispatch_mw",
            "n_1_dispatch_mw", "dispatch_change_mw", "is_outage_generator",
            "has_dynamic_machine", "machine_model", "inertia_h_seconds", "machine_mva_base",
        ],
        dispatch_rows,
    )

    price_rows = []
    for index, row in enumerate(buses):
        price_rows.append(
            {
                "bus_number": int(row["bus_number"]),
                "bus_name": row["bus_name"],
                "load_mw": float(row["load_snapshot_mw"]),
                "baseline_lmp": baseline["lmp"][index],
                "n_1_lmp": outage["lmp"][index],
                "lmp_change": outage["lmp"][index] - baseline["lmp"][index],
            }
        )
    write_csv(
        "simulation_bus_prices.csv",
        ["bus_number", "bus_name", "load_mw", "baseline_lmp", "n_1_lmp", "lmp_change"],
        price_rows,
    )

    flow_rows = []
    for index, row in enumerate(branches):
        rating = float(row["rating_mw"])
        base_flow = baseline["flows"][index]
        event_flow = outage["flows"][index]
        flow_rows.append(
            {
                "branch_id": int(row["branch_id"]),
                "branch_name": row["branch_name"],
                "from_bus_number": int(row["from_bus_number"]),
                "to_bus_number": int(row["to_bus_number"]),
                "rating_mw": rating,
                "baseline_flow_mw": base_flow,
                "baseline_utilization_pct": 100.0 * abs(base_flow) / rating,
                "n_1_flow_mw": event_flow,
                "n_1_utilization_pct": 100.0 * abs(event_flow) / rating,
                "flow_change_mw": event_flow - base_flow,
            }
        )
    write_csv(
        "simulation_branch_flows.csv",
        [
            "branch_id", "branch_name", "from_bus_number", "to_bus_number", "rating_mw",
            "baseline_flow_mw", "baseline_utilization_pct", "n_1_flow_mw",
            "n_1_utilization_pct", "flow_change_mw",
        ],
        flow_rows,
    )

    frequency_rows = []
    for step in range(21):
        time_s = step * 0.05
        frequency_rows.append(
            {
                "time_s": time_s,
                "frequency_hz": FREQUENCY_HZ + initial_rocof * time_s,
                "initial_rocof_hz_per_s": initial_rocof,
                "lost_generation_mw": lost_mw,
                "remaining_inertia_mw_s": outage_inertia["inertia_mw_s"],
                "method": "inertia_only_initial_screen",
            }
        )
    write_csv(
        "simulation_frequency_screen.csv",
        [
            "time_s", "frequency_hz", "initial_rocof_hz_per_s", "lost_generation_mw",
            "remaining_inertia_mw_s", "method",
        ],
        frequency_rows,
    )

    metadata_rows = [
        {"setting": "network_model", "value": "lossless DC power flow"},
        {"setting": "optimizer", "value": "scipy.optimize.linprog HiGHS"},
        {"setting": "generator_cost_approximation", "value": f"{SEGMENTS_PER_GENERATOR} piecewise-linear segments per flexible generator"},
        {"setting": "base_mva", "value": BASE_MVA},
        {"setting": "frequency_hz", "value": FREQUENCY_HZ},
        {"setting": "outage", "value": f"generator at bus {OUTAGE_BUS}, unit {OUTAGE_UNIT}"},
        {"setting": "dynamic_use", "value": "machine H and MVA base for aggregate inertia and initial RoCoF"},
        {"setting": "not_included", "value": "AC reactive-power balance, voltage dynamics, detailed exciter/governor/stabilizer integration, protection actions"},
    ]
    write_csv("simulation_run_metadata.csv", ["setting", "value"], metadata_rows)

    print("CSV-only simulation completed successfully")


if __name__ == "__main__":
    main()
