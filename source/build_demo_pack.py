"""
Build a compact demo pack that joins 24h OPF results onto the map.

Reads existing scenario CSVs under ERCOT-24h-Optimization/ and output/grid_map.json,
then writes output/demo_pack.json used by the interactive map (hour slider + contingencies).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPT = ROOT / "ERCOT-24h-Optimization"
MAP_JSON = ROOT / "output" / "grid_map.json"
OUT_JSON = ROOT / "output" / "demo_pack.json"

# Precomputed runs already in the repo. Add more folders here as new sims land.
SCENARIOS = [
    {
        "id": "normal",
        "label": "Baseline (normal)",
        "folder": OPT / "verify_normal",
        "kind": "baseline",
        "outage_branch_id": None,
    },
    {
        "id": "n1_gen_379",
        "label": "N-1 generator outage (WADSWORTH 4)",
        "folder": OPT / "verify_n1",
        "kind": "generator_outage",
        "outage_branch_id": None,
    },
    {
        "id": "line_outage_2768",
        "label": "Line outage 2768",
        "folder": OPT / "line_contingency_results" / "line_outage_2768",
        "kind": "line_outage",
        "outage_branch_id": 2768,
    },
    {
        "id": "dc_profile_150",
        "label": "Data center 150 MW (profile)",
        "folder": OPT / "data_center_results" / "profile_150",
        "kind": "data_center",
        "outage_branch_id": None,
    },
    {
        "id": "dc_profile_300",
        "label": "Data center 300 MW (profile)",
        "folder": OPT / "data_center_results" / "profile_300",
        "kind": "data_center",
        "outage_branch_id": None,
    },
    {
        "id": "dc_profile_150_n1",
        "label": "Data center 150 MW + N-1",
        "folder": OPT / "data_center_results" / "profile_150_n1",
        "kind": "data_center",
        "outage_branch_id": None,
    },
    {
        "id": "dc_peak_pickup_150",
        "label": "Data center 150 MW (peak pickup)",
        "folder": OPT / "data_center_results" / "peak_pickup_150",
        "kind": "data_center",
        "outage_branch_id": None,
    },
]


def read_csv_dicts(path: Path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def round_or_none(value, digits=2):
    if value is None or value == "":
        return None
    return round(float(value), digits)


def build_lookups(map_data):
    """Map branch_id → corridor index, bus_number → substation index."""
    branch_to_corridor = {}
    for corridor_index, corridor in enumerate(map_data["corridors"]):
        for circuit in corridor["circuits"]:
            branch_to_corridor[int(circuit["branch_id"])] = corridor_index

    bus_to_substation = {}
    for substation_index, substation in enumerate(map_data["substations"]):
        for bus in substation.get("buses", []):
            bus_to_substation[int(bus["bus_number"])] = substation_index

    return branch_to_corridor, bus_to_substation


def pack_scenario(scenario, branch_to_corridor, bus_to_substation, corridor_count, substation_count):
    folder = scenario["folder"]
    flows_path = folder / "branch_flows_24h.csv"
    lmps_path = folder / "bus_lmps_24h.csv"
    hourly_path = folder / "hourly_summary.csv"
    summary_path = folder / "summary.csv"

    if not flows_path.exists() or not lmps_path.exists() or not hourly_path.exists():
        raise FileNotFoundError(f"Missing results in {folder}")

    # corridor_loading[hour0][corridor_index] = max |loading_pct| among in-service circuits
    corridor_loading = [[None] * corridor_count for _ in range(24)]
    corridor_flow = [[None] * corridor_count for _ in range(24)]

    for row in read_csv_dicts(flows_path):
        if row.get("in_service", "True") not in ("True", "true", "1"):
            continue
        hour = int(float(row["hour"])) - 1
        branch_id = int(float(row["branch_id"]))
        corridor_index = branch_to_corridor.get(branch_id)
        if corridor_index is None or hour < 0 or hour > 23:
            continue
        loading = abs(float(row["loading_pct"]))
        flow = float(row["flow_mw"])
        previous = corridor_loading[hour][corridor_index]
        if previous is None or loading > previous:
            corridor_loading[hour][corridor_index] = round(loading, 2)
            corridor_flow[hour][corridor_index] = round(flow, 2)

    # substation_lmp[hour0][substation_index] = mean LMP of buses at that substation
    lmp_sums = [[0.0] * substation_count for _ in range(24)]
    lmp_counts = [[0] * substation_count for _ in range(24)]
    for row in read_csv_dicts(lmps_path):
        hour = int(float(row["hour"])) - 1
        bus_number = int(float(row["bus_number"]))
        substation_index = bus_to_substation.get(bus_number)
        if substation_index is None or hour < 0 or hour > 23:
            continue
        lmp_sums[hour][substation_index] += float(row["lmp_usd_per_mwh"])
        lmp_counts[hour][substation_index] += 1

    substation_lmp = []
    for hour in range(24):
        hour_values = []
        for substation_index in range(substation_count):
            count = lmp_counts[hour][substation_index]
            if count == 0:
                hour_values.append(None)
            else:
                hour_values.append(round(lmp_sums[hour][substation_index] / count, 2))
        substation_lmp.append(hour_values)

    hourly = []
    for row in read_csv_dicts(hourly_path):
        hourly.append({
            "hour": int(float(row["hour"])),
            "total_load_mw": round_or_none(row.get("total_load_mw")),
            "production_cost_usd": round_or_none(row.get("production_cost_usd"), 0),
            "load_weighted_lmp": round_or_none(row.get("load_weighted_lmp_usd_per_mwh")),
            "wind_curtailed_mw": round_or_none(row.get("wind_curtailed_mw")),
            "solar_curtailed_mw": round_or_none(row.get("solar_curtailed_mw")),
            "binding_branches": int(float(row["binding_branches"])) if row.get("binding_branches") else 0,
        })

    daily = None
    if summary_path.exists():
        summary_rows = read_csv_dicts(summary_path)
        if summary_rows:
            daily = {}
            for key, value in summary_rows[0].items():
                try:
                    daily[key] = round_or_none(value, 2)
                except (TypeError, ValueError):
                    daily[key] = value

    return {
        "id": scenario["id"],
        "label": scenario["label"],
        "kind": scenario["kind"],
        "outage_branch_id": scenario["outage_branch_id"],
        "status": "optimal",
        "hourly": hourly,
        "daily": daily,
        "corridor_loading_pct": corridor_loading,
        "corridor_flow_mw": corridor_flow,
        "substation_lmp": substation_lmp,
    }


def read_failed_contingencies():
    path = OPT / "line_contingency_results" / "contingency_comparison.csv"
    if not path.exists():
        return []
    failed = []
    for row in read_csv_dicts(path):
        if row.get("status") == "failed":
            failed.append({
                "id": f"line_outage_{row['branch_id']}",
                "label": f"Line outage {row['branch_id']} ({row.get('branch_name', '')})".strip(),
                "kind": "line_outage",
                "outage_branch_id": int(float(row["branch_id"])),
                "status": "failed",
                "error": row.get("error") or "OPF infeasible",
                "predicted_max_loading_pct": round_or_none(row.get("predicted_max_loading_pct")),
            })
    return failed


def main():
    if not MAP_JSON.exists():
        raise SystemExit(f"Missing {MAP_JSON}. Run: python source/grid_map.py")

    map_data = json.loads(MAP_JSON.read_text())
    branch_to_corridor, bus_to_substation = build_lookups(map_data)
    corridor_count = len(map_data["corridors"])
    substation_count = len(map_data["substations"])

    scenarios = []
    for scenario in SCENARIOS:
        print(f"packing {scenario['id']} ...")
        scenarios.append(
            pack_scenario(scenario, branch_to_corridor, bus_to_substation, corridor_count, substation_count)
        )

    failed = read_failed_contingencies()
    # Avoid duplicating scenarios that already have full results
    have_ids = {item["id"] for item in scenarios}
    failed = [item for item in failed if item["id"] not in have_ids]

    pack = {
        "version": 1,
        "hours": list(range(1, 25)),
        "default_scenario_id": "normal",
        "default_hour": 17,
        "corridor_count": corridor_count,
        "substation_count": substation_count,
        "scenarios": scenarios,
        "unavailable_scenarios": failed,
        "notes": (
            "Interactive demo pack: pick a scenario and hour to color lines by loading "
            "and substations by LMP. Built from precomputed 24h DC-OPF CSVs."
        ),
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    data_text = json.dumps(pack, separators=(",", ":"))
    OUT_JSON.write_text(data_text)
    size_mb = OUT_JSON.stat().st_size / 1_000_000
    print(f"wrote {OUT_JSON} ({size_mb:.1f} MB, {len(scenarios)} runnable + {len(failed)} infeasible)")

    # Embed into the finished single-file map when present.
    html_path = ROOT / "output" / "grid_map.html"
    marker = '<script id="demo-data" type="application/json">null</script>'
    if html_path.exists():
        page = html_path.read_text()
        if marker not in page:
            # Older builds: insert the tag before </body>
            page = page.replace(
                "</body>",
                marker + "\n</body>",
                1,
            )
        safe = data_text.replace("</", "<\\/")
        tag = '<script id="demo-data" type="application/json">' + safe + "</script>"
        html_path.write_text(page.replace(marker, tag, 1))
        print(f"updated {html_path} with inlined demo pack")
    else:
        print(f"note: {html_path} missing; open via npm run dev after this pack exists")


if __name__ == "__main__":
    main()
