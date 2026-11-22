# Texas2k Series24 Case 1 Matched CSV Package

Every static and dynamic table in this folder originates from Texas2k Series24 Case 1 2016 Summer Peak in `Texas2k_series24_cases_with_dynamics.zip`. No legacy ACTIVSg2000 dynamic or geographic table is included.

## Contents

- `static/`: Case 1 buses, generators, branches, loads, fixed shunts, areas, zones, substations, and inter-area transfers.
- `dynamic/`: all 2,223 Case 1 DYR model records, source-specific parameters, complete AUX fields, validation, and unmatched-source diagnostics.
- `metadata/source_case.csv`: exact archive-member names and SHA-256 checksums.
- `metadata/manifest.csv`: row counts and checksums for every delivered CSV.

The DYR file is authoritative for the executable dynamic model inventory. DYD and AUX contain additional PowerWorld-specific records, so their counts are retained and audited rather than forced to equal DYR counts.

## ANDES 2.0.0 compatibility

The matched package passes the source, checksum, join, and DYR round-trip validations in `metadata/package_validation.json`. ANDES AC power flow also converges.

The complete 2,223-record DYR does not import unchanged in ANDES 2.0.0 because PSS2A is unsupported and the built-in WTARA1/WTPTA1/WTTQA1 mappings cannot resolve their renewable-governor dependency. An explicitly reduced 1,626-record compatibility input imports and solves AC power flow, but dynamic initialization still reports nonzero ESST1A/ESST4B controller residuals. These are simulator compatibility results; they do not indicate that the matched CSV conversion lost or mixed source records.
