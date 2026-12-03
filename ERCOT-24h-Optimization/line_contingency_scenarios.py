"""Validate the highest-ranked LODF line outages with separate 24-hour DC-OPFs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from optimizer import solve_24h


ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT / "Optimization.zip"
DEFAULT_RANKING = ROOT / "reference_hub_results" / "outage_ranking.csv"
DEFAULT_OUTPUT = ROOT / "line_contingency_results"
DEFAULT_BASELINE_SUMMARY = ROOT / "verify_normal" / "summary.csv"


def selected_outages(ranking_path: Path, count: int) -> pd.DataFrame:
    """Select the top non-islanding outages from the saved LODF screen."""
    ranking = pd.read_csv(ranking_path)
    required = {"screen_rank", "branch_id", "branch_name", "islanding"}
    if missing := required.difference(ranking.columns):
        raise ValueError(f"Outage ranking is missing: {sorted(missing)}")
    candidates = ranking.loc[~ranking["islanding"].astype(bool)].sort_values("screen_rank")
    if len(candidates) < count:
        raise ValueError(f"Requested {count} outages but only {len(candidates)} are available")
    return candidates.head(count).copy()


def run_contingencies(
    source: Path,
    ranking_path: Path,
    output_root: Path,
    count: int,
    solver_path: str | None = None,
) -> pd.DataFrame:
    """Run each outage independently and save one comparison table."""
    choices = selected_outages(ranking_path, count)
    baseline = pd.read_csv(DEFAULT_BASELINE_SUMMARY).iloc[0]
    baseline_cost = float(baseline["daily_cost_usd"])
    output_root.mkdir(parents=True, exist_ok=True)
    rows = []

    for choice in choices.itertuples(index=False):
        branch_id = int(choice.branch_id)
        scenario = f"line_outage_{branch_id}"
        output_dir = output_root / scenario
        print(f"Running rank {int(choice.screen_rank)}: {choice.branch_name} (ID {branch_id})", flush=True)
        try:
            result = solve_24h(
                source=source,
                output_dir=output_dir,
                scenario=scenario,
                branch_outages=[branch_id],
                solver_path=solver_path,
            )
            summary = result["summary"].iloc[0]
            rows.append(
                {
                    "screen_rank": int(choice.screen_rank),
                    "branch_id": branch_id,
                    "branch_name": choice.branch_name,
                    "status": "optimal",
                    "daily_cost_usd": float(summary["daily_cost_usd"]),
                    "daily_cost_change_usd": float(summary["daily_cost_usd"]) - baseline_cost,
                    "daily_cost_change_pct": 100.0 * (float(summary["daily_cost_usd"]) / baseline_cost - 1.0),
                    "predicted_max_loading_pct": float(choice.predicted_max_loading_pct),
                    "predicted_total_overload_mw": float(choice.predicted_total_overload_mw),
                    "error": "",
                }
            )
        except Exception as exc:
            rows.append(
                {
                    "screen_rank": int(choice.screen_rank),
                    "branch_id": branch_id,
                    "branch_name": choice.branch_name,
                    "status": "failed",
                    "daily_cost_usd": None,
                    "daily_cost_change_usd": None,
                    "daily_cost_change_pct": None,
                    "predicted_max_loading_pct": float(choice.predicted_max_loading_pct),
                    "predicted_total_overload_mw": float(choice.predicted_total_overload_mw),
                    "error": str(exc),
                }
            )
            print(f"Scenario {scenario} failed: {exc}", flush=True)

    comparison = pd.DataFrame(rows)
    comparison.to_csv(output_root / "contingency_comparison.csv", index=False)
    (output_root / "run_metadata.json").write_text(
        json.dumps(
            {
                "source": str(source),
                "ranking": str(ranking_path),
                "baseline_summary": str(DEFAULT_BASELINE_SUMMARY),
                "selection": "top non-islanding LODF screen ranks",
                "outages_run": [int(value) for value in choices["branch_id"]],
                "interpretation": "Each outage is a separate 24-hour hourly DC-OPF compared with the same normal baseline.",
            },
            indent=2,
        )
        + "\n"
    )
    return comparison


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--ranking", type=Path, default=DEFAULT_RANKING)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--solver-path")
    args = parser.parse_args()
    if args.count < 1:
        raise ValueError("Count must be at least one")
    comparison = run_contingencies(
        args.source, args.ranking, args.output_root, args.count, args.solver_path
    )
    print("\nContingency comparison")
    print(comparison.to_string(index=False))


if __name__ == "__main__":
    main()
