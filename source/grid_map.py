"""
grid_map.py: how do we turn the five checked tables into everything the map shows?

Where it sits in the pipeline:
    network.py saves the five CSVs  ->  grid_map.py  ->  output/grid_map.json  ->  output/grid_map.html
    This is the file you run after network.py: python source/grid_map.py (from the grid-model folder).
    The full rebuild is: python source/network.py && python source/grid_map.py
    The page itself (how the map looks) lives in web/grid_map/; after changing it, run npm run build once.

Reads:
    the five CSVs in INPUT_FOLDER (Section 1; data/processed/ unless another folder is passed):
    substations.csv, buses.csv, branches.csv, generators.csv, interfaces.csv
    web/grid_map/built/index.html, the empty page that npm run build makes (Section 11)
    It never imports read_files.py, build_tables.py or network.py: the map depends only on files on disk.

Writes:
    output/grid_map.json, the map data (nothing at all if any check fails)
    output/grid_map.html, the finished map: the page with the data inside, one file that opens anywhere

-----------------------------------------------------------------------------------------------------------------

main(input_folder, output_folder, page_folder)   Section 13: runs when you run this file
├── read_tables(input_folder)                Step 1, Section 2              + 1 check
├── place_branches(...)                      Step 2, Section 3              + 5 checks
├── place_generators(...)                    Step 2, Section 4              + 1 check
├── build_substation_markers(...)            Step 3, Section 5              + 8 checks
├── build_corridors(...)                     Step 3, Section 6              + 8 checks
├── build_generator_markers(...)             Step 3, Section 7              + 3 checks
├── find_area_ties(...)                      Step 3, Section 8              + 2 checks
├── build_summary(...)                       Step 3, Section 9              + 2 checks
├── stop_if_any_failed()                     Step 3, from checks.py         stops here on any ✗
├── write_map_data(map_data, output_folder)  Step 4, Section 10             + 2 read-back checks
├── stop_if_any_failed()                     Step 4, from checks.py         exit code 1 if the read-back failed
├── build_page(page_folder, output_folder)   Step 5, Section 11             + 4 checks
├── stop_if_any_failed()                     Step 5, from checks.py         a broken page is never written
└── write_page(page_text, output_folder)     Step 5, Section 12
        └── every section's checks go through check() from checks.py
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from checks import check, stop_if_any_failed





# SECTION 1 - WHERE THE TABLES COME FROM AND WHERE THE MAP DATA GOES ---------------------
# Built from this script's own location, like OUTPUT_FOLDER in network.py, so the command works
# from any folder. Its own line, not an import from read_files.py, so the map needs no raw-file code.
# main() uses these folders unless a test (or, later, a scenario) passes its own.
# PAGE_FOLDER holds the page's code; npm run build leaves the empty page in its built/ folder.
GRID_MODEL_FOLDER = Path(__file__).resolve().parents[1]

INPUT_FOLDER = GRID_MODEL_FOLDER / "data" / "processed"
OUTPUT_FOLDER = GRID_MODEL_FOLDER / "output"
PAGE_FOLDER = GRID_MODEL_FOLDER / "web" / "grid_map"
REFERENCE_HUB_FOLDER = GRID_MODEL_FOLDER / "ERCOT-24h-Optimization" / "reference_hub_results"
CONTINGENCY_RESULTS_FOLDER = GRID_MODEL_FOLDER / "ERCOT-24h-Optimization" / "line_contingency_results"





# SECTION 2 - READING THE FIVE TABLES ----------------------------------------------------
def read_tables(input_folder):
    """
    What:   Reads the five CSVs that network.py saved, one table per file.
    Input:  input_folder  the folder holding the CSVs (INPUT_FOLDER, unless a test passes another)
    Output: dictionary of the five tables, keyed "substations", "buses", "branches", "generators",
            "interfaces" (the same keys as in network.py), with 1,250 · 2,000 · 3,206 · 544 · 16 rows.
            Prints one check line.
    Why:    The only place that touches the CSVs, so the map depends on nothing but these files.
            A wrong or half-written folder is caught here, before any map piece is built.
    """

    # Step 1: Read each file under its table name (CSVs keep the types: IDs whole numbers, flags True/False)
    table_names = ["substations", "buses", "branches", "generators", "interfaces"]
    tables = {}
    for name in table_names:
        file_path = input_folder / f"{name}.csv"
        tables[name] = pd.read_csv(file_path)

    # Step 2: Check the size of each table
    rows_per_table = {}
    for name in tables:
        rows_per_table[name] = len(tables[name])
    check("rows per table", rows_per_table,
          {"substations": 1250, "buses": 2000, "branches": 3206, "generators": 544, "interfaces": 16})

    return tables


def read_reference_hub(reference_folder, contingency_folder, buses):
    """Read map-ready PTDF/LODF results and the complete simulation branch table."""
    branch_path = reference_folder / "line_shift_factors.csv"
    ranking_path = reference_folder / "outage_ranking.csv"
    metadata_path = reference_folder / "reference_hub.json"
    if not (branch_path.exists() and ranking_path.exists() and metadata_path.exists()):
        return None

    branches = pd.read_csv(branch_path)
    ranking = pd.read_csv(ranking_path)
    metadata = json.loads(metadata_path.read_text())
    comparison_path = contingency_folder / "contingency_comparison.csv"
    if comparison_path.exists():
        comparison = pd.read_csv(comparison_path)
        result_columns = ["branch_id", "status", "daily_cost_change_usd", "daily_cost_change_pct", "error"]
        ranking = ranking.merge(comparison[result_columns], on="branch_id", how="left")

    top = ranking.loc[ranking["screen_rank"].notna()].nsmallest(10, "screen_rank")
    top_columns = [
        "screen_rank", "branch_id", "branch_name", "predicted_max_loading_pct",
        "predicted_total_overload_mw", "overloaded_branch_count",
        "worst_monitored_branch_id", "worst_monitored_branch_name",
    ]
    for optional in ["status", "daily_cost_change_usd", "daily_cost_change_pct", "error"]:
        if optional in top.columns:
            top_columns.append(optional)
    metadata["top_outages"] = json.loads(top[top_columns].to_json(orient="records"))

    bus_lookup = buses.set_index("bus_number")
    for key in ["reference_hub", "study_injection"]:
        bus_number = metadata[key]["bus_number"]
        row = bus_lookup.loc[bus_number]
        metadata[key].update(
            substation_id=int(row["substation_id"]),
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            area=str(row["area"]),
        )

    return {"branches": branches, "metadata": metadata}





# SECTION 3 - WHERE EACH BRANCH SITS -----------------------------------------------------
def place_branches(branches, buses):
    """
    What:   Adds to each branch where its two ends sit (substation, voltage, area), whether it stays
            inside one substation, and whether it crosses an area border.
    Input:  branches  the branches table (3,206 rows)
            buses     the buses table (2,000 rows), to look up each end's bus
    Output: a copy of branches with 9 more columns: from_substation, to_substation, from_voltage_kv,
            to_voltage_kv, voltage_kv, from_area_id, to_area_id, is_internal, is_tie.
            Prints 5 check lines.
    Why:    Every map piece asks "where does this branch sit?". Answering it once, per branch,
            leaves the later sections with only grouping and counting.
    """

    # Step 1: Three lookups by bus number (only the buses table knows substation, voltage and area)
    substation_lookup = buses.set_index("bus_number")["substation_id"]
    voltage_lookup = buses.set_index("bus_number")["voltage_kv"]
    area_lookup = buses.set_index("bus_number")["area_id"]

    # Step 2: Look up both ends (on a copy, so the table read from the CSV stays as it was)
    placed_branches = branches.copy()
    placed_branches["from_substation"] = placed_branches["from_bus_number"].map(substation_lookup)
    placed_branches["to_substation"] = placed_branches["to_bus_number"].map(substation_lookup)
    placed_branches["from_voltage_kv"] = placed_branches["from_bus_number"].map(voltage_lookup)
    placed_branches["to_voltage_kv"] = placed_branches["to_bus_number"].map(voltage_lookup)
    placed_branches["from_area_id"] = placed_branches["from_bus_number"].map(area_lookup)
    placed_branches["to_area_id"] = placed_branches["to_bus_number"].map(area_lookup)

    # Step 3: A branch's voltage is its higher end (both ends are equal on a line; a transformer's high side)
    placed_branches["voltage_kv"] = np.maximum(placed_branches["from_voltage_kv"],
                                               placed_branches["to_voltage_kv"])

    # Step 4: Inside one substation (drawn in its popup), and across an area border (a tie)
    placed_branches["is_internal"] = placed_branches["from_substation"] == placed_branches["to_substation"]
    placed_branches["is_tie"] = placed_branches["from_area_id"] != placed_branches["to_area_id"]

    # Step 5: Check if all internal branches are transformers; only one transformer is not internal
    internal_branches = placed_branches[placed_branches["is_internal"] == True]
    between_branches = placed_branches[placed_branches["is_internal"] == False]
    check("branches inside one substation", len(internal_branches), 860)

    internal_per_type = internal_branches["branch_type"].value_counts()
    check("branches inside one substation, per type", internal_per_type.to_dict(), {"transformer": 860})

    between_per_type = between_branches["branch_type"].value_counts()
    expected_between = {"line": 2359, "transformer": 1} if len(placed_branches) == 3220 else {"line": 2345, "transformer": 1}
    check("branches between substations, per type", between_per_type.to_dict(), expected_between)

    between_transformers = between_branches[between_branches["branch_type"] == "transformer"]
    check("transformers between substations (drawn as lines)",
          between_transformers["branch_name"].tolist(), ["7161-7292 ckt 1"])

    expected_ties = 137 if len(placed_branches) == 3220 else 131
    check("ties (the two ends in different areas)", placed_branches["is_tie"].sum(), expected_ties)

    return placed_branches





# SECTION 4 - WHERE EACH GENERATOR SITS --------------------------------------------------
def place_generators(generators, buses):
    """
    What:   Adds to each generating unit the substation, area and coordinates of its bus.
    Input:  generators  the generators table (544 rows)
            buses       the buses table (2,000 rows), to look up each unit's bus
    Output: a copy of generators with 4 more columns: substation_id, area, latitude, longitude.
            Prints 1 check line.
    Why:    Substation popups, generator markers and capacity by area all need a unit's place;
            looking it up once here leaves Sections 5, 7 and 9 with only grouping and adding.
    """

    # Step 1: Four lookups by bus number (a bus carries its substation's coordinates)
    substation_lookup = buses.set_index("bus_number")["substation_id"]
    area_lookup = buses.set_index("bus_number")["area"]
    latitude_lookup = buses.set_index("bus_number")["latitude"]
    longitude_lookup = buses.set_index("bus_number")["longitude"]

    # Step 2: Look up each unit's bus (on a copy, so the table read from the CSV stays as it was)
    placed_generators = generators.copy()
    placed_generators["substation_id"] = placed_generators["bus_number"].map(substation_lookup)
    placed_generators["area"] = placed_generators["bus_number"].map(area_lookup)
    placed_generators["latitude"] = placed_generators["bus_number"].map(latitude_lookup)
    placed_generators["longitude"] = placed_generators["bus_number"].map(longitude_lookup)

    # Step 3: Check every unit found its bus (a bus missing from the buses table leaves an empty cell)
    missing_substation = placed_generators["substation_id"].isna()
    check("units without a substation", missing_substation.sum(), 0)

    return placed_generators





# SECTION 5 - ONE MARKER PER SUBSTATION --------------------------------------------------
def build_substation_markers(substations, buses, placed_branches, placed_generators):
    """
    What:   Builds one map marker per substation: where it is, its area and zone, and the
            buses, transformers and generating units inside it (for its popup).
    Input:  substations        the substations table (1,250 rows)
            buses              the buses table (2,000 rows)
            placed_branches    branches with their substations, from place_branches() (Section 3)
            placed_generators  units with their substation, from place_generators() (Section 4)
    Output: a list of 1,250 dictionaries, one per substation:
                {id, name, latitude, longitude, area, zone, voltages_kv, has_transformer,
                 buses: [...], transformers: [...], generators: [...]}
            266 have a transformer inside (drawn as a square). Prints 8 check lines.
    Why:    The substation is the map's point. Everything inside it is listed in its popup,
            so the page never has to look anything up.
    """

    # Step 1: Check each substation lies in one area and one zone (the marker takes them from its first bus)
    areas_per_substation = buses.groupby("substation_id")["area"].nunique()
    in_several_areas = areas_per_substation > 1
    check("substations in more than one area", in_several_areas.sum(), 0)

    zones_per_substation = buses.groupby("substation_id")["zone"].nunique()
    in_several_zones = zones_per_substation > 1
    check("substations in more than one zone", in_several_zones.sum(), 0)

    # Step 2: Keep the transformers inside a substation (the branches listed in popups, not drawn as lines)
    is_internal_transformer = ((placed_branches["is_internal"] == True)
                               & (placed_branches["branch_type"] == "transformer"))
    internal_transformers = placed_branches[is_internal_transformer]

    # Step 3: One dictionary per substation (to_dict("records") gives plain Python values, ready for JSON)
    markers = []
    for substation in substations.to_dict("records"):
        substation_id = substation["substation_id"]

        its_buses = buses[buses["substation_id"] == substation_id]
        its_transformers = internal_transformers[internal_transformers["from_substation"] == substation_id]
        its_units = placed_generators[placed_generators["substation_id"] == substation_id]

        voltages_kv = its_buses["voltage_kv"].unique().tolist()
        voltages_kv = sorted(voltages_kv, reverse=True)

        marker = {
            "id": substation_id,
            "name": substation["substation_name"],
            "latitude": substation["latitude"],
            "longitude": substation["longitude"],
            "area": its_buses["area"].iloc[0],
            "zone": its_buses["zone"].iloc[0],
            "voltages_kv": voltages_kv,
            "has_transformer": len(its_transformers) > 0,
            "buses": its_buses[["bus_number", "bus_name", "voltage_kv"]].to_dict("records"),
            "transformers": its_transformers[["branch_name", "from_voltage_kv", "to_voltage_kv",
                                              "rating_mw"]].to_dict("records"),
            "generators": its_units[["generator_id", "unit_number", "fuel",
                                     "max_output_mw"]].to_dict("records"),
        }
        markers.append(marker)

    # Step 4: Check against PLAN.md 6.2 and 8.2 (a table of the markers makes counting easy)
    marker_table = pd.DataFrame(markers)
    check("substation markers", len(marker_table), 1250)
    check("markers with a transformer inside (squares)", marker_table["has_transformer"].sum(), 266)
    check("lowest marker latitude", marker_table["latitude"].min(), 25.9131)
    check("highest marker latitude", marker_table["latitude"].max(), 35.830763)
    check("lowest marker longitude (farthest west)", marker_table["longitude"].min(), -104.624514)
    check("highest marker longitude (farthest east)", marker_table["longitude"].max(), -94.367277)

    return markers





# SECTION 6 - ONE CORRIDOR PER PAIR OF SUBSTATIONS ---------------------------------------
def build_corridors(placed_branches, substations, interfaces):
    """
    What:   Groups the branches between substations into corridors: one line on the map per
            pair of substations, however many circuits run between them.
    Input:  placed_branches  branches with their substations, voltage, areas and tie flag (Section 3)
            substations      the substations table, for the coordinates and names of both ends
            interfaces       the interfaces (flowgates) table, to name the flowgate a tie belongs to
    Output: a list of 1,890 dictionaries, one per corridor:
                {from_substation, to_substation, from_name, to_name, coordinates, voltage_kv,
                 voltages_kv, circuit_count, total_rating_mw, is_tie, flowgate_name, circuits: [...]}
            flowgate_name is empty (null in the JSON) for the 1,764 corridors that are not ties.
            Prints 8 check lines.
    Why:    Parallel circuits share both end points, so drawn one by one they would sit exactly
            on top of each other. A corridor is drawn once, colored by its highest voltage, and
            its popup lists every circuit with its own kV (27 corridors mix two voltages).
            The names are looked up here so the page never has to look anything up.
    """

    # Step 1: Keep the branches drawn as lines (between two substations: 2,346)
    between_branches = placed_branches[placed_branches["is_internal"] == False].copy()

    # Step 2: Name each pair the same way in both directions (smaller ID first: 12-40 and 40-12 are one corridor)
    between_branches["first_substation"] = np.minimum(between_branches["from_substation"],
                                                      between_branches["to_substation"])
    between_branches["second_substation"] = np.maximum(between_branches["from_substation"],
                                                       between_branches["to_substation"])

    # Step 3: Three lookups by substation, for the coordinates and names of both ends
    latitude_lookup = substations.set_index("substation_id")["latitude"]
    longitude_lookup = substations.set_index("substation_id")["longitude"]
    name_lookup = substations.set_index("substation_id")["substation_name"]

    # Step 4: One lookup from a pair of areas to its flowgate's name (smaller area ID first, as in Section 8)
    flowgate_lookup = {}
    for interface in interfaces.to_dict("records"):
        first_area_id = min(interface["from_area_id"], interface["to_area_id"])
        second_area_id = max(interface["from_area_id"], interface["to_area_id"])
        flowgate_lookup[(first_area_id, second_area_id)] = interface["interface_name"]

    # Step 5: One dictionary per pair (int / float / bool turn pandas' numbers into plain Python ones for JSON)
    corridors = []
    for pair, circuits in between_branches.groupby(["first_substation", "second_substation"]):
        first_substation = int(pair[0])
        second_substation = int(pair[1])

        first_end = [float(latitude_lookup[first_substation]), float(longitude_lookup[first_substation])]
        second_end = [float(latitude_lookup[second_substation]), float(longitude_lookup[second_substation])]

        voltages_kv = circuits["voltage_kv"].unique().tolist()
        voltages_kv = sorted(voltages_kv, reverse=True)

        # A tie corridor belongs to the flowgate between its two areas (all its circuits join the same two)
        is_tie = bool(circuits["is_tie"].any())
        flowgate_name = None
        if is_tie:
            first_circuit = circuits.iloc[0]
            first_area_id = int(min(first_circuit["from_area_id"], first_circuit["to_area_id"]))
            second_area_id = int(max(first_circuit["from_area_id"], first_circuit["to_area_id"]))
            flowgate_name = flowgate_lookup.get((first_area_id, second_area_id))

        max_abs_ptdf_index = circuits["abs_ptdf"].idxmax() if "abs_ptdf" in circuits else None
        corridor = {
            "from_substation": first_substation,
            "to_substation": second_substation,
            "from_name": name_lookup[first_substation],
            "to_name": name_lookup[second_substation],
            "coordinates": [first_end, second_end],
            "voltage_kv": voltages_kv[0],
            "voltages_kv": voltages_kv,
            "circuit_count": len(circuits),
            "total_rating_mw": round(float(circuits["rating_mw"].sum()), 2),
            "is_tie": is_tie,
            "flowgate_name": flowgate_name,
            "ptdf": float(circuits.loc[max_abs_ptdf_index, "ptdf"]) if max_abs_ptdf_index is not None else None,
            "max_abs_ptdf": float(circuits["abs_ptdf"].max()) if "abs_ptdf" in circuits else None,
            "best_outage_rank": int(circuits["screen_rank"].min()) if "screen_rank" in circuits and circuits["screen_rank"].notna().any() else None,
            "predicted_max_loading_pct": float(circuits["predicted_max_loading_pct"].max()) if "predicted_max_loading_pct" in circuits and circuits["predicted_max_loading_pct"].notna().any() else None,
            "circuits": json.loads(circuits[[
                "branch_id", "branch_name", "voltage_kv", "branch_type", "rating_mw", "reactance_pu",
                "baseline_flow_mw", "baseline_loading_pct", "ptdf", "screen_rank", "islanding",
                "predicted_max_loading_pct", "predicted_total_overload_mw",
            ]].to_json(orient="records")) if "ptdf" in circuits else circuits[[
                "branch_name", "voltage_kv", "branch_type", "rating_mw", "reactance_pu"
            ]].to_dict("records"),
        }
        corridors.append(corridor)

    # Step 6: Check against PLAN.md 6.2 (a table of the corridors makes counting easy)
    corridor_table = pd.DataFrame(corridors)
    complete_case = len(placed_branches) == 3220
    check("corridors", len(corridor_table), 1899 if complete_case else 1890)

    corridors_per_circuit_count = corridor_table["circuit_count"].value_counts()
    expected_counts = ({1: 1540, 2: 294, 3: 43, 4: 15, 5: 4, 6: 1, 8: 1, 9: 1}
                       if complete_case else {1: 1535, 2: 291, 3: 42, 4: 15, 5: 4, 6: 1, 8: 1, 9: 1})
    check("corridors per number of circuits", corridors_per_circuit_count.to_dict(), expected_counts)
    check("circuits in all corridors", corridor_table["circuit_count"].sum(), 2360 if complete_case else 2346)

    # Step 7: Check the mixed-voltage corridors, labelled lowest voltage first, e.g. "115+230"
    mix_labels = []
    for voltages_kv in corridor_table["voltages_kv"]:
        if len(voltages_kv) > 1:
            voltage_texts = []
            for voltage in sorted(voltages_kv):
                voltage_texts.append(f"{voltage:g}")
            mix_labels.append("+".join(voltage_texts))

    check("corridors mixing voltages", len(mix_labels), 29 if complete_case else 27)
    corridors_per_mix = pd.Series(mix_labels).value_counts()
    expected_mixes = ({"115+230": 11, "230+500": 11, "115+500": 4, "161+230": 1, "161+500": 1, "115+161": 1}
                      if complete_case else {"115+230": 11, "230+500": 9, "115+500": 4, "161+230": 1, "161+500": 1, "115+161": 1})
    check("corridors per voltage mix", corridors_per_mix.to_dict(), expected_mixes)

    check("corridors that cross an area border (ties)", corridor_table["is_tie"].sum(), 130 if complete_case else 126)

    # Step 8: Check the names for the page: every end named; every tie corridor under its flowgate
    # (fewer than the 131 ties per flowgate in Section 8 where parallel circuits share one corridor)
    ends_without_name = corridor_table["from_name"].isna().sum() + corridor_table["to_name"].isna().sum()
    check("corridor ends without a name", ends_without_name, 0)

    tie_corridors_per_flowgate = corridor_table["flowgate_name"].value_counts()
    expected_flowgate_corridors = (
        {"Far West-North": 3, "Far West-West": 13, "North-West": 4, "North-North Central": 23,
         "South-West": 4, "South-South Central": 15, "North Central-West": 8,
         "North Central-South Central": 6, "South Central-West": 10, "Coast-South": 4,
         "Coast-South Central": 11, "Coast-East": 8, "East-North": 1, "East-North Central": 13,
         "East-South Central": 6}
        if complete_case else
        {"Far West-North": 3, "Far West-West": 13, "North-West": 4, "North-North Central": 22,
         "South-West": 4, "South-South Central": 15, "North Central-West": 8,
         "North Central-South Central": 6, "South Central-West": 9, "Coast-South": 4,
         "Coast-South Central": 11, "Coast-East": 7, "East-North": 1, "East-North Central": 13,
         "East-South Central": 6}
    )
    check("tie corridors per flowgate", tie_corridors_per_flowgate.to_dict(), expected_flowgate_corridors)

    return corridors





# SECTION 7 - ONE GENERATOR MARKER PER SUBSTATION AND FUEL -------------------------------
def build_generator_markers(placed_generators, substations):
    """
    What:   Groups the generating units by substation and fuel: one marker per group, with its
            capacity and number of units.
    Input:  placed_generators  units with their substation and coordinates, from place_generators() (Section 4)
            substations        the substations table, for the name shown in the popup
    Output: a list of 188 dictionaries, one per (substation, fuel):
                {substation_id, substation_name, fuel, capacity_mw, unit_count, latitude, longitude}
            Prints 3 check lines.
    Why:    544 units sit at only 188 substations (up to 13 at one), so one marker per unit would
            stack them. The page sizes each marker by capacity and colors it by fuel.
    """

    # Step 1: One lookup by substation, for the name shown in the popup
    name_lookup = substations.set_index("substation_id")["substation_name"]

    # Step 2: One dictionary per (substation, fuel) group (int / float turn pandas' numbers into plain Python ones)
    generator_groups = []
    for group_key, units in placed_generators.groupby(["substation_id", "fuel"]):
        substation_id = int(group_key[0])
        fuel = group_key[1]

        group = {
            "substation_id": substation_id,
            "substation_name": name_lookup[substation_id],
            "fuel": fuel,
            "capacity_mw": round(float(units["max_output_mw"].sum()), 2),
            "unit_count": len(units),
            "latitude": float(units["latitude"].iloc[0]),
            "longitude": float(units["longitude"].iloc[0]),
        }
        generator_groups.append(group)

    # Step 3: Check against PLAN.md 6.2 (as many groups as substations: one fuel per generating substation)
    group_table = pd.DataFrame(generator_groups)
    check("generator groups (substation, fuel)", len(group_table), 188)
    check("substations with generators", group_table["substation_id"].nunique(), 188)

    total_capacity = round(group_table["capacity_mw"].sum())
    check("capacity in all groups (MW)", total_capacity, 99410)

    return generator_groups





# SECTION 8 - THE TIES BEHIND EACH FLOWGATE ----------------------------------------------
def find_area_ties(placed_branches, interfaces):
    """
    What:   Assigns each tie (a branch between two areas) to the flowgate between the same two
            areas, and counts the ties per flowgate.
    Input:  placed_branches  branches with their areas and tie flag, from place_branches() (Section 3)
            interfaces       the interfaces (flowgates) table (16 rows)
    Output: a list of 16 dictionaries, one per flowgate:
                {interface_name, from_area, to_area, limit_mw, tie_count}
            Prints 2 check lines.
    Why:    A flowgate limits the total flow on all ties between two areas, so the map shows its
            limit next to how many circuits share it. North Central-South has a limit but 0 ties.
    """

    # Step 1: Keep the ties (the two ends in different areas: 131)
    ties = placed_branches[placed_branches["is_tie"] == True].copy()

    # Step 2: Name each area pair the same way in both directions (smaller ID first, as in Section 6)
    ties["first_area_id"] = np.minimum(ties["from_area_id"], ties["to_area_id"])
    ties["second_area_id"] = np.maximum(ties["from_area_id"], ties["to_area_id"])

    # Step 3: One dictionary per flowgate, counting the ties between its two areas
    flowgates = []
    ties_assigned = 0
    for interface in interfaces.to_dict("records"):
        first_area_id = min(interface["from_area_id"], interface["to_area_id"])
        second_area_id = max(interface["from_area_id"], interface["to_area_id"])

        is_between_these_areas = ((ties["first_area_id"] == first_area_id)
                                  & (ties["second_area_id"] == second_area_id))
        its_ties = ties[is_between_these_areas]
        ties_assigned = ties_assigned + len(its_ties)

        flowgate = {
            "interface_name": interface["interface_name"],
            "from_area": interface["from_area"],
            "to_area": interface["to_area"],
            "limit_mw": interface["limit_mw"],
            "tie_count": len(its_ties),
        }
        flowgates.append(flowgate)

    # Step 4: Check against PLAN.md 8.2 (every tie lands in exactly one flowgate)
    flowgate_table = pd.DataFrame(flowgates)
    ties_per_flowgate = flowgate_table.set_index("interface_name")["tie_count"]
    complete_case = len(placed_branches) == 3220
    expected_ties = (
        {"Far West-North": 3, "Far West-West": 14, "North-West": 4, "North-North Central": 23,
         "South-West": 4, "South-South Central": 15, "North Central-West": 11,
         "North Central-South": 0, "North Central-South Central": 6, "South Central-West": 10,
         "Coast-South": 6, "Coast-South Central": 12, "Coast-East": 8, "East-North": 1,
         "East-North Central": 13, "East-South Central": 6}
        if complete_case else
        {"Far West-North": 3, "Far West-West": 14, "North-West": 4, "North-North Central": 22,
         "South-West": 4, "South-South Central": 15, "North Central-West": 10,
         "North Central-South": 0, "North Central-South Central": 6, "South Central-West": 9,
         "Coast-South": 6, "Coast-South Central": 11, "Coast-East": 7, "East-North": 1,
         "East-North Central": 13, "East-South Central": 6}
    )
    check("ties per flowgate", ties_per_flowgate.to_dict(), expected_ties)
    check("ties assigned to a flowgate", ties_assigned, 136 if complete_case else 131)

    return flowgates





# SECTION 9 - THE NUMBERS FOR THE SIDE PANEL ---------------------------------------------
def build_summary(tables, placed_generators, corridors, generator_groups, flowgates):
    """
    What:   Collects the totals the side panel shows: counts, capacity by fuel and by area.
    Input:  tables             dictionary of the five tables, from read_tables() (Section 2)
            placed_generators  units with their area, from place_generators() (Section 4)
            corridors          the list from build_corridors() (Section 6)
            generator_groups   the list from build_generator_markers() (Section 7)
            flowgates          the list from find_area_ties() (Section 8)
    Output: one dictionary: {counts, total_capacity_mw, capacity_by_fuel, capacity_by_area},
            capacities in whole MW, largest first. Prints 2 check lines.
    Why:    The page shows these numbers as they are; it adds nothing up itself (PLAN 6.2:
            Python does every calculation).
    """

    # Step 1: Count each kind of element (the panel's "grid in numbers")
    branches_per_type = tables["branches"]["branch_type"].value_counts()

    tie_count = 0
    for flowgate in flowgates:
        tie_count = tie_count + flowgate["tie_count"]

    counts = {
        "substations": len(tables["substations"]),
        "buses": len(tables["buses"]),
        "lines": int(branches_per_type["line"]),
        "transformers": int(branches_per_type["transformer"]),
        "generating_units": len(tables["generators"]),
        "corridors": len(corridors),
        "generator_groups": len(generator_groups),
        "flowgates": len(flowgates),
        "ties": tie_count,
    }

    # Step 2: Capacity by fuel and by area (rounded to whole MW: these are sums of decimals)
    capacity_by_fuel = placed_generators.groupby("fuel")["max_output_mw"].sum()
    capacity_by_fuel = capacity_by_fuel.round().astype(int)
    capacity_by_fuel = capacity_by_fuel.sort_values(ascending=False)

    capacity_by_area = placed_generators.groupby("area")["max_output_mw"].sum()
    capacity_by_area = capacity_by_area.round().astype(int)
    capacity_by_area = capacity_by_area.sort_values(ascending=False)

    summary = {
        "counts": counts,
        "total_capacity_mw": round(placed_generators["max_output_mw"].sum()),
        "capacity_by_fuel": capacity_by_fuel.to_dict(),
        "capacity_by_area": capacity_by_area.to_dict(),
    }

    # Step 3: Check against PLAN.md 8.1 and 8.2
    check("capacity by fuel (MW)", summary["capacity_by_fuel"],
          {"gas": 63810, "coal": 14502, "wind": 12574, "nuclear": 5139, "hydro": 2603, "solar": 782})
    check("capacity by area (MW)", summary["capacity_by_area"],
          {"Far West": 5552, "North": 5936, "West": 6159, "South": 8790, "North Central": 17956,
           "South Central": 17047, "Coast": 26553, "East": 11416})

    return summary





# SECTION 10 - WRITING THE MAP DATA ------------------------------------------------------
def write_map_data(map_data, output_folder):
    """
    What:   Writes the map data to grid_map.json, then reads the file back and checks it holds
            what was built.
    Input:  map_data       dictionary of the five pieces: "summary", "substations", "corridors",
                           "generator_groups", "interfaces"
            output_folder  the folder to write into (OUTPUT_FOLDER, unless a test passes another)
    Output: nothing is returned. Writes <output_folder>/grid_map.json (about 1.3 MB), prints its
            size and 2 check lines.
    Why:    The page reads only this file, so it must hold everything, in a form a browser reads.
            Reading it back proves the file on disk, not just the data in memory, is complete.
    """

    # Step 1: Create the folder if it's missing
    output_folder.mkdir(parents=True, exist_ok=True)

    # Step 2: Turn the data into JSON text and write it (allow_nan=False: an empty value stops here, not in the browser)
    json_text = json.dumps(map_data, allow_nan=False)
    file_path = output_folder / "grid_map.json"
    file_path.write_text(json_text)

    size_mb = file_path.stat().st_size / 1_000_000
    print(f"  {file_path.name:<16} {size_mb:.1f} MB")

    # Step 3: Read the file back and check nothing was lost
    text_read_back = file_path.read_text()
    map_data_read_back = json.loads(text_read_back)

    items_per_list = {}
    for name in ["substations", "corridors", "generator_groups", "interfaces"]:
        items_per_list[name] = len(map_data_read_back[name])
    expected_corridors = 1899 if "reference_hub" in map_data_read_back else 1890
    check("items per list in the file", items_per_list,
          {"substations": 1250, "corridors": expected_corridors, "generator_groups": 188, "interfaces": 16})

    summary_unchanged = map_data_read_back["summary"] == map_data["summary"]
    check("summary read back unchanged", summary_unchanged, True)





# SECTION 11 - PUTTING THE DATA INTO THE PAGE --------------------------------------------
def build_page(page_folder, output_folder):
    """
    What:   Puts the map data inside the empty page, ready to be written as grid_map.html.
    Input:  page_folder    the page's folder (web/grid_map/); npm run build left the empty page
                           in its built/ folder
            output_folder  the folder holding grid_map.json (written by Section 10)
    Output: the finished page as one piece of text (about 1.7 MB). Prints 4 check lines.
    Why:    One file that opens anywhere with a double-click: the page and its data travel
            together, so nobody needs Python, Node.js or a server just to look at the map.
            Nothing is written here; main() writes the page only if these checks pass.
    """

    # Step 1: Read the empty page and the map data, both as plain text
    page_path = page_folder / "built" / "index.html"
    if not page_path.exists():
        raise FileNotFoundError(f"{page_path} is missing: run npm run build (from the grid-model folder) first")
    empty_page = page_path.read_text()
    data_text = (output_folder / "grid_map.json").read_text()

    # Step 2: Find the spot for the data: the map-data tag in web/grid_map/index.html, still holding null
    data_marker = '<script id="map-data" type="application/json">null</script>'
    check("data marker found in the built page", empty_page.count(data_marker), 1)

    # Step 3: Write "</" as "<\/" in the data (a name containing "</script>" would otherwise end the
    # data early and break the page; JSON reads "\/" as "/", so the data itself does not change)
    safe_data_text = data_text.replace("</", "<\\/")
    check('"</" left in the data after the change', safe_data_text.count("</"), 0)

    data_unchanged = json.loads(safe_data_text) == json.loads(data_text)
    check("data reads back unchanged after the change", data_unchanged, True)

    # Step 4: Swap the marker for a tag holding the data, and check the marker is gone
    data_tag = '<script id="map-data" type="application/json">' + safe_data_text + '</script>'
    finished_page = empty_page.replace(data_marker, data_tag)
    check("data marker left in the finished page", finished_page.count(data_marker), 0)

    return finished_page





# SECTION 12 - WRITING THE FINISHED PAGE -------------------------------------------------
def write_page(page_text, output_folder):
    """
    What:   Writes the finished page to grid_map.html and prints its size.
    Input:  page_text      the finished page, from build_page() (Section 11)
            output_folder  the folder to write into (OUTPUT_FOLDER, unless a test passes another)
    Output: nothing is returned. Writes <output_folder>/grid_map.html and prints, for example,
            "  grid_map.html    1.7 MB".
    Why:    Kept apart from build_page() so the stop gate sits between checking and writing,
            as in network.py: a page that failed a check never reaches output/.
    """

    # Step 1: Write the file (the folder exists already: Section 10 wrote grid_map.json into it)
    file_path = output_folder / "grid_map.html"
    file_path.write_text(page_text)

    # Step 2: Say how big it is (most of it is the data; the page's code is about 0.4 MB)
    size_mb = file_path.stat().st_size / 1_000_000
    print(f"  {file_path.name:<16} {size_mb:.1f} MB")





# SECTION 13 - RUNNING THE WHOLE MAP STEP ------------------------------------------------
def main(input_folder=INPUT_FOLDER, output_folder=OUTPUT_FOLDER, page_folder=PAGE_FOLDER,
         reference_folder=REFERENCE_HUB_FOLDER, contingency_folder=CONTINGENCY_RESULTS_FOLDER):
    """
    What:   Reads the five tables, builds every piece of the map, checks them, writes
            grid_map.json, then puts it into the page and writes grid_map.html, each only if
            every check before it passed.
    Input:  input_folder   where the CSVs are: data/processed/, unless a test (or a scenario) passes another
            output_folder  where the JSON and the page go: output/, unless a test passes another
            page_folder    the page's folder: web/grid_map/, unless a test passes another
    Output: nothing is returned. Prints the five step headings, the 36 ✓ lines and the two written files.
            On any ✗, stops the program (exit code 1) before the next file is written.
    Why:    One command turns the CSVs into the finished map. The order of the calls is the recipe,
            and a stop gate sits between checking and every write, as in network.py.
    """

    # Step 1: Read the five tables
    print("Step 1 of 5: reading the five tables")
    tables = read_tables(input_folder)
    reference_hub = read_reference_hub(reference_folder, contingency_folder, tables["buses"])
    if reference_hub is not None:
        tables["branches"] = reference_hub["branches"]
        print(f"  using complete simulation topology with {len(tables['branches'])} branches")

    # Step 2: Place every branch and generating unit
    print("Step 2 of 5: placing branches and generators")
    print("Branches")
    placed_branches = place_branches(tables["branches"], tables["buses"])
    print("Generators")
    placed_generators = place_generators(tables["generators"], tables["buses"])

    # Step 3: Build the five pieces of the map, then stop here if any check failed
    print("Step 3 of 5: building the map pieces")
    print("Substation markers")
    substation_markers = build_substation_markers(tables["substations"], tables["buses"],
                                                  placed_branches, placed_generators)
    if reference_hub is not None:
        reference_substation = reference_hub["metadata"]["reference_hub"]["substation_id"]
        study_substation = reference_hub["metadata"]["study_injection"]["substation_id"]
        for marker in substation_markers:
            marker["is_reference_hub"] = marker["id"] == reference_substation
            marker["is_study_bus"] = marker["id"] == study_substation
    print("Corridors")
    corridors = build_corridors(placed_branches, tables["substations"], tables["interfaces"])
    print("Generator markers")
    generator_groups = build_generator_markers(placed_generators, tables["substations"])
    print("Flowgates")
    flowgates = find_area_ties(placed_branches, tables["interfaces"])
    print("Summary")
    summary = build_summary(tables, placed_generators, corridors, generator_groups, flowgates)
    stop_if_any_failed()

    # Step 4: Write the data file (only reached when every check passed) and read it back
    print("Step 4 of 5: writing the map data")
    map_data = {
        "summary": summary,
        "substations": substation_markers,
        "corridors": corridors,
        "generator_groups": generator_groups,
        "interfaces": flowgates,
    }
    if reference_hub is not None:
        map_data["reference_hub"] = reference_hub["metadata"]
    write_map_data(map_data, output_folder)
    stop_if_any_failed()

    # Step 5: Put the data into the page, check it, and write the finished map
    print("Step 5 of 5: building the page")
    page_text = build_page(page_folder, output_folder)
    stop_if_any_failed()
    write_page(page_text, output_folder)


# Runs main() only when this file is run (python source/grid_map.py), not when a test imports it
if __name__ == "__main__":
    main()
