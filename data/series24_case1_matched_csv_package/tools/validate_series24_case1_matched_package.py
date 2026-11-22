#!/usr/bin/env python3
"""Validate provenance, joins, counts, checksums, and DYR round-tripping."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import shlex
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "series24_case1_matched_csv_package"
ARCHIVE = ROOT / "Texas2k_series24_cases_with_dynamics.zip"
DYR_MEMBER = "Texas2k_series24_case1_2016summerpeak/dynamic_models_case1.dyr"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tokenize(text: str) -> list[str]:
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def parse_dyr(text: str) -> list[tuple[int, str, str, list[str]]]:
    output = []
    for raw in text.split("/"):
        tokens = tokenize(raw.strip()) if raw.strip() else []
        if len(tokens) >= 3:
            output.append(
                (
                    int(float(tokens[0])),
                    tokens[1].upper(),
                    str(tokens[2]).removesuffix(".0"),
                    tokens[3:],
                )
            )
    return output


def equal_value(left: str, right: str) -> bool:
    try:
        lnum = float(left)
        rnum = float(right)
        return math.isclose(lnum, rnum, rel_tol=0, abs_tol=1e-12)
    except ValueError:
        return left == right


def main() -> None:
    checks = {}
    manifest = read_csv(PACKAGE / "metadata" / "manifest.csv")
    manifest_errors = []
    for row in manifest:
        path = PACKAGE / row["file"]
        if not path.exists():
            manifest_errors.append(f"missing:{row['file']}")
            continue
        if sha256(path) != row["sha256"]:
            manifest_errors.append(f"checksum:{row['file']}")
        with path.open(newline="", encoding="utf-8") as handle:
            rows = sum(1 for _ in handle) - 1
        if rows != int(row["rows"]):
            manifest_errors.append(f"rows:{row['file']}")
    checks["manifest_files_verified"] = len(manifest) - len(manifest_errors)
    checks["manifest_errors"] = manifest_errors

    source_case = read_csv(PACKAGE / "metadata" / "source_case.csv")
    checks["source_case_consistent"] = (
        len({row["archive_file"] for row in source_case}) == 1
        and len({row["case_version"] for row in source_case}) == 1
        and all("case1_2016summerpeak" in row["archive_member"].lower() for row in source_case)
    )

    generators = read_csv(PACKAGE / "static" / "generators.csv")
    generator_keys = {
        (int(row["bus_number"]), str(row["unit_number"]).removesuffix(".0"))
        for row in generators
    }
    models = read_csv(PACKAGE / "dynamic" / "dynamic_models.csv")
    model_keys = [
        (
            int(row["bus_number"]),
            row["model_type"].upper(),
            str(row["unit_number"]).removesuffix(".0"),
        )
        for row in models
    ]
    checks["dynamic_model_count"] = len(models)
    checks["dynamic_model_keys_unique"] = len(model_keys) == len(set(model_keys))
    checks["dynamic_models_join_static_generators"] = all(
        (bus, unit) in generator_keys for bus, _model, unit in model_keys
    )
    checks["legacy_columns_present"] = any(
        "legacy" in field.lower() for field in generators[0]
    )

    parameters = [
        row
        for row in read_csv(PACKAGE / "dynamic" / "dynamic_parameters.csv")
        if row["source_format"] == "dyr"
    ]
    by_model = {}
    for row in parameters:
        by_model.setdefault(int(row["dynamic_model_id"]), []).append(row)
    checks["dyr_parameter_model_coverage"] = len(by_model) == len(models)
    checks["dyr_parameter_counts_match"] = all(
        len(by_model[int(row["dynamic_model_id"])]) == int(row["parameter_count"])
        for row in models
    )

    with zipfile.ZipFile(ARCHIVE) as archive:
        source_dyr = archive.read(DYR_MEMBER).decode("latin1")
    reconstructed_path = PACKAGE / "andes" / "input" / "activsg2000_from_dynamic_csv.dyr"
    source_records = parse_dyr(source_dyr)
    rebuilt_records = parse_dyr(reconstructed_path.read_text(encoding="utf-8"))
    semantic_match = len(source_records) == len(rebuilt_records)
    max_difference = 0.0
    if semantic_match:
        for source, rebuilt in zip(source_records, rebuilt_records):
            if source[:3] != rebuilt[:3] or len(source[3]) != len(rebuilt[3]):
                semantic_match = False
                break
            for left, right in zip(source[3], rebuilt[3]):
                if not equal_value(left, right):
                    semantic_match = False
                    break
                try:
                    max_difference = max(max_difference, abs(float(left) - float(right)))
                except ValueError:
                    pass
            if not semantic_match:
                break
    checks["source_dyr_records"] = len(source_records)
    checks["reconstructed_dyr_records"] = len(rebuilt_records)
    checks["semantic_dyr_round_trip_match"] = semantic_match
    checks["max_numeric_round_trip_difference"] = max_difference

    checks["all_checks_pass"] = (
        not manifest_errors
        and checks["source_case_consistent"]
        and checks["dynamic_model_count"] == 2223
        and checks["dynamic_model_keys_unique"]
        and checks["dynamic_models_join_static_generators"]
        and not checks["legacy_columns_present"]
        and checks["dyr_parameter_model_coverage"]
        and checks["dyr_parameter_counts_match"]
        and checks["semantic_dyr_round_trip_match"]
    )
    output = PACKAGE / "metadata" / "package_validation.json"
    output.write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(checks, indent=2))
    if not checks["all_checks_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
