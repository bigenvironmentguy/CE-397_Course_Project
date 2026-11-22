#!/usr/bin/env python3
"""Build a version-matched Texas2k Series24 Case 1 CSV package.

All static and dynamic outputs originate from the Case 1 members of
Texas2k_series24_cases_with_dynamics.zip. Legacy ACTIVSg2000 dynamics and
legacy geographic tables are intentionally excluded.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shlex
import shutil
import zipfile
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "Texas2k_series24_cases_with_dynamics.zip"
SOURCE_STATIC = ROOT / "complete_csv_package" / "static"
PACKAGE = ROOT / "series24_case1_matched_csv_package"
STATIC = PACKAGE / "static"
DYNAMIC = PACKAGE / "dynamic"
METADATA = PACKAGE / "metadata"
TOOLS = PACKAGE / "tools"
CASE_DIR = "Texas2k_series24_case1_2016summerpeak/"
MEMBERS = {
    "matpower": CASE_DIR + "Texas2k_series24_case1_2016summerPeak.m",
    "raw": CASE_DIR + "Texas2k_series24_case1_2016summerPeak.RAW",
    "dyr": CASE_DIR + "dynamic_models_case1.dyr",
    "dyd": CASE_DIR + "dynamic_models_case1.dyd",
    "aux": CASE_DIR + "Texas2k_series24_case1_2016summerPeak.AUX",
}


DYR_CATEGORIES = {
    "GENSAL": "machine",
    "GENROU": "machine",
    "REGCA1": "converter",
    "ESST4B": "exciter",
    "EXST1": "exciter",
    "IEEET1": "exciter",
    "REECA1": "electrical_control",
    "ESST1A": "exciter",
    "GGOV1": "governor",
    "HYGOV": "governor",
    "IEEEG1": "governor",
    "WTTQA1": "torque_control",
    "PSS2A": "stabilizer",
    "WTPTA1": "pitch_control",
    "REPCA1": "plant_control",
    "WTARA1": "aerodynamic",
}

DYD_TO_DYR = {
    "REGC_A": "REGCA1",
    "REEC_A": "REECA1",
    "REPC_A": "REPCA1",
    "WTGT_A": "WTTQA1",
    "WTGP_A": "WTPTA1",
    "WTGA_A": "WTARA1",
}

AUX_TO_DYR = {
    "MachineModel_GENSAL": "GENSAL",
    "MachineModel_GENROU": "GENROU",
    "MachineModel_REGC_A": "REGCA1",
    "Exciter_EXST1_PTI": "EXST1",
    "Exciter_IEEET1": "IEEET1",
    "Exciter_REECA1": "REECA1",
    "Exciter_ESST1A": "ESST1A",
    "Exciter_ESST4B": "ESST4B",
    "Governor_GGOV1": "GGOV1",
    "Governor_HYGOV": "HYGOV",
    "Governor_IEEEG1": "IEEEG1",
    "Governor_WTGT_A": "WTTQA1",
    "Stabilizer_PSS2A": "PSS2A",
    "Stabilizer_WTGPT_A": "WTPTA1",
    "PlantController_REPCA1": "REPCA1",
    "AerodynamicModel_WTGAR_A": "WTARA1",
}


def tokenize(text: str) -> list[str]:
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def scalar(value: str):
    stripped = value.strip()
    if stripped.upper() in {"YES", "ACTIVE", "TRUE"}:
        return True
    if stripped.upper() in {"NO", "INACTIVE", "FALSE"}:
        return False
    try:
        number = float(stripped)
        return int(number) if number.is_integer() else number
    except ValueError:
        return stripped


def snake(name: str) -> str:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    name = name.replace(":", "_").replace("/", "_")
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").lower()


def normalize_unit(value: str) -> str:
    value = str(value).strip().strip("'").strip()
    return value[:-2] if value.endswith(".0") else value


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {path.relative_to(ROOT)}: {len(rows)} rows")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def csv_values(line: str) -> list[str]:
    return [value.strip() for value in next(csv.reader(io.StringIO(line), skipinitialspace=True))]


def raw_section(text: str, begin: str, end: str) -> list[list[str]]:
    active = False
    rows = []
    for line in text.splitlines():
        upper = line.upper()
        if begin in upper:
            active = True
            continue
        if active and end in upper:
            break
        if active and line.strip() and not line.lstrip().startswith("@"):
            rows.append(csv_values(line))
    return rows


def parse_raw_reference_tables(raw_text: str):
    areas = {}
    for row in raw_section(raw_text, "BEGIN AREA DATA", "END OF AREA DATA"):
        areas[int(row[0])] = row[4].strip("'").strip()
    zones = {}
    for row in raw_section(raw_text, "BEGIN ZONE DATA", "END OF ZONE DATA"):
        zones[int(row[0])] = row[1].strip("'").strip()
    transfers = []
    for index, row in enumerate(
        raw_section(raw_text, "BEGIN INTER-AREA TRANSFER DATA", "END OF INTER-AREA TRANSFER DATA"),
        1,
    ):
        transfers.append(
            {
                "interface_id": index,
                "interface_name": row[2].strip("'").strip(),
                "from_area_id": int(row[0]),
                "from_area": areas.get(int(row[0]), ""),
                "to_area_id": int(row[1]),
                "to_area": areas.get(int(row[1]), ""),
                "scheduled_transfer_mw": float(row[3]),
            }
        )

    substations = []
    bus_to_substation = {}
    lines = raw_text.splitlines()
    index = 0
    while index < len(lines):
        if lines[index].strip().upper() != "@! BEGIN SUBSTATION DATA BLOCK":
            index += 1
            continue
        index += 1
        while index < len(lines) and (
            not lines[index].strip() or lines[index].lstrip().startswith("@")
        ):
            index += 1
        if index >= len(lines):
            break
        header = csv_values(lines[index])
        substation_id = int(header[0])
        substations.append(
            {
                "substation_id": substation_id,
                "substation_name": header[1].strip("'").strip(),
                "latitude": float(header[2]),
                "longitude": float(header[3]),
                "grounding_resistance_ohm": float(header[4]),
            }
        )
        index += 1
        while index < len(lines) and "BEGIN SUBSTATION NODE DATA" not in lines[index].upper():
            index += 1
        index += 1
        while index < len(lines) and "END OF SUBSTATION NODE DATA" not in lines[index].upper():
            line = lines[index]
            if line.strip() and not line.lstrip().startswith("@"):
                row = csv_values(line)
                bus_to_substation[int(row[2])] = substation_id
            index += 1
    return areas, zones, transfers, substations, bus_to_substation


def build_static(raw_text: str) -> dict[str, int]:
    areas, zones, transfers, substations, bus_to_substation = parse_raw_reference_tables(raw_text)
    substation_by_id = {row["substation_id"]: row for row in substations}

    for filename in ("branches.csv", "loads.csv", "fixed_shunts.csv"):
        shutil.copy2(SOURCE_STATIC / filename, STATIC / filename)

    generators = read_csv(SOURCE_STATIC / "generators.csv")
    for row in generators:
        row.pop("legacy_cleaned_generator_id", None)
    write_csv(STATIC / "generators.csv", list(generators[0]), generators)

    buses = read_csv(SOURCE_STATIC / "buses.csv")
    for row in buses:
        bus = int(row["bus_number"])
        area = int(row["area_id"])
        zone = int(row["zone_id"])
        substation_id = bus_to_substation.get(bus, "")
        substation = substation_by_id.get(substation_id, {})
        row["substation_id"] = substation_id
        row["area_name"] = areas.get(area, "")
        row["zone_name"] = zones.get(zone, "")
        row["latitude"] = substation.get("latitude", "")
        row["longitude"] = substation.get("longitude", "")
    write_csv(STATIC / "buses.csv", list(buses[0]), buses)

    area_rows = [{"area_id": key, "area_name": value} for key, value in sorted(areas.items())]
    zone_rows = [{"zone_id": key, "zone_name": value} for key, value in sorted(zones.items())]
    write_csv(STATIC / "areas.csv", ["area_id", "area_name"], area_rows)
    write_csv(STATIC / "zones.csv", ["zone_id", "zone_name"], zone_rows)
    write_csv(
        STATIC / "substations.csv",
        ["substation_id", "substation_name", "latitude", "longitude", "grounding_resistance_ohm"],
        substations,
    )
    write_csv(
        STATIC / "interfaces.csv",
        [
            "interface_id",
            "interface_name",
            "from_area_id",
            "from_area",
            "to_area_id",
            "to_area",
            "scheduled_transfer_mw",
        ],
        transfers,
    )
    return {
        "buses": len(buses),
        "generators": len(generators),
        "branches": len(read_csv(STATIC / "branches.csv")),
        "loads": len(read_csv(STATIC / "loads.csv")),
        "fixed_shunts": len(read_csv(STATIC / "fixed_shunts.csv")),
        "areas": len(area_rows),
        "zones": len(zone_rows),
        "substations": len(substations),
        "interfaces": len(transfers),
    }


def parse_dyr(text: str) -> list[dict]:
    records = []
    for record_number, raw in enumerate(text.split("/"), 1):
        raw = raw.strip()
        if not raw:
            continue
        tokens = tokenize(raw)
        if len(tokens) < 3:
            continue
        records.append(
            {
                "record_number": record_number,
                "bus_number": int(float(tokens[0])),
                "model_type": tokens[1].upper(),
                "unit_number": normalize_unit(tokens[2]),
                "parameters": tokens[3:],
            }
        )
    return records


def parse_dyd(text: str) -> tuple[list[dict], list[dict]]:
    records = []
    auxiliary = []
    section = None
    record_number = 0
    for line_number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line in {"netting", "lodrep", "models"}:
            section = line
            continue
        if section != "models":
            auxiliary.append(
                {
                    "source_file": Path(MEMBERS["dyd"]).name,
                    "section": section or "header",
                    "record_type": "source_line",
                    "record_number": line_number,
                    "bus_number": "",
                    "unit_number": "",
                    "field_index": 1,
                    "field_name": "raw_line",
                    "value": line,
                }
            )
            continue
        left, separator, right = line.partition(":")
        if not separator:
            continue
        left_tokens = tokenize(left)
        if len(left_tokens) < 5:
            continue
        record_number += 1
        right_tokens = [item for item in tokenize(right) if not item.startswith("#")]
        key_values = {}
        positional = []
        for item in right_tokens:
            if "=" in item:
                key, value = item.split("=", 1)
                key_values[snake(key)] = value
            else:
                positional.append(item)
        source_type = left_tokens[0].upper()
        records.append(
            {
                "record_number": record_number,
                "line_number": line_number,
                "bus_number": int(float(left_tokens[1])),
                "bus_name": left_tokens[2].strip(),
                "voltage_kv": float(left_tokens[3]),
                "unit_number": normalize_unit(left_tokens[4]),
                "source_model_type": source_type,
                "dyr_model_type": DYD_TO_DYR.get(source_type, source_type),
                "parameters": positional,
                "key_values": key_values,
            }
        )
    return records, auxiliary


def matching_delimiter(text: str, start: int, opener: str, closer: str) -> int:
    depth = 0
    quote = None
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            if char == quote and (index == 0 or text[index - 1] != "\\"):
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return index
    raise ValueError(f"Unclosed delimiter {opener} at {start}")


def parse_aux_blocks(text: str) -> list[dict]:
    blocks = []
    cursor = 0
    while True:
        match = re.search(r"\bDATA\s*\(", text[cursor:], re.IGNORECASE)
        if not match:
            break
        start = cursor + match.start()
        paren = text.find("(", start)
        paren_end = matching_delimiter(text, paren, "(", ")")
        brace = text.find("{", paren_end)
        if brace < 0:
            break
        brace_end = matching_delimiter(text, brace, "{", "}")
        header = text[paren + 1 : paren_end]
        body = text[brace + 1 : brace_end]
        bracket = header.find("[")
        bracket_end = matching_delimiter(header, bracket, "[", "]")
        name = header[:bracket].split(",", 1)[0].strip()
        fields = [item.strip() for item in header[bracket + 1 : bracket_end].replace("\n", " ").split(",")]
        rows = []
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("//"):
                continue
            tokens = tokenize(stripped)
            if tokens:
                if len(tokens) != len(fields):
                    raise ValueError(f"{name}: {len(tokens)} values for {len(fields)} fields")
                rows.append(tokens)
        blocks.append({"name": name, "fields": fields, "rows": rows})
        cursor = brace_end + 1
    return blocks


def parsed_value_columns(value: str) -> dict:
    parsed = scalar(value)
    return {
        "numeric_value": parsed if isinstance(parsed, (int, float)) and not isinstance(parsed, bool) else "",
        "text_value": parsed if isinstance(parsed, str) else "",
        "boolean_value": parsed if isinstance(parsed, bool) else "",
    }


def build_dynamic(dyr_text: str, dyd_text: str, aux_text: str) -> dict[str, int]:
    generators = read_csv(STATIC / "generators.csv")
    generator_map = {
        (int(row["bus_number"]), normalize_unit(row["unit_number"])): row
        for row in generators
    }
    dyr_records = parse_dyr(dyr_text)
    dyd_records, dyd_auxiliary = parse_dyd(dyd_text)
    aux_blocks = parse_aux_blocks(aux_text)

    model_rows = []
    parameter_rows = []
    key_to_model_id = {}
    for model_id, record in enumerate(dyr_records, 1):
        key = (record["bus_number"], record["unit_number"], record["model_type"])
        if key in key_to_model_id:
            raise ValueError(f"Duplicate DYR model key: {key}")
        generator = generator_map.get((record["bus_number"], record["unit_number"]))
        if generator is None:
            raise ValueError(f"DYR model has no static generator: {key}")
        key_to_model_id[key] = model_id
        model_rows.append(
            {
                "dynamic_model_id": model_id,
                "generator_id": generator["generator_id"],
                "bus_number": record["bus_number"],
                "unit_number": record["unit_number"],
                "bus_name": "",
                "model_category": DYR_CATEGORIES.get(record["model_type"], "other"),
                "model_type": record["model_type"].lower(),
                "in_service": generator["in_service"],
                "mva_base": generator["machine_mva_base"],
                "parameter_count": len(record["parameters"]),
                "dyr_source_record_number": record["record_number"],
                "present_in_dyr": True,
                "present_in_dyd": False,
                "present_in_aux": False,
            }
        )
        for parameter_index, value in enumerate(record["parameters"], 1):
            parameter_rows.append(
                {
                    "dynamic_model_id": model_id,
                    "source_format": "dyr",
                    "source_record_number": record["record_number"],
                    "parameter_index": parameter_index,
                    "parameter_name": f"parameter_{parameter_index:02d}",
                    "source_field_name": "",
                    **parsed_value_columns(value),
                }
            )

    model_by_id = {row["dynamic_model_id"]: row for row in model_rows}
    unmatched_rows = []
    dyd_counts = Counter()
    for record in dyd_records:
        key = (record["bus_number"], record["unit_number"], record["dyr_model_type"])
        model_id = key_to_model_id.get(key)
        if model_id is None:
            unmatched_rows.append(
                {
                    "source_format": "dyd",
                    "source_record_number": record["record_number"],
                    "bus_number": record["bus_number"],
                    "unit_number": record["unit_number"],
                    "source_model_type": record["source_model_type"],
                    "mapped_dyr_model_type": record["dyr_model_type"],
                    "reason": "no matching DYR key",
                }
            )
            continue
        model_by_id[model_id]["present_in_dyd"] = True
        model_by_id[model_id]["bus_name"] = record["bus_name"]
        dyd_counts[record["dyr_model_type"]] += 1
        parameter_index = 0
        for name, value in record["key_values"].items():
            parameter_index += 1
            parameter_rows.append(
                {
                    "dynamic_model_id": model_id,
                    "source_format": "dyd",
                    "source_record_number": record["record_number"],
                    "parameter_index": parameter_index,
                    "parameter_name": name,
                    "source_field_name": name,
                    **parsed_value_columns(value),
                }
            )
        for value in record["parameters"]:
            parameter_index += 1
            parameter_rows.append(
                {
                    "dynamic_model_id": model_id,
                    "source_format": "dyd",
                    "source_record_number": record["record_number"],
                    "parameter_index": parameter_index,
                    "parameter_name": f"parameter_{parameter_index:02d}",
                    "source_field_name": "",
                    **parsed_value_columns(value),
                }
            )

    auxiliary_rows = list(dyd_auxiliary)
    aux_counts = Counter()
    for block in aux_blocks:
        mapped_type = AUX_TO_DYR.get(block["name"])
        for source_record_number, values in enumerate(block["rows"], 1):
            field_map = dict(zip(block["fields"], values))
            bus = ""
            unit = ""
            for field, value in field_map.items():
                if snake(field) in {"bus_num", "bus_number"}:
                    try:
                        bus = int(float(value))
                    except ValueError:
                        pass
                if snake(field) in {"gen_id", "unit_number"}:
                    unit = normalize_unit(value)
            for field_index, (field, value) in enumerate(zip(block["fields"], values), 1):
                auxiliary_rows.append(
                    {
                        "source_file": Path(MEMBERS["aux"]).name,
                        "section": "aux_data",
                        "record_type": block["name"],
                        "record_number": source_record_number,
                        "bus_number": bus,
                        "unit_number": unit,
                        "field_index": field_index,
                        "field_name": snake(field),
                        "value": value,
                    }
                )
            if mapped_type is None or bus == "" or unit == "":
                continue
            key = (int(bus), unit, mapped_type)
            model_id = key_to_model_id.get(key)
            if model_id is None:
                unmatched_rows.append(
                    {
                        "source_format": "aux",
                        "source_record_number": source_record_number,
                        "bus_number": bus,
                        "unit_number": unit,
                        "source_model_type": block["name"],
                        "mapped_dyr_model_type": mapped_type,
                        "reason": "no matching DYR key",
                    }
                )
                continue
            model_by_id[model_id]["present_in_aux"] = True
            aux_counts[mapped_type] += 1
            for parameter_index, (field, value) in enumerate(zip(block["fields"][3:], values[3:]), 1):
                parameter_rows.append(
                    {
                        "dynamic_model_id": model_id,
                        "source_format": "aux",
                        "source_record_number": source_record_number,
                        "parameter_index": parameter_index,
                        "parameter_name": snake(field),
                        "source_field_name": field,
                        **parsed_value_columns(value),
                    }
                )

    dyr_counts = Counter(record["model_type"] for record in dyr_records)
    validation_rows = []
    for model_type in sorted(dyr_counts):
        validation_rows.append(
            {
                "model_type": model_type.lower(),
                "dyr_count": dyr_counts[model_type],
                "matched_dyd_count": dyd_counts[model_type],
                "matched_aux_count": aux_counts[model_type],
                "all_dyr_records_join_static_generators": True,
                "dyr_dyd_counts_match": dyr_counts[model_type] == dyd_counts[model_type],
                "dyr_aux_counts_match": dyr_counts[model_type] == aux_counts[model_type],
            }
        )

    write_csv(DYNAMIC / "dynamic_models.csv", list(model_rows[0]), model_rows)
    write_csv(DYNAMIC / "dynamic_parameters.csv", list(parameter_rows[0]), parameter_rows)
    write_csv(DYNAMIC / "dynamic_auxiliary.csv", list(auxiliary_rows[0]), auxiliary_rows)
    write_csv(
        DYNAMIC / "dynamic_source_validation.csv",
        list(validation_rows[0]),
        validation_rows,
    )
    write_csv(
        DYNAMIC / "dynamic_unmatched_sources.csv",
        [
            "source_format",
            "source_record_number",
            "bus_number",
            "unit_number",
            "source_model_type",
            "mapped_dyr_model_type",
            "reason",
        ],
        unmatched_rows,
    )
    return {
        "dyr_models": len(model_rows),
        "dynamic_parameters": len(parameter_rows),
        "dynamic_auxiliary_fields": len(auxiliary_rows),
        "unmatched_dyd_or_aux_records": len(unmatched_rows),
        "unique_dyr_model_types": len(dyr_counts),
    }


def build_metadata(source_bytes: dict[str, bytes], counts: dict) -> None:
    source_rows = []
    for source_type, member in MEMBERS.items():
        data = source_bytes[source_type]
        source_rows.append(
            {
                "source_type": source_type,
                "archive_file": ARCHIVE.name,
                "archive_member": member,
                "bytes": len(data),
                "sha256": sha256_bytes(data),
                "case_version": "Texas2k Series24 Case 1 2016 Summer Peak",
            }
        )
    write_csv(METADATA / "source_case.csv", list(source_rows[0]), source_rows)

    manifest_rows = []
    delivered_csvs = [
        *STATIC.glob("*.csv"),
        *DYNAMIC.glob("*.csv"),
        METADATA / "source_case.csv",
    ]
    for path in sorted(delivered_csvs):
        with path.open(newline="", encoding="utf-8") as handle:
            row_count = sum(1 for _ in handle) - 1
        manifest_rows.append(
            {
                "file": str(path.relative_to(PACKAGE)),
                "rows": row_count,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "case_version": "Texas2k Series24 Case 1 2016 Summer Peak",
            }
        )
    write_csv(METADATA / "manifest.csv", list(manifest_rows[0]), manifest_rows)
    (METADATA / "build_summary.json").write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")


def write_readme(counts: dict) -> None:
    text = f"""# Texas2k Series24 Case 1 Matched CSV Package

Every static and dynamic table in this folder originates from Texas2k Series24 Case 1 2016 Summer Peak in `{ARCHIVE.name}`. No legacy ACTIVSg2000 dynamic or geographic table is included.

## Contents

- `static/`: Case 1 buses, generators, branches, loads, fixed shunts, areas, zones, substations, and inter-area transfers.
- `dynamic/`: all {counts['dynamic']['dyr_models']:,} Case 1 DYR model records, source-specific parameters, complete AUX fields, validation, and unmatched-source diagnostics.
- `metadata/source_case.csv`: exact archive-member names and SHA-256 checksums.
- `metadata/manifest.csv`: row counts and checksums for every delivered CSV.

The DYR file is authoritative for the executable dynamic model inventory. DYD and AUX contain additional PowerWorld-specific records, so their counts are retained and audited rather than forced to equal DYR counts.
"""
    (PACKAGE / "README.md").write_text(text, encoding="utf-8")


def main() -> None:
    for directory in (STATIC, DYNAMIC, METADATA, TOOLS):
        directory.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ARCHIVE) as archive:
        source_bytes = {key: archive.read(member) for key, member in MEMBERS.items()}
    decoded = {key: value.decode("latin1") for key, value in source_bytes.items()}
    static_counts = build_static(decoded["raw"])
    dynamic_counts = build_dynamic(decoded["dyr"], decoded["dyd"], decoded["aux"])
    counts = {"static": static_counts, "dynamic": dynamic_counts}
    for source in (
        ROOT / "complete_csv_package" / "tools" / "build_andes_inputs_from_csv.py",
        ROOT / "validate_series24_case1_matched_package.py",
        Path(__file__),
    ):
        shutil.copy2(source, TOOLS / source.name)
    write_readme(counts)
    build_metadata(source_bytes, counts)
    print(json.dumps(counts, indent=2))
    print(f"matched package created at {PACKAGE}")


if __name__ == "__main__":
    main()
