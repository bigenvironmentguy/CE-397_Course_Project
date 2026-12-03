"""Build a reference-hub PTDF view and screen line outages with LODFs.

The PTDF column answers one specific question: for a 1 MW injection at the
study bus and a 1 MW withdrawal at the reference hub, how much flow changes
on each branch?  LODFs then estimate the redistribution caused by opening one
line.  The highest-ranked non-islanding outages are intended to be validated
with the full DC-OPF, not treated as final contingency results by themselves.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu

from engine import _read


ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT / "Optimization.zip"
DEFAULT_BASELINE = ROOT / "verify_normal" / "branch_flows_24h.csv"
DEFAULT_OUTPUT = ROOT / "reference_hub_results"
DEFAULT_STUDY_BUS = 5385
DEFAULT_HOUR = 17


def network_matrices(source: Path, base_mva: float = 100.0) -> dict:
    """Read the simulation case and build its lossless DC matrices."""
    buses = _read(source, "buses")
    branches = _read(source, "branches")
    branches = branches.loc[branches["in_service"].astype(bool)].reset_index(drop=True)
    if buses["bus_number"].duplicated().any() or branches["branch_id"].duplicated().any():
        raise ValueError("Bus and branch IDs must be unique")

    bus_ids = buses["bus_number"].astype(int).to_numpy()
    bus_index = {bus_id: index for index, bus_id in enumerate(bus_ids)}
    try:
        from_index = np.array([bus_index[int(value)] for value in branches["from_bus_number"]])
        to_index = np.array([bus_index[int(value)] for value in branches["to_bus_number"]])
    except KeyError as exc:
        raise ValueError(f"Branch endpoint is not in buses.csv: {exc}") from exc

    reactance = branches["reactance_pu"].to_numpy(float)
    tap = branches["tap_ratio"].to_numpy(float).copy()
    tap[np.abs(tap) < 1e-12] = 1.0
    if np.any(np.abs(reactance) < 1e-12):
        raise ValueError("In-service branches must have nonzero reactance")
    susceptance_mw = base_mva / (reactance * tap)

    branch_count = len(branches)
    bus_count = len(buses)
    incidence = sparse.coo_matrix(
        (
            np.r_[np.ones(branch_count), -np.ones(branch_count)],
            (
                np.r_[np.arange(branch_count), np.arange(branch_count)],
                np.r_[from_index, to_index],
            ),
        ),
        shape=(branch_count, bus_count),
    ).tocsr()
    dc_flow = sparse.diags(susceptance_mw, format="csr") @ incidence
    bus_matrix = (incidence.T @ dc_flow).tocsc()
    component_count, component_labels = connected_components(
        (abs(incidence).T @ abs(incidence)).tocsr(), directed=False
    )

    reference_indices = []
    for component in range(component_count):
        members = np.flatnonzero(component_labels == component)
        slack = [index for index in members if int(buses.iloc[index]["bus_type"]) == 3]
        reference_indices.append(slack[0] if slack else int(members[0]))

    return {
        "buses": buses,
        "branches": branches,
        "bus_ids": bus_ids,
        "bus_index": bus_index,
        "from_index": from_index,
        "to_index": to_index,
        "susceptance_mw": susceptance_mw,
        "incidence": incidence,
        "dc_flow": dc_flow,
        "bus_matrix": bus_matrix,
        "component_count": component_count,
        "component_labels": component_labels,
        "reference_indices": reference_indices,
    }


def component_solver(network: dict, component: int) -> dict:
    """Factor one connected component after fixing its reference angle."""
    labels = network["component_labels"]
    members = np.flatnonzero(labels == component)
    reference = network["reference_indices"][component]
    nonreference = members[members != reference]
    reduced = network["bus_matrix"][nonreference][:, nonreference].tocsc()
    return {
        "members": members,
        "reference": reference,
        "nonreference": nonreference,
        "factor": splu(reduced),
    }


def solve_transfer(network: dict, solver: dict, source_index: int, sink_index: int) -> np.ndarray:
    """Return branch PTDFs for +1 MW at source and -1 MW at sink."""
    labels = network["component_labels"]
    if labels[source_index] != labels[sink_index]:
        raise ValueError("A transfer cannot cross disconnected islands")
    injection = np.zeros(len(network["buses"]))
    injection[source_index] = 1.0
    injection[sink_index] = -1.0
    angles = np.zeros(len(network["buses"]))
    angles[solver["nonreference"]] = solver["factor"].solve(injection[solver["nonreference"]])
    return np.asarray(network["dc_flow"] @ angles).ravel()


def load_baseline(network: dict, path: Path, hour: int) -> np.ndarray:
    """Align one solved hour's branch flows to the simulation branch order."""
    frame = pd.read_csv(path)
    required = {"hour", "branch_id", "flow_mw"}
    if missing := required.difference(frame.columns):
        raise ValueError(f"Baseline branch flow file is missing: {sorted(missing)}")
    frame = frame.loc[frame["hour"].eq(hour), ["branch_id", "flow_mw"]]
    if frame["branch_id"].duplicated().any():
        raise ValueError(f"Baseline has duplicate branch IDs at hour {hour}")
    aligned = network["branches"][["branch_id"]].merge(
        frame, on="branch_id", how="left", validate="one_to_one"
    )
    if aligned["flow_mw"].isna().any():
        missing_ids = aligned.loc[aligned["flow_mw"].isna(), "branch_id"].tolist()
        raise ValueError(f"Baseline is missing branch IDs: {missing_ids[:10]}")
    return aligned["flow_mw"].to_numpy(float)


def screen_outages(
    network: dict,
    baseline_flow: np.ndarray,
    candidate_indices: np.ndarray,
    chunk_size: int = 128,
    islanding_tolerance: float = 1e-8,
) -> pd.DataFrame:
    """Screen candidate outages and return LODF severity metrics."""
    if network["component_count"] != 1:
        raise ValueError("Current outage screen expects one connected simulation island")
    solver = component_solver(network, 0)
    branch_count = len(network["branches"])
    bus_count = len(network["buses"])
    rating = network["branches"]["continuous_rating_mva"].to_numpy(float)
    if np.any(rating <= 0):
        raise ValueError("All screened branches need positive continuous ratings")
    baseline_loading = 100.0 * np.abs(baseline_flow) / rating
    rows = []

    for start in range(0, len(candidate_indices), chunk_size):
        candidates = candidate_indices[start : start + chunk_size]
        rhs = np.zeros((bus_count, len(candidates)))
        rhs[network["from_index"][candidates], np.arange(len(candidates))] = 1.0
        rhs[network["to_index"][candidates], np.arange(len(candidates))] = -1.0
        angles = np.zeros((bus_count, len(candidates)))
        angles[solver["nonreference"], :] = solver["factor"].solve(rhs[solver["nonreference"], :])
        transfer_ptdf = np.asarray(network["dc_flow"] @ angles)

        for column, branch_index in enumerate(candidates):
            self_ptdf = float(transfer_ptdf[branch_index, column])
            denominator = 1.0 - self_ptdf
            is_islanding = abs(denominator) <= islanding_tolerance
            row = {
                "branch_index": int(branch_index),
                "self_ptdf": self_ptdf,
                "lodf_denominator": denominator,
                "islanding": bool(is_islanding),
            }
            if is_islanding:
                row.update(
                    predicted_max_loading_pct=np.nan,
                    max_loading_increase_pct=np.nan,
                    overloaded_branch_count=np.nan,
                    predicted_total_overload_mw=np.nan,
                    worst_monitored_branch_index=np.nan,
                )
            else:
                lodf = transfer_ptdf[:, column] / denominator
                lodf[branch_index] = -1.0
                post_flow = baseline_flow + lodf * baseline_flow[branch_index]
                loading = 100.0 * np.abs(post_flow) / rating
                overload_mw = np.maximum(np.abs(post_flow) - rating, 0.0)
                worst = int(np.argmax(loading))
                row.update(
                    predicted_max_loading_pct=float(loading[worst]),
                    max_loading_increase_pct=float(np.max(loading - baseline_loading)),
                    overloaded_branch_count=int(np.count_nonzero(overload_mw > 1e-6)),
                    predicted_total_overload_mw=float(overload_mw.sum()),
                    worst_monitored_branch_index=worst,
                )
            rows.append(row)

    result = pd.DataFrame(rows)
    non_islanding = result.loc[~result["islanding"]].sort_values(
        [
            "overloaded_branch_count",
            "predicted_total_overload_mw",
            "predicted_max_loading_pct",
            "max_loading_increase_pct",
        ],
        ascending=False,
        kind="stable",
    )
    result["screen_rank"] = pd.Series(pd.NA, index=result.index, dtype="Int64")
    result.loc[non_islanding.index, "screen_rank"] = np.arange(1, len(non_islanding) + 1)
    return result.sort_values(["islanding", "screen_rank"], ascending=[False, True], na_position="last")


def direct_outage_check(network: dict, baseline_flow: np.ndarray, screen_row: pd.Series) -> float:
    """Compare one LODF prediction with a direct fixed-injection DC solve."""
    outage = int(screen_row["branch_index"])
    keep = np.arange(len(network["branches"])) != outage
    incidence = network["incidence"][keep]
    susceptance = network["susceptance_mw"][keep]
    phase_shift = np.deg2rad(network["branches"].loc[keep, "phase_shift_deg"].to_numpy(float))
    dc_flow = sparse.diags(susceptance, format="csr") @ incidence
    offset = -susceptance * phase_shift
    bus_matrix = (incidence.T @ dc_flow).tocsc()
    nonreference = component_solver(network, 0)["nonreference"]
    injection = np.asarray(network["incidence"].T @ baseline_flow).ravel()
    rhs = injection - np.asarray(incidence.T @ offset).ravel()
    angle = np.zeros(len(network["buses"]))
    angle[nonreference] = splu(bus_matrix[nonreference][:, nonreference].tocsc()).solve(rhs[nonreference])
    direct = np.asarray(dc_flow @ angle).ravel() + offset

    transfer = solve_transfer(
        network,
        component_solver(network, 0),
        network["from_index"][outage],
        network["to_index"][outage],
    )
    lodf = transfer / (1.0 - transfer[outage])
    lodf[outage] = -1.0
    predicted = baseline_flow + lodf * baseline_flow[outage]
    return float(np.max(np.abs(predicted[keep] - direct)))


def build_outputs(
    source: Path,
    baseline_path: Path,
    output_dir: Path,
    study_bus: int,
    hour: int,
) -> dict:
    """Compute shift factors, rank outages, validate, and write map-ready files."""
    network = network_matrices(source)
    buses = network["buses"]
    branches = network["branches"].copy()
    if study_bus not in network["bus_index"]:
        raise ValueError(f"Study bus {study_bus} is not in the simulation case")
    if network["component_count"] != 1:
        raise ValueError("Expected the intact case to contain one connected component")

    reference_index = network["reference_indices"][0]
    reference_bus = int(network["bus_ids"][reference_index])
    study_index = network["bus_index"][study_bus]
    solver = component_solver(network, 0)
    transfer_ptdf = solve_transfer(network, solver, study_index, reference_index)
    injection = np.zeros(len(buses))
    injection[study_index] = 1.0
    injection[reference_index] = -1.0
    balance_error = float(np.max(np.abs(np.asarray(network["incidence"].T @ transfer_ptdf).ravel() - injection)))
    if balance_error > 1e-8:
        raise RuntimeError(f"PTDF validation failed: {balance_error:.3g} MW")

    baseline_flow = load_baseline(network, baseline_path, hour)
    line_candidates = np.flatnonzero(branches["branch_type"].astype(str).str.lower().eq("line"))
    screening = screen_outages(network, baseline_flow, line_candidates)
    screening = screening.merge(
        branches.reset_index(names="branch_index")[
            ["branch_index", "branch_id", "branch_name", "from_bus_number", "to_bus_number"]
        ],
        on="branch_index",
        validate="one_to_one",
    )
    worst_lookup = branches.reset_index(names="worst_monitored_branch_index")[
        ["worst_monitored_branch_index", "branch_id", "branch_name"]
    ].rename(
        columns={"branch_id": "worst_monitored_branch_id", "branch_name": "worst_monitored_branch_name"}
    )
    screening = screening.merge(worst_lookup, on="worst_monitored_branch_index", how="left")

    ranked = screening.loc[~screening["islanding"]].sort_values("screen_rank")
    validation_row = ranked.iloc[0]
    outage_validation_error = direct_outage_check(network, baseline_flow, validation_row)
    if outage_validation_error > 1e-5:
        raise RuntimeError(f"LODF validation failed: {outage_validation_error:.3g} MW")

    branch_output = branches[
        [
            "branch_id",
            "branch_name",
            "from_bus_number",
            "to_bus_number",
            "circuit_number",
            "branch_type",
            "resistance_pu",
            "reactance_pu",
            "tap_ratio",
            "continuous_rating_mva",
            "in_service",
        ]
    ].copy()
    branch_output = branch_output.rename(columns={"continuous_rating_mva": "rating_mw"})
    branch_output["baseline_hour"] = hour
    branch_output["baseline_flow_mw"] = baseline_flow
    branch_output["baseline_loading_pct"] = 100.0 * np.abs(baseline_flow) / branch_output["rating_mw"]
    branch_output["ptdf"] = transfer_ptdf
    branch_output["abs_ptdf"] = np.abs(transfer_ptdf)
    branch_output = branch_output.merge(
        screening[
            [
                "branch_id",
                "screen_rank",
                "islanding",
                "predicted_max_loading_pct",
                "max_loading_increase_pct",
                "overloaded_branch_count",
                "predicted_total_overload_mw",
                "worst_monitored_branch_id",
                "worst_monitored_branch_name",
            ]
        ],
        on="branch_id",
        how="left",
        validate="one_to_one",
    )

    reference = buses.iloc[reference_index]
    study = buses.iloc[study_index]
    metadata = {
        "case_source": str(source),
        "baseline_branch_flows": str(baseline_path),
        "baseline_hour": hour,
        "model": "lossless DC shift factors on the intact optimization topology",
        "reference_hub": {
            "bus_number": reference_bus,
            "bus_name": str(reference["bus_name"]),
            "base_voltage_kv": float(reference["base_voltage_kv"]),
            "area": str(reference["area_name"]),
            "selection": "BUS_TYPE 3 from the simulation CSV package",
        },
        "study_injection": {
            "bus_number": int(study_bus),
            "bus_name": str(study["bus_name"]),
            "base_voltage_kv": float(study["base_voltage_kv"]),
            "area": str(study["area_name"]),
        },
        "transfer_definition": f"+1 MW at bus {study_bus}; -1 MW at reference hub {reference_bus}",
        "ptdf_balance_error_mw": balance_error,
        "lodf_direct_validation_branch_id": int(validation_row["branch_id"]),
        "lodf_direct_validation_max_error_mw": outage_validation_error,
        "active_branch_count": len(branches),
        "screened_line_count": len(line_candidates),
        "islanding_line_count": int(screening["islanding"].sum()),
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    branch_output.to_csv(output_dir / "line_shift_factors.csv", index=False)
    screening.drop(columns=["branch_index", "worst_monitored_branch_index"]).sort_values(
        ["islanding", "screen_rank"], ascending=[False, True], na_position="last"
    ).to_csv(output_dir / "outage_ranking.csv", index=False)
    (output_dir / "reference_hub.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return {"metadata": metadata, "branches": branch_output, "ranking": screening}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--study-bus", type=int, default=DEFAULT_STUDY_BUS)
    parser.add_argument("--hour", type=int, default=DEFAULT_HOUR)
    args = parser.parse_args()
    if args.hour not in range(1, 25):
        raise ValueError("Hour must be between 1 and 24")
    result = build_outputs(args.source, args.baseline, args.output_dir, args.study_bus, args.hour)
    print(json.dumps(result["metadata"], indent=2))
    print("\nTop 10 non-islanding line outages")
    columns = [
        "screen_rank",
        "branch_id",
        "branch_name",
        "predicted_max_loading_pct",
        "max_loading_increase_pct",
        "overloaded_branch_count",
        "predicted_total_overload_mw",
    ]
    print(result["ranking"].loc[~result["ranking"]["islanding"]].nsmallest(10, "screen_rank")[columns].to_string(index=False))


if __name__ == "__main__":
    main()
