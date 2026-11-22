#!/usr/bin/env python3
"""Build a self-contained static and dynamic CSV package for ACTIVSg2000.

Static AC tables are extracted from Texas2k Series24 Case 1, which the official
dataset describes as having the original ACTIVSg2000 power flow. Existing
normalized legacy dynamic CSVs are copied without modification and explicitly
version-labeled in package metadata.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import shutil
import zipfile
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "Texas2k_series24_cases_with_dynamics.zip"
MEMBER = (
    "Texas2k_series24_case1_2016summerpeak/"
    "Texas2k_series24_case1_2016summerPeak.m"
)
RAW_MEMBER = (
    "Texas2k_series24_case1_2016summerpeak/"
    "Texas2k_series24_case1_2016summerPeak.RAW"
)
PACKAGE = ROOT / "complete_csv_package"
STATIC = PACKAGE / "static"
DYNAMIC = PACKAGE / "dynamic"
METADATA = PACKAGE / "metadata"
TOOLS = PACKAGE / "tools"


def parse_matrix(text: str, key: str) -> list[list[float]]:
    match = re.search(r"mpc\." + re.escape(key) + r"\s*=\s*\[(.*?)\];", text, re.S)
    if not match:
        raise ValueError(f"Missing mpc.{key}")
    rows = []
    for raw in match.group(1).splitlines():
        line = raw.split("%", 1)[0].strip().rstrip(";")
        if line:
            rows.append([float(value) for value in line.split()])
    return rows


def parse_cells(text: str, key: str) -> list[str]:
    match = re.search(r"mpc\." + re.escape(key) + r"\s*=\s*\{(.*?)\};", text, re.S)
    return re.findall(r"'([^']*)'", match.group(1)) if match else []


def parse_raw_generators(text: str) -> dict[tuple[int, str], list[str]]:
    """Extract the complete PSS/E generator records from the PowerWorld RAW."""
    lines = text.splitlines()
    start = next(
        index + 1
        for index, line in enumerate(lines)
        if "BEGIN GENERATOR DATA" in line.upper()
    )
    output = {}
    for line in lines[start:]:
        if "END OF GENERATOR DATA" in line.upper():
            break
        if not line.strip() or line.lstrip().startswith("@"):
            continue
        values = next(csv.reader(io.StringIO(line), skipinitialspace=True))
        if len(values) < 28:
            raise ValueError(f"RAW generator record has {len(values)} fields: {line}")
        bus = int(values[0])
        unit = values[1].strip().strip("'").strip()
        output[(bus, unit)] = [value.strip() for value in values]
    return output


def clean_number(value: float):
    return int(value) if float(value).is_integer() else value


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {path.relative_to(ROOT)}: {len(rows)} rows")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    for directory in (STATIC, DYNAMIC, METADATA, TOOLS):
        directory.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(ARCHIVE) as archive:
        text = archive.read(MEMBER).decode("latin1")
        raw_text = archive.read(RAW_MEMBER).decode("latin1")

    bus = parse_matrix(text, "bus")
    gen = parse_matrix(text, "gen")
    gencost = parse_matrix(text, "gencost")
    branch = parse_matrix(text, "branch")
    bus_names = parse_cells(text, "bus_name")
    gen_types = parse_cells(text, "gentype")
    gen_fuels = parse_cells(text, "genfuel")
    raw_generators = parse_raw_generators(raw_text)

    if not (len(bus) == len(bus_names) and len(gen) == len(gencost) == len(gen_types) == len(gen_fuels)):
        raise ValueError("MATPOWER array and label counts do not align")

    cleaned_buses = read_csv(ROOT / "buses.csv")
    cleaned_generators = read_csv(ROOT / "generators.csv")
    cleaned_branches = read_csv(ROOT / "branches.csv")
    cleaned_bus_map = {int(row["bus_number"]): row for row in cleaned_buses}
    cleaned_gen_map = {
        (int(row["bus_number"]), str(row["unit_number"]).removesuffix(".0")): row
        for row in cleaned_generators
    }

    bus_rows = []
    load_rows = []
    shunt_rows = []
    bus_type_names = {1: "pq", 2: "pv", 3: "reference", 4: "isolated"}
    for index, values in enumerate(bus):
        number = int(values[0])
        legacy = cleaned_bus_map.get(number, {})
        row = {
            "bus_number": number,
            "bus_name": bus_names[index].strip(),
            "bus_type": int(values[1]),
            "bus_type_name": bus_type_names.get(int(values[1]), "unknown"),
            "real_load_mw": values[2],
            "reactive_load_mvar": values[3],
            "shunt_conductance_mw_at_1pu": values[4],
            "shunt_susceptance_mvar_at_1pu": values[5],
            "area_id": int(values[6]),
            "voltage_magnitude_pu": values[7],
            "voltage_angle_deg": values[8],
            "base_voltage_kv": values[9],
            "zone_id": int(values[10]),
            "maximum_voltage_pu": values[11],
            "minimum_voltage_pu": values[12],
            "lmp_real_power": values[13],
            "lmp_reactive_power": values[14],
            "upper_voltage_shadow_price": values[15],
            "lower_voltage_shadow_price": values[16],
            "substation_id": legacy.get("substation_id", ""),
            "area_name": legacy.get("area", ""),
            "zone_name": legacy.get("zone", ""),
            "latitude": legacy.get("latitude", ""),
            "longitude": legacy.get("longitude", ""),
        }
        bus_rows.append(row)
        if abs(values[2]) > 1e-12 or abs(values[3]) > 1e-12:
            load_rows.append(
                {
                    "load_id": len(load_rows),
                    "bus_number": number,
                    "unit_number": 1,
                    "in_service": True,
                    "real_power_mw": values[2],
                    "reactive_power_mvar": values[3],
                    "constant_power_fraction": 1.0,
                    "constant_current_fraction": 0.0,
                    "constant_impedance_fraction": 0.0,
                }
            )
        if abs(values[4]) > 1e-12 or abs(values[5]) > 1e-12:
            shunt_rows.append(
                {
                    "shunt_id": len(shunt_rows),
                    "bus_number": number,
                    "unit_number": 1,
                    "in_service": True,
                    "conductance_mw_at_1pu": values[4],
                    "susceptance_mvar_at_1pu": values[5],
                }
            )

    gen_rows = []
    gen_units = Counter()
    for index, (values, cost) in enumerate(zip(gen, gencost)):
        bus_number = int(values[0])
        gen_units[bus_number] += 1
        unit = str(gen_units[bus_number])
        legacy = cleaned_gen_map.get((bus_number, unit), {})
        raw = raw_generators.get((bus_number, unit))
        if raw is None:
            raise ValueError(f"Missing RAW generator record for {(bus_number, unit)}")
        if int(cost[0]) != 2 or int(cost[3]) != 4:
            raise ValueError(f"Unsupported cost format for generator {index}")
        gen_rows.append(
            {
                "generator_id": index,
                "bus_number": bus_number,
                "unit_number": unit,
                "fuel": gen_fuels[index].strip().lower(),
                "generator_type": gen_types[index].strip(),
                "in_service": bool(int(values[7])),
                "real_power_output_mw": values[1],
                "reactive_power_output_mvar": values[2],
                "maximum_reactive_power_mvar": values[3],
                "minimum_reactive_power_mvar": values[4],
                "voltage_setpoint_pu": values[5],
                "machine_mva_base": values[6],
                "maximum_real_power_mw": values[8],
                "minimum_real_power_mw": values[9],
                "lower_real_power_breakpoint_mw": values[10],
                "upper_real_power_breakpoint_mw": values[11],
                "minimum_reactive_power_at_lower_breakpoint_mvar": values[12],
                "maximum_reactive_power_at_lower_breakpoint_mvar": values[13],
                "minimum_reactive_power_at_upper_breakpoint_mvar": values[14],
                "maximum_reactive_power_at_upper_breakpoint_mvar": values[15],
                "agc_ramp_rate_mw_per_min": values[16],
                "ten_minute_ramp_mw": values[17],
                "thirty_minute_ramp_mw": values[18],
                "reactive_ramp_mvar_per_min": values[19],
                "area_participation_factor": values[20],
                "regulated_bus_number": int(raw[7]),
                "source_resistance_pu": float(raw[9]),
                "source_reactance_pu": float(raw[10]),
                "step_up_transformer_resistance_pu": float(raw[11]),
                "step_up_transformer_reactance_pu": float(raw[12]),
                "step_up_transformer_tap_ratio": float(raw[13]),
                "raw_ramp_percentage": float(raw[15]),
                "owner_1": int(raw[18]),
                "owner_1_fraction": float(raw[19]),
                "owner_2": int(raw[20]),
                "owner_2_fraction": float(raw[21]),
                "owner_3": int(raw[22]),
                "owner_3_fraction": float(raw[23]),
                "owner_4": int(raw[24]),
                "owner_4_fraction": float(raw[25]),
                "wind_control_mode": int(raw[26]),
                "wind_power_factor": float(raw[27]),
                "upper_real_power_shadow_price": values[21],
                "lower_real_power_shadow_price": values[22],
                "upper_reactive_power_shadow_price": values[23],
                "lower_reactive_power_shadow_price": values[24],
                "cost_model": "polynomial",
                "startup_cost": cost[1],
                "shutdown_cost": cost[2],
                "cost_cubic": cost[4],
                "cost_quadratic": cost[5],
                "cost_linear": cost[6],
                "cost_fixed": cost[7],
                "legacy_cleaned_generator_id": legacy.get("generator_id", ""),
            }
        )

    # Assign deterministic circuit numbers for parallel equipment. Existing
    # cleaned branch names remain available separately in the validation table.
    branch_rows = []
    circuit_counts = Counter()
    for index, values in enumerate(branch):
        fbus, tbus = int(values[0]), int(values[1])
        pair = (fbus, tbus)
        circuit_counts[pair] += 1
        tap = values[8]
        branch_rows.append(
            {
                "branch_id": index,
                "branch_name": f"{fbus}-{tbus} ckt {circuit_counts[pair]}",
                "from_bus_number": fbus,
                "to_bus_number": tbus,
                "circuit_number": circuit_counts[pair],
                "branch_type": "transformer" if abs(tap) > 1e-12 else "line",
                "resistance_pu": values[2],
                "reactance_pu": values[3],
                "charging_susceptance_pu": values[4],
                "continuous_rating_mva": values[5],
                "short_term_rating_mva": values[6],
                "emergency_rating_mva": values[7],
                "tap_ratio": tap,
                "phase_shift_deg": values[9],
                "in_service": bool(int(values[10])),
                "minimum_angle_difference_deg": values[11],
                "maximum_angle_difference_deg": values[12],
                "from_end_real_power_mw": values[13],
                "from_end_reactive_power_mvar": values[14],
                "to_end_real_power_mw": values[15],
                "to_end_reactive_power_mvar": values[16],
                "from_end_rating_shadow_price": values[17],
                "to_end_rating_shadow_price": values[18],
                "minimum_angle_shadow_price": values[19],
                "maximum_angle_shadow_price": values[20],
            }
        )

    area_rows = []
    area_names = {}
    zone_names = {}
    for row in cleaned_buses:
        area_names[int(row["area_id"])] = row["area"]
        zone_names[int(row["zone_id"])] = row["zone"]
    for area_id in sorted({int(values[6]) for values in bus}):
        area_rows.append({"area_id": area_id, "area_name": area_names.get(area_id, "")})
    zone_rows = []
    for zone_id in sorted({int(values[10]) for values in bus}):
        zone_rows.append({"zone_id": zone_id, "zone_name": zone_names.get(zone_id, "")})

    static_outputs = {
        "buses.csv": (bus_rows, list(bus_rows[0])),
        "generators.csv": (gen_rows, list(gen_rows[0])),
        "branches.csv": (branch_rows, list(branch_rows[0])),
        "loads.csv": (load_rows, list(load_rows[0])),
        "fixed_shunts.csv": (shunt_rows, list(shunt_rows[0])),
        "areas.csv": (area_rows, ["area_id", "area_name"]),
        "zones.csv": (zone_rows, ["zone_id", "zone_name"]),
    }
    for filename, (rows, fields) in static_outputs.items():
        write_csv(STATIC / filename, fields, rows)

    for filename in ("substations.csv", "interfaces.csv"):
        shutil.copy2(ROOT / filename, STATIC / filename)
        print(f"copied static/{filename}")

    dynamic_files = (
        "dynamic_models.csv",
        "dynamic_parameters.csv",
        "dynamic_auxiliary.csv",
        "dynamic_source_validation.csv",
    )
    for filename in dynamic_files:
        shutil.copy2(ROOT / filename, DYNAMIC / filename)
        print(f"copied dynamic/{filename}")

    for filename in (
        "convert_dynamics_to_csv.py",
        "run_csv_simulation.py",
        "build_complete_csv_package.py",
    ):
        shutil.copy2(ROOT / filename, TOOLS / filename)
        print(f"copied tools/{filename}")

    # Quantify differences rather than hiding the fact that the existing
    # cleaned snapshot and the Series24 Case 1 AC solution are not byte-equal.
    complete_bus_map = {row["bus_number"]: row for row in bus_rows}
    common_bus = sorted(set(cleaned_bus_map) & set(complete_bus_map))
    load_diffs = [
        abs(float(cleaned_bus_map[key]["load_snapshot_mw"]) - complete_bus_map[key]["real_load_mw"])
        for key in common_bus
    ]
    angle_diffs = [
        abs(float(cleaned_bus_map[key]["angle_snapshot_deg"]) - complete_bus_map[key]["voltage_angle_deg"])
        for key in common_bus
    ]
    compatibility_rows = [
        {"check": "bus_count_complete", "value": len(bus_rows), "status": "info", "notes": "Series24 Case 1 MATPOWER rows"},
        {"check": "bus_count_cleaned", "value": len(cleaned_buses), "status": "info", "notes": "Existing cleaned CSV rows"},
        {"check": "bus_key_coverage", "value": len(common_bus), "status": "pass" if len(common_bus) == len(bus_rows) else "fail", "notes": "Bus numbers common to both"},
        {"check": "maximum_real_load_difference_mw", "value": max(load_diffs), "status": "pass" if max(load_diffs) < 1e-9 else "review", "notes": "Existing cleaned versus complete source"},
        {"check": "maximum_voltage_angle_difference_deg", "value": max(angle_diffs), "status": "review" if max(angle_diffs) > 1e-6 else "pass", "notes": "Different solved-state snapshots; do not merge state variables"},
        {"check": "generator_count_complete", "value": len(gen_rows), "status": "info", "notes": "Includes online and offline units"},
        {"check": "generator_count_cleaned", "value": len(cleaned_generators), "status": "info", "notes": "Existing cleaned CSV rows"},
        {"check": "branch_count_complete", "value": len(branch_rows), "status": "info", "notes": "Includes out-of-service branches"},
        {"check": "branch_count_cleaned", "value": len(cleaned_branches), "status": "review", "notes": "Existing cleaned CSV excludes 14 branch records"},
        {"check": "dynamic_version", "value": "legacy ACTIVSg2000", "status": "review", "notes": "1,739 supplied model records; not the 2,223-model Series24 DYR"},
    ]
    write_csv(
        METADATA / "compatibility_report.csv",
        ["check", "value", "status", "notes"],
        compatibility_rows,
    )

    manifest_rows = []
    for path in sorted(PACKAGE.rglob("*.csv")):
        if path == METADATA / "manifest.csv":
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            rows = sum(1 for _ in handle) - 1
        relative = path.relative_to(PACKAGE).as_posix()
        source = (
            f"{ARCHIVE.name}:{MEMBER}"
            if relative.startswith("static/") and path.name not in {"substations.csv", "interfaces.csv"}
            else "workspace normalized source"
        )
        manifest_rows.append(
            {
                "relative_path": relative,
                "row_count": rows,
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
                "source": source,
            }
        )
    write_csv(
        METADATA / "manifest.csv",
        ["relative_path", "row_count", "size_bytes", "sha256", "source"],
        manifest_rows,
    )

    print(f"complete package created at {PACKAGE}")


if __name__ == "__main__":
    main()
