# Complete ACTIVSg2000 CSV Package

This folder combines complete AC static tables with the normalized dynamic CSV tables created from the supplied ACTIVSg2000 DYR, DYD, and AUX files.

## Folder structure

- `static/` contains buses, generators, branches, loads, fixed shunts, areas, zones, substations, and interfaces.
- `dynamic/` contains model identities, source-specific parameters, auxiliary dynamic records, and cross-format validation.
- `metadata/manifest.csv` records row counts, file sizes, checksums, and source provenance.
- `metadata/compatibility_report.csv` records the differences between the original cleaned snapshot and the complete AC source.
- `tools/` contains the reproducible conversion and CSV-native simulation scripts.
- `andes/input/` contains ANDES inputs reconstructed from the package CSVs.
- `andes/output/` contains import, power-flow, initialization, and diagnostic TDS results.

## Static source

The complete AC tables are extracted from the MATPOWER file for Texas2k Series24 Case 1 2016 Summer Peak in `Texas2k_series24_cases_with_dynamics.zip`. The Texas A&M dataset description states that this case uses the original ACTIVSg2000 power flow.

The complete static tables include reactive load and generation, voltage magnitudes and angles, generator voltage setpoints and reactive limits, branch charging, transformer ratios and phase shifts, AC branch flows, ratings, shunts, areas, zones, and generator costs. The generator table also preserves the RAW source impedance, step-up transformer, regulating-bus, ownership, and wind-control fields needed for dynamic-model reconstruction.

## Dynamic source

The dynamic tables are the normalized legacy ACTIVSg2000 models supplied as:

- `ACTIVSg2000_dynamics.dyr`
- `ACTIVSg2000_dynamics.dyd`
- `ACTIVSg2000_dynamics.AUX`

They contain 1,739 matching model instances across all three formats. The Series24 Case 1 DYR in the archive is a newer improved-dynamics version with 2,223 records, including inverter-based resource models. The two dynamic versions must not be treated as byte-identical or combined into one model set.

## Compatibility warning

The existing cleaned and complete static tables have identical bus numbers and real loads, but their saved voltage angles and several dispatch values differ. They are separate solved-state snapshots. Use all state variables from one version during AC initialization rather than mixing angles, voltages, real power, and reactive power across versions.

The script `tools/build_andes_inputs_from_csv.py` reconstructs a MATPOWER case, a native ANDES workbook, and a DYR file from these CSVs. The workbook is necessary because ANDES's MATPOWER reader does not preserve generator unit IDs used for DYR matching.

`tools/run_andes_csv_simulation.py` performs the full import and initialization audit. In the current test, all 1,739 records imported and AC power flow converged, but the complete legacy controller set did not initialize against the Series24 operating point. The script therefore also produces an explicitly labeled machine-only diagnostic with 435 synchronous machines and 1,304 omitted controller records. Those reduced results are not a validated full-control transient-stability study.

Run both scripts with ANDES 2.0.0 in the `ercot-andes` Python 3.11 environment:

```bash
conda run -n ercot-andes python complete_csv_package/tools/build_andes_inputs_from_csv.py
conda run -n ercot-andes python complete_csv_package/tools/run_andes_csv_simulation.py
```

## Generator limits

The exported MATPOWER `PMAX` and `PMIN` fields are preserved as `maximum_real_power_mw` and `minimum_real_power_mw`. The final standard MATPOWER generator field is preserved as `area_participation_factor`; in this PowerWorld export it often resembles nameplate capacity rather than a normalized participation factor. The original cleaned `generators.csv` capacity remains traceable through `legacy_cleaned_generator_id` and the source workspace files.
