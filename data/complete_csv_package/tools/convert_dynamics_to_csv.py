#!/usr/bin/env python3
"""Normalize ACTIVSg2000 dynamic source files into relational CSV tables.

The DYR, DYD, and AUX files describe overlapping copies of the same generator
dynamic models. AUX supplies named parameters, while DYR and DYD provide
cross-checks and DYD supplies machine MVA bases. The outputs avoid duplicating
the same physical controller three times.
"""

from __future__ import annotations

import csv
import re
import shlex
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DYR = ROOT / "ACTIVSg2000_dynamics.dyr"
DYD = ROOT / "ACTIVSg2000_dynamics.dyd"
AUX = ROOT / "ACTIVSg2000_dynamics.AUX"
GENERATORS = ROOT / "generators.csv"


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
    name = re.sub(r"[^A-Za-z0-9]+", "_", name)
    return name.strip("_").lower()


def read_generators() -> dict[tuple[int, str], int]:
    result = {}
    with GENERATORS.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            unit = str(row["unit_number"]).strip()
            if unit.endswith(".0"):
                unit = unit[:-2]
            result[(int(row["bus_number"]), unit)] = int(row["generator_id"])
    return result


def parse_dyr():
    text = DYR.read_text(encoding="utf-8", errors="replace")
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
                "unit_number": str(tokens[2]),
                "parameters": tokens[3:],
            }
        )
    return records


def parse_dyd():
    records = []
    auxiliary = []
    section = None
    record_number = 0
    for line_number, raw in enumerate(
        DYD.read_text(encoding="utf-8", errors="replace").splitlines(), 1
    ):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line in {"netting", "lodrep", "models"}:
            section = line
            continue
        if section == "models":
            record_number += 1
            left, sep, right = line.partition(":")
            if not sep:
                continue
            left_tokens = tokenize(left)
            right_tokens = tokenize(right)
            if len(left_tokens) < 5:
                continue
            params = [x for x in right_tokens if not x.startswith("#")]
            key_values = {}
            positional = []
            for item in params:
                if "=" in item:
                    key, value = item.split("=", 1)
                    key_values[snake(key)] = scalar(value)
                else:
                    positional.append(item)
            records.append(
                {
                    "record_number": record_number,
                    "line_number": line_number,
                    "bus_number": int(float(left_tokens[1])),
                    "bus_name": left_tokens[2].strip(),
                    "voltage_kv": float(left_tokens[3]),
                    "unit_number": str(left_tokens[4]),
                    "model_type": left_tokens[0].upper(),
                    "parameters": positional,
                    "key_values": key_values,
                }
            )
        elif section == "lodrep":
            tokens = tokenize(line)
            if len(tokens) >= 5:
                left, _, right = line.partition(":")
                left_tokens = tokenize(left)
                values = [x for x in tokenize(right) if not x.startswith("#")]
                for index, value in enumerate(values, 1):
                    auxiliary.append(
                        {
                            "source_file": DYD.name,
                            "section": "load_characteristic",
                            "record_type": left_tokens[0],
                            "record_number": 1,
                            "bus_number": int(float(left_tokens[1])),
                            "unit_number": left_tokens[4],
                            "field_index": index,
                            "field_name": f"parameter_{index:02d}",
                            "value": value,
                        }
                    )
        elif section == "netting":
            tokens = tokenize(line)
            for index in range(0, len(tokens) - 2, 3):
                try:
                    bus = int(float(tokens[index]))
                    voltage = tokens[index + 2]
                except ValueError:
                    continue
                rec = len({x["record_number"] for x in auxiliary if x["section"] == "netting"}) + 1
                for field_index, (field_name, value) in enumerate(
                    (("bus_name", tokens[index + 1].strip()), ("voltage_kv", voltage)), 1
                ):
                    auxiliary.append(
                        {
                            "source_file": DYD.name,
                            "section": "netting",
                            "record_type": "netting_bus",
                            "record_number": rec,
                            "bus_number": bus,
                            "unit_number": "",
                            "field_index": field_index,
                            "field_name": field_name,
                            "value": value,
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


def parse_aux_blocks():
    text = AUX.read_text(encoding="utf-8", errors="replace")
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
        fields = [x.strip() for x in header[bracket + 1 : bracket_end].replace("\n", " ").split(",")]
        rows = []
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("//"):
                continue
            tokens = tokenize(stripped)
            if tokens:
                rows.append(tokens)
        blocks.append({"name": name, "fields": fields, "rows": rows})
        cursor = brace_end + 1
    return blocks


def main():
    generator_ids = read_generators()
    dyr_records = parse_dyr()
    dyd_records, dyd_auxiliary = parse_dyd()
    aux_blocks = parse_aux_blocks()

    dyr_map = {(x["bus_number"], x["unit_number"], x["model_type"]): x for x in dyr_records}
    dyd_map = {(x["bus_number"], x["unit_number"], x["model_type"]): x for x in dyd_records}

    dynamic_prefixes = {
        "MachineModel_": "machine",
        "Exciter_": "exciter",
        "Governor_": "governor",
        "Stabilizer_": "stabilizer",
    }
    model_rows = []
    parameter_rows = []
    auxiliary_rows = list(dyd_auxiliary)
    source_counts = defaultdict(Counter)
    aux_dynamic_keys = set()
    model_id = 0
    key_to_model_id = {}

    for block in aux_blocks:
        category = next((v for p, v in dynamic_prefixes.items() if block["name"].startswith(p)), None)
        if category:
            model_type = block["name"].split("_", 1)[1].upper()
            for source_row_number, values in enumerate(block["rows"], 1):
                if len(values) != len(block["fields"]):
                    raise ValueError(
                        f"{block['name']} row {source_row_number}: {len(values)} values for {len(block['fields'])} fields"
                    )
                bus = int(float(values[0]))
                unit = str(values[1])
                key = (bus, unit, model_type)
                aux_dynamic_keys.add(key)
                model_id += 1
                key_to_model_id[key] = model_id
                dyd = dyd_map.get(key)
                dyr = dyr_map.get(key)
                status = str(values[2]).strip().lower() == "active"
                model_rows.append(
                    {
                        "dynamic_model_id": model_id,
                        "generator_id": generator_ids.get((bus, unit), ""),
                        "bus_number": bus,
                        "unit_number": unit,
                        "bus_name": dyd["bus_name"].strip() if dyd else "",
                        "model_category": category,
                        "model_type": model_type.lower(),
                        "in_service": status,
                        "mva_base": dyd["key_values"].get("mva", "") if dyd else "",
                        "parameter_count": len(values) - 3,
                        "present_in_dyr": bool(dyr),
                        "present_in_dyd": bool(dyd),
                        "present_in_aux": True,
                    }
                )
                for parameter_index, (field_name, raw_value) in enumerate(
                    zip(block["fields"][3:], values[3:]), 1
                ):
                    parsed = scalar(raw_value)
                    parameter_rows.append(
                        {
                            "dynamic_model_id": model_id,
                            "source_format": "aux",
                            "source_record_number": source_row_number,
                            "parameter_index": parameter_index,
                            "parameter_name": snake(field_name),
                            "source_field_name": field_name,
                            "numeric_value": parsed if isinstance(parsed, (int, float)) and not isinstance(parsed, bool) else "",
                            "text_value": parsed if isinstance(parsed, str) else "",
                            "boolean_value": parsed if isinstance(parsed, bool) else "",
                        }
                    )
                source_counts[model_type]["aux"] += 1
        else:
            for source_row_number, values in enumerate(block["rows"], 1):
                if len(values) != len(block["fields"]):
                    raise ValueError(
                        f"{block['name']} row {source_row_number}: {len(values)} values for {len(block['fields'])} fields"
                    )
                bus = ""
                unit = ""
                for field, value in zip(block["fields"], values):
                    if field == "BusNum":
                        try:
                            bus = int(float(value))
                        except ValueError:
                            bus = ""
                    if field in {"GenID", "LoadID"}:
                        unit = value
                for field_index, (field_name, raw_value) in enumerate(zip(block["fields"], values), 1):
                    auxiliary_rows.append(
                        {
                            "source_file": AUX.name,
                            "section": "aux_data",
                            "record_type": block["name"],
                            "record_number": source_row_number,
                            "bus_number": bus,
                            "unit_number": unit,
                            "field_index": field_index,
                            "field_name": snake(field_name),
                            "value": raw_value,
                        }
                    )

    for record in dyr_records:
        source_counts[record["model_type"]]["dyr"] += 1
    for record in dyd_records:
        source_counts[record["model_type"]]["dyd"] += 1

    # Preserve each source file's own parameter sequence in addition to the
    # named AUX representation used by the CSV-native simulation.
    for record in dyr_records:
        model_key = (record["bus_number"], record["unit_number"], record["model_type"])
        current_model_id = key_to_model_id.get(model_key)
        if current_model_id is None:
            continue
        for parameter_index, raw_value in enumerate(record["parameters"], 1):
            parsed = scalar(raw_value)
            parameter_rows.append(
                {
                    "dynamic_model_id": current_model_id,
                    "source_format": "dyr",
                    "source_record_number": record["record_number"],
                    "parameter_index": parameter_index,
                    "parameter_name": f"parameter_{parameter_index:02d}",
                    "source_field_name": "",
                    "numeric_value": parsed if isinstance(parsed, (int, float)) and not isinstance(parsed, bool) else "",
                    "text_value": parsed if isinstance(parsed, str) else "",
                    "boolean_value": parsed if isinstance(parsed, bool) else "",
                }
            )
    for record in dyd_records:
        model_key = (record["bus_number"], record["unit_number"], record["model_type"])
        current_model_id = key_to_model_id.get(model_key)
        if current_model_id is None:
            continue
        dyd_values = list(record["parameters"])
        dyd_values.extend(f"{key}={value}" for key, value in record["key_values"].items())
        for parameter_index, raw_value in enumerate(dyd_values, 1):
            if "=" in str(raw_value):
                field_name, value = str(raw_value).split("=", 1)
                parameter_name = snake(field_name)
            else:
                field_name = ""
                value = raw_value
                parameter_name = f"parameter_{parameter_index:02d}"
            parsed = scalar(str(value))
            parameter_rows.append(
                {
                    "dynamic_model_id": current_model_id,
                    "source_format": "dyd",
                    "source_record_number": record["record_number"],
                    "parameter_index": parameter_index,
                    "parameter_name": parameter_name,
                    "source_field_name": field_name,
                    "numeric_value": parsed if isinstance(parsed, (int, float)) and not isinstance(parsed, bool) else "",
                    "text_value": parsed if isinstance(parsed, str) else "",
                    "boolean_value": parsed if isinstance(parsed, bool) else "",
                }
            )

    all_types = sorted(set(source_counts) | {x[2] for x in aux_dynamic_keys})
    validation_rows = []
    for model_type in all_types:
        counts = source_counts[model_type]
        validation_rows.append(
            {
                "model_type": model_type.lower(),
                "dyr_count": counts["dyr"],
                "dyd_count": counts["dyd"],
                "aux_count": counts["aux"],
                "counts_match": counts["dyr"] == counts["dyd"] == counts["aux"],
                "missing_from_dyr": sum(1 for key in aux_dynamic_keys if key[2] == model_type and key not in dyr_map),
                "missing_from_dyd": sum(1 for key in aux_dynamic_keys if key[2] == model_type and key not in dyd_map),
            }
        )
    validation_rows.append(
        {
            "model_type": "all_models",
            "dyr_count": len(dyr_records),
            "dyd_count": len(dyd_records),
            "aux_count": len(model_rows),
            "counts_match": len(dyr_records) == len(dyd_records) == len(model_rows),
            "missing_from_dyr": sum(1 for key in aux_dynamic_keys if key not in dyr_map),
            "missing_from_dyd": sum(1 for key in aux_dynamic_keys if key not in dyd_map),
        }
    )

    outputs = {
        "dynamic_models.csv": (
            model_rows,
            [
                "dynamic_model_id", "generator_id", "bus_number", "unit_number", "bus_name",
                "model_category", "model_type", "in_service", "mva_base", "parameter_count",
                "present_in_dyr", "present_in_dyd", "present_in_aux",
            ],
        ),
        "dynamic_parameters.csv": (
            parameter_rows,
            [
                "dynamic_model_id", "source_format", "source_record_number", "parameter_index",
                "parameter_name", "source_field_name", "numeric_value", "text_value",
                "boolean_value",
            ],
        ),
        "dynamic_auxiliary.csv": (
            auxiliary_rows,
            [
                "source_file", "section", "record_type", "record_number", "bus_number",
                "unit_number", "field_index", "field_name", "value",
            ],
        ),
        "dynamic_source_validation.csv": (
            validation_rows,
            [
                "model_type", "dyr_count", "dyd_count", "aux_count", "counts_match",
                "missing_from_dyr", "missing_from_dyd",
            ],
        ),
    }

    for filename, (rows, fieldnames) in outputs.items():
        with (ROOT / filename).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"wrote {filename}: {len(rows)} rows")


if __name__ == "__main__":
    main()
