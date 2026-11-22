#!/usr/bin/env python3
"""Reconstruct native ANDES inputs exclusively from the complete CSV package.

The static CSV tables are written as a MATPOWER v2 case. The normalized DYR
parameter rows are reassembled in their original record order. No dynamic
model is filtered, substituted, or silently modified.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1]
STATIC = PACKAGE / "static"
DYNAMIC = PACKAGE / "dynamic"
OUTPUT = PACKAGE / "andes" / "input"
BASE_MVA = 100.0


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def as_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "active"}


def number(value: str) -> str:
    """Return a finite MATLAB-compatible numeric literal."""
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"Non-finite numeric value: {value!r}")
    if parsed == 0:
        return "0"
    if parsed.is_integer() and abs(parsed) < 1e15:
        return str(int(parsed))
    return format(parsed, ".15g")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_matrix(handle, name: str, rows: list[list[str]]) -> None:
    handle.write(f"mpc.{name} = [\n")
    for row in rows:
        handle.write("    " + " ".join(row) + ";\n")
    handle.write("];\n\n")


def build_matpower() -> tuple[Path, dict[str, int], list[dict[str, str]], list[dict[str, str]]]:
    buses = read_csv(STATIC / "buses.csv")
    generators = read_csv(STATIC / "generators.csv")
    branches = read_csv(STATIC / "branches.csv")

    bus_rows = [
        [
            number(row["bus_number"]),
            number(row["bus_type"]),
            number(row["real_load_mw"]),
            number(row["reactive_load_mvar"]),
            number(row["shunt_conductance_mw_at_1pu"]),
            number(row["shunt_susceptance_mvar_at_1pu"]),
            number(row["area_id"]),
            number(row["voltage_magnitude_pu"]),
            number(row["voltage_angle_deg"]),
            number(row["base_voltage_kv"]),
            number(row["zone_id"]),
            number(row["maximum_voltage_pu"]),
            number(row["minimum_voltage_pu"]),
        ]
        for row in buses
    ]

    generator_fields = [
        "bus_number",
        "real_power_output_mw",
        "reactive_power_output_mvar",
        "maximum_reactive_power_mvar",
        "minimum_reactive_power_mvar",
        "voltage_setpoint_pu",
        "machine_mva_base",
        "in_service",
        "maximum_real_power_mw",
        "minimum_real_power_mw",
        "lower_real_power_breakpoint_mw",
        "upper_real_power_breakpoint_mw",
        "minimum_reactive_power_at_lower_breakpoint_mvar",
        "maximum_reactive_power_at_lower_breakpoint_mvar",
        "minimum_reactive_power_at_upper_breakpoint_mvar",
        "maximum_reactive_power_at_upper_breakpoint_mvar",
        "agc_ramp_rate_mw_per_min",
        "ten_minute_ramp_mw",
        "thirty_minute_ramp_mw",
        "reactive_ramp_mvar_per_min",
        "area_participation_factor",
    ]
    gen_rows = []
    for row in generators:
        values = []
        for field in generator_fields:
            if field == "in_service":
                values.append("1" if as_bool(row[field]) else "0")
            else:
                values.append(number(row[field]))
        gen_rows.append(values)

    branch_fields = [
        "from_bus_number",
        "to_bus_number",
        "resistance_pu",
        "reactance_pu",
        "charging_susceptance_pu",
        "continuous_rating_mva",
        "short_term_rating_mva",
        "emergency_rating_mva",
        "tap_ratio",
        "phase_shift_deg",
        "in_service",
        "minimum_angle_difference_deg",
        "maximum_angle_difference_deg",
    ]
    branch_rows = []
    for row in branches:
        values = []
        for field in branch_fields:
            if field == "in_service":
                values.append("1" if as_bool(row[field]) else "0")
            else:
                values.append(number(row[field]))
        branch_rows.append(values)

    gencost_rows = []
    for row in generators:
        if row["cost_model"].strip().lower() != "polynomial":
            raise ValueError(f"Unsupported cost model: {row['cost_model']!r}")
        gencost_rows.append(
            [
                "2",
                number(row["startup_cost"]),
                number(row["shutdown_cost"]),
                "4",
                number(row["cost_cubic"]),
                number(row["cost_quadratic"]),
                number(row["cost_linear"]),
                number(row["cost_fixed"]),
            ]
        )

    OUTPUT.mkdir(parents=True, exist_ok=True)
    path = OUTPUT / "activsg2000_from_complete_csv.m"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("function mpc = activsg2000_from_complete_csv\n")
        handle.write("% Reconstructed exclusively from complete_csv_package/static CSVs.\n")
        handle.write("mpc.version = '2';\n")
        handle.write(f"mpc.baseMVA = {BASE_MVA:g};\n\n")
        write_matrix(handle, "bus", bus_rows)
        write_matrix(handle, "gen", gen_rows)
        write_matrix(handle, "branch", branch_rows)
        write_matrix(handle, "gencost", gencost_rows)

    return path, {
        "buses": len(bus_rows),
        "generators": len(gen_rows),
        "branches": len(branch_rows),
        "gencost": len(gencost_rows),
    }, buses, generators


def build_andes_workbook(
    matpower_path: Path,
    buses: list[dict[str, str]],
    generators: list[dict[str, str]],
) -> Path:
    """Create a native ANDES workbook that preserves generator unit IDs.

    ANDES's MATPOWER reader does not populate StaticGen.subidx, which the DYR
    reader requires for matching `(bus, unit)` pairs. Load the CSV-reconstructed
    MATPOWER case, restore those CSV fields, and write ANDES's native format.
    Generator MVA bases remain the values in static/generators.csv.
    """
    try:
        import andes
    except ImportError as exc:
        raise RuntimeError(
            "ANDES is required to build the native workbook. "
            "Run this script in the ercot-andes environment."
        ) from exc

    system = andes.load(str(matpower_path), setup=False, no_output=True)
    if system is None:
        raise RuntimeError("ANDES could not read the reconstructed MATPOWER case")

    slack_buses = {int(value) for value in system.Slack.bus.v}
    for global_idx, row in enumerate(generators, 1):
        bus = int(row["bus_number"])
        model = system.Slack if bus in slack_buses else system.PV
        model.set("subidx", idx=global_idx, value=int(float(row["unit_number"])))
        model.set("Sn", idx=global_idx, value=float(row["machine_mva_base"]))
        model.set("ra", idx=global_idx, value=float(row["source_resistance_pu"]))
        model.set("xs", idx=global_idx, value=float(row["source_reactance_pu"]))
        regulated_bus = int(float(row["regulated_bus_number"]))
        model.set("busr", idx=global_idx, value=regulated_bus or bus)

    for row in buses:
        system.Bus.set("name", idx=int(row["bus_number"]), value=row["bus_name"])

    path = OUTPUT / "activsg2000_from_complete_csv.xlsx"
    andes.io.xlsx.write(system, str(path), overwrite=True)

    # `subidx` is intentionally marked non-exportable by ANDES and is omitted
    # by its workbook writer. Add it back from the CSV because the PSS/E DYR
    # importer uses it as the generator unit identifier.
    from openpyxl import load_workbook

    units = {
        global_idx: int(float(row["unit_number"]))
        for global_idx, row in enumerate(generators, 1)
    }
    workbook = load_workbook(path)
    for sheet_name in ("PV", "Slack"):
        sheet = workbook[sheet_name]
        headers = {cell.value: cell.column for cell in sheet[1]}
        idx_column = headers["idx"]
        subidx_column = sheet.max_column + 1
        sheet.cell(row=1, column=subidx_column, value="subidx")
        for row_number in range(2, sheet.max_row + 1):
            global_idx = int(sheet.cell(row=row_number, column=idx_column).value)
            sheet.cell(row=row_number, column=subidx_column, value=units[global_idx])
    workbook.save(path)
    return path


def parameter_literal(row: dict[str, str]) -> str:
    if row["numeric_value"].strip():
        return number(row["numeric_value"])
    if row["boolean_value"].strip():
        return "1" if as_bool(row["boolean_value"]) else "0"
    value = row["text_value"]
    return "'" + value.replace("'", "''") + "'"


def build_dyr() -> tuple[Path, dict[str, int]]:
    models = {int(row["dynamic_model_id"]): row for row in read_csv(DYNAMIC / "dynamic_models.csv")}
    parameters = [
        row
        for row in read_csv(DYNAMIC / "dynamic_parameters.csv")
        if row["source_format"].strip().lower() == "dyr"
    ]

    grouped: dict[int, list[dict[str, str]]] = {}
    for row in parameters:
        grouped.setdefault(int(row["dynamic_model_id"]), []).append(row)

    if set(grouped) != set(models):
        missing = sorted(set(models) - set(grouped))
        extra = sorted(set(grouped) - set(models))
        raise ValueError(f"DYR/model mismatch: missing={missing[:10]} extra={extra[:10]}")

    records = []
    type_counts = Counter()
    for model_id, rows in grouped.items():
        rows.sort(key=lambda row: int(row["parameter_index"]))
        expected = list(range(1, len(rows) + 1))
        actual = [int(row["parameter_index"]) for row in rows]
        if actual != expected:
            raise ValueError(f"Non-contiguous DYR parameters for model {model_id}: {actual}")
        source_records = {int(row["source_record_number"]) for row in rows}
        if len(source_records) != 1:
            raise ValueError(f"Multiple DYR source records for model {model_id}: {source_records}")
        model = models[model_id]
        model_type = model["model_type"].upper()
        type_counts[model_type] += 1
        records.append(
            (
                next(iter(source_records)),
                int(model["bus_number"]),
                str(model["unit_number"]).removesuffix(".0"),
                model_type,
                [parameter_literal(row) for row in rows],
            )
        )

    records.sort(key=lambda item: item[0])
    source_order = [record[0] for record in records]
    if source_order != list(range(1, len(records) + 1)):
        raise ValueError("DYR source record numbers are not contiguous")

    path = OUTPUT / "activsg2000_from_dynamic_csv.dyr"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for _record, bus, unit, model_type, values in records:
            handle.write(f"{bus} '{model_type}' '{unit}' {' '.join(values)} /\n")

    counts = {"records": len(records), "parameters": len(parameters)}
    counts.update({f"model_{key}": value for key, value in sorted(type_counts.items())})
    return path, counts


def main() -> None:
    matpower_path, static_counts, buses, generators = build_matpower()
    workbook_path = build_andes_workbook(matpower_path, buses, generators)
    dyr_path, dynamic_counts = build_dyr()
    source_files = [
        STATIC / "buses.csv",
        STATIC / "generators.csv",
        STATIC / "branches.csv",
        DYNAMIC / "dynamic_models.csv",
        DYNAMIC / "dynamic_parameters.csv",
    ]
    metadata = {
        "provenance": "Reconstructed exclusively from complete_csv_package CSV files",
        "base_mva": BASE_MVA,
        "static_counts": static_counts,
        "dynamic_counts": dynamic_counts,
        "source_sha256": {str(path.relative_to(PACKAGE)): sha256(path) for path in source_files},
        "output_sha256": {
            str(matpower_path.relative_to(PACKAGE)): sha256(matpower_path),
            str(workbook_path.relative_to(PACKAGE)): sha256(workbook_path),
            str(dyr_path.relative_to(PACKAGE)): sha256(dyr_path),
        },
    }
    metadata_path = OUTPUT / "reconstruction_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {matpower_path.relative_to(PACKAGE)}")
    print(f"wrote {workbook_path.relative_to(PACKAGE)}")
    print(f"wrote {dyr_path.relative_to(PACKAGE)}")
    print(f"wrote {metadata_path.relative_to(PACKAGE)}")
    print(json.dumps({"static_counts": static_counts, "dynamic_counts": dynamic_counts}, indent=2))


if __name__ == "__main__":
    main()
