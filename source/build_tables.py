"""
build_tables.py: how do we combine the .m and .aux tables into the five finished tables?

Where it sits in the pipeline (PLAN.md section 5):
    read_files.py  ->  build_tables.py  ->  checks.py  ->  network.py saves the CSVs
    network.py calls build_all_tables() from this file as its Step 2.
    The builders call check() from checks.py while both files' columns sit side by side.

Reads:
    nothing from disk. It receives `raw` (13 tables + the fuel list) from read_files.py.

Writes:
    nothing to disk. It returns one dictionary with the five finished tables:
    substations, buses, branches, generators, interfaces.

-----------------------------------------------------------------------------------------------------------------

build_all_tables(raw)                        Section 6: one call from network.py
├── build_substations(raw)                   Section 1
├── build_buses(raw)                         Section 2   + 5 agreement checks
├── build_branches(raw)                      Section 3   + 6 agreement checks
├── build_generators(raw)                    Section 4   + 1 agreement check
└── build_interfaces(raw)                    Section 5   + 1 agreement check
        └── every agreement check calls check(...) from checks.py
"""

import numpy as np                          
import pandas as pd                         

from checks import check     





# SECTION 1 - BUILDING THE SUBSTATIONS TABLE ---------------------------------------------
def build_substations(raw):
    """
    What:   Builds the substations table: one row per substation, with its name and location.
    Input:  raw  the dictionary from read_all_raw_files(); uses raw["subs_aux"]
    Output: substations, 1,250 rows x 4 columns:
                substation_id, substation_name, latitude, longitude
    Why:    Every bus and map marker is placed through its substation. Only the .aux has
            substations, so there is nothing to cross-check against the .m.
    """

    # Step 1: Extract the 4 required columns (subs_aux has 8)
    subs_aux = raw["subs_aux"]
    substations = subs_aux[["SubNum", "SubName", "Latitude", "Longitude"]]

    # Step 2: Rename to the full-word names
    substations = substations.rename(columns={
        "SubNum": "substation_id",
        "SubName": "substation_name",
        "Latitude": "latitude",
        "Longitude": "longitude",
    })

    # Step 3: Round coordinates to 6 decimals
    substations["latitude"] = substations["latitude"].round(6)
    substations["longitude"] = substations["longitude"].round(6)

    return substations





# SECTION 2 - BUILDING THE BUSES TABLE ---------------------------------------------------
def build_buses(raw):
    """
    What:   Builds the buses table: the .m buses, with names, substation, area, zone and
            location added from the .aux. Checks the fields both files have as it goes.
    Input:  raw  the dictionary from read_all_raw_files(); uses raw["buses_m"],
                 raw["buses_aux"], raw["subs_aux"], raw["area_aux"], raw["zone_aux"]
    Output: buses, 2,000 rows x 13 columns:
                bus_number, bus_name, voltage_kv, area_id, area, zone_id, zone,
                substation_id, is_slack, load_snapshot_mw, angle_snapshot_deg, latitude, longitude

            Prints 5 agreement-check lines (all expected 0).
    Why:    The .m has the electrical data (voltage, load, slack); the .aux has the names,
            the bus -> substation link and, through the substation, the location.
    """

    # Step 1: Trim the .aux tables to columns we merge
    buses_m = raw["buses_m"]
    bus_info_aux = raw["buses_aux"][["BusNum", "BusName", "SubNum", "AreaNum", "ZoneNum", "BusNomVolt"]]
    coordinates_aux = raw["subs_aux"][["SubNum", "Latitude", "Longitude"]]

    # Step 2: Merge the 3 tables (bus info by bus number, then coordinates by substation number)
    buses_with_aux_info = pd.merge(buses_m, bus_info_aux, left_on="BUS_I", right_on="BusNum",
                                   how="left", validate="one_to_one")
    buses_with_coordinates = pd.merge(buses_with_aux_info, coordinates_aux, on="SubNum",
                                      how="left", validate="many_to_one")

    # Step 3: Check the .m and .aux agree (both files' columns sit side by side only here)
    missing_bus_info = buses_with_coordinates["BusNum"].isna()
    check("buses without .aux bus info", missing_bus_info.sum(), 0)

    missing_coordinates = buses_with_coordinates["Latitude"].isna()
    check("buses without coordinates", missing_coordinates.sum(), 0)

    area_differs = buses_with_coordinates["AreaNum"] != buses_with_coordinates["BUS_AREA"]
    check("buses whose area differs between the .m and .aux", area_differs.sum(), 0)

    zone_differs = buses_with_coordinates["ZoneNum"] != buses_with_coordinates["ZONE"]
    check("buses whose zone differs between the .m and .aux", zone_differs.sum(), 0)

    voltage_gap = (buses_with_coordinates["BusNomVolt"] - buses_with_coordinates["BASE_KV"]).abs()
    voltage_differs = voltage_gap > 0.01
    check("buses whose voltage differs by more than 0.01 kV", voltage_differs.sum(), 0)

    # Step 4: Build the area and zone name lookups (number -> name; keys are already integers)
    area_lookup = raw["area_aux"].set_index("AreaNum")["AreaName"]
    zone_lookup = raw["zone_aux"].set_index("ZoneNum")["ZoneName"]

    # Step 5: Rename to the full-word names
    buses = buses_with_coordinates.rename(columns={
        "BUS_I": "bus_number",
        "BusName": "bus_name",
        "BASE_KV": "voltage_kv",
        "BUS_AREA": "area_id",
        "ZONE": "zone_id",
        "SubNum": "substation_id",
        "PD": "load_snapshot_mw",
        "VA": "angle_snapshot_deg",
        "Latitude": "latitude",
        "Longitude": "longitude",
    })

    # Step 6: Add area and zone names, and mark the slack bus (BUS_TYPE 3 = reference bus)
    buses["area"] = buses["area_id"].map(area_lookup)
    buses["zone"] = buses["zone_id"].map(zone_lookup)
    buses["is_slack"] = buses["BUS_TYPE"] == 3

    # Step 7: Round coordinates to 6 decimals
    buses["latitude"] = buses["latitude"].round(6)
    buses["longitude"] = buses["longitude"].round(6)

    # Step 8: Keep the 12 columns, in the order of PLAN.md 4.2
    buses = buses[["bus_number", "bus_name", "voltage_kv", "area_id", "area", "zone_id", "zone",
                   "substation_id", "is_slack", "load_snapshot_mw", "angle_snapshot_deg",
                   "latitude", "longitude"]]

    return buses





# SECTION 3 - BUILDING THE BRANCHES TABLE ------------------------------------------------
def build_branches(raw):
    """
    What:   Builds the branches table: the .m branches, with circuit number and line /
            transformer type added from the .aux. Checks the fields both files have as it goes.
    Input:  raw  the dictionary from read_all_raw_files(); uses raw["branches_m"],
                 raw["lines_aux"], raw["xfrms_aux"]
    Output: branches, 3,206 rows x 13 columns:
                branch_id, branch_name, from_bus_number, to_bus_number, circuit_number,
                branch_type, resistance_pu, reactance_pu, susceptance_pu, tap_ratio,
                rating_mw, in_service, flow_snapshot_mw
            Prints 6 agreement-check lines (5 expected 0, the rating differences 124).
    Why:    The .m has the electrical data (impedance, rating, status) but no circuit numbers
            and no line / transformer label. Parallel circuits (up to 9 between the same two
            buses) make this the trickiest merge: on the bus pair alone it gives 4,652 rows.
    """

    # Step 1: Trim lines and transformers to the same 7 columns (transformers call R and X "LineR:1", "LineX:1")
    lines_part = raw["lines_aux"][["BusNum", "BusNum:1", "LineCircuit", "BranchDeviceType",
                                   "LineR", "LineX", "LineAMVA"]]
    transformers_part = raw["xfrms_aux"][["BusNum", "BusNum:1", "LineCircuit", "BranchDeviceType",
                                          "LineR:1", "LineX:1", "LineAMVA"]]
    transformers_part = transformers_part.rename(columns={"LineR:1": "LineR", "LineX:1": "LineX"})

    # Step 2: Stack lines on top of transformers (ignore_index: new row labels 0 to 3,205)
    branches_aux = pd.concat([lines_part, transformers_part], ignore_index=True)

    # Step 3: Number the repeats of each bus pair on both sides (1st circuit = 0, 2nd = 1, ...)
    branches_aux = branches_aux.sort_values(["BusNum", "BusNum:1", "LineCircuit"])
    branches_aux["pair_repeat"] = branches_aux.groupby(["BusNum", "BusNum:1"]).cumcount()

    branches_m = raw["branches_m"].copy()
    branches_m["branch_id"] = branches_m.index
    branches_m["pair_repeat"] = branches_m.groupby(["F_BUS", "T_BUS"]).cumcount()

    # Step 4: Merge on (from bus, to bus, repeat number), so each circuit finds exactly one partner
    branches_merged = pd.merge(branches_m, branches_aux,
                               left_on=["F_BUS", "T_BUS", "pair_repeat"],
                               right_on=["BusNum", "BusNum:1", "pair_repeat"],
                               how="left", validate="one_to_one")

    # Step 5: Check the .m and .aux agree (both files' columns sit side by side only here)
    unmatched = branches_merged["LineCircuit"].isna()
    check("branches without an .aux match", unmatched.sum(), 0)

    order_changed = branches_merged["branch_id"] != branches_merged.index
    check("branches whose row order changed in the merge", order_changed.sum(), 0)

    is_transformer = branches_merged["BranchDeviceType"] == "Transformer"
    has_tap = branches_merged["TAP"] != 0
    type_disagrees = is_transformer != has_tap
    check("branches whose type disagrees with their tap (transformer = tap not 0)", type_disagrees.sum(), 0)

    resistance_gap = (branches_merged["BR_R"] - branches_merged["LineR"]).abs()
    resistance_differs = resistance_gap > 1e-6
    check("branches whose resistance differs by more than 1e-6 pu", resistance_differs.sum(), 0)

    reactance_gap = (branches_merged["BR_X"] - branches_merged["LineX"]).abs()
    reactance_differs = reactance_gap > 1e-6
    check("branches whose reactance differs by more than 1e-6 pu", reactance_differs.sum(), 0)

    rating_gap = (branches_merged["RATE_A"] - branches_merged["LineAMVA"]).abs()
    rating_differs = rating_gap > 0.01
    check("branches whose rating differs (informational: two releases, the .m wins)", rating_differs.sum(), 124)

    # Step 6: Rename to the full-word names (the .m's numbers win: BR_R, BR_X, RATE_A)
    branches = branches_merged.rename(columns={
        "F_BUS": "from_bus_number",
        "T_BUS": "to_bus_number",
        "LineCircuit": "circuit_number",
        "BR_R": "resistance_pu",
        "BR_X": "reactance_pu",
        "BR_B": "susceptance_pu",
        "TAP": "tap_ratio",
        "RATE_A": "rating_mw",
        "PF": "flow_snapshot_mw",
    })

    # Step 7: Add the type, the status and a readable name ("1001-1064 ckt 2")
    branches["branch_type"] = branches["BranchDeviceType"].str.lower()
    branches["in_service"] = branches["BR_STATUS"] == 1

    from_text = branches["from_bus_number"].astype(str)
    to_text = branches["to_bus_number"].astype(str)
    circuit_text = branches["circuit_number"].astype(str)
    branches["branch_name"] = from_text + "-" + to_text + " ckt " + circuit_text

    # Step 8: Keep the 13 columns
    branches = branches[["branch_id", "branch_name", "from_bus_number", "to_bus_number",
                         "circuit_number", "branch_type", "resistance_pu", "reactance_pu",
                         "susceptance_pu", "tap_ratio", "rating_mw", "in_service", "flow_snapshot_mw"]]

    return branches





# SECTION 4 - BUILDING THE GENERATORS TABLE ----------------------------------------------
def build_generators(raw):
    """
    What:   Builds the generators table: the .m units, with unit number from the .aux,
            fuel from the .m's fuel list, and cost curve from the .m's cost table.
    Input:  raw  the dictionary from read_all_raw_files(); uses raw["generators_m"],
                 raw["generator_costs_m"], raw["gen_aux"], raw["fuel_types"]
    Output: generators, 544 rows x 11 columns:
                generator_id, bus_number, unit_number, fuel, in_service, min_output_mw,
                max_output_mw, output_snapshot_mw, cost_quadratic, cost_linear, cost_fixed
            Prints 1 agreement-check line (expected 0).
    Why:    Capacity by fuel feeds the map and the model. The four inputs list the 544 units
            in the same order, so they are joined by position instead of merged.
    """

    # Step 1: Check the .aux lists the units in the .m's order (so joining by position is safe)
    generators_m = raw["generators_m"]
    gen_aux = raw["gen_aux"]

    bus_differs = gen_aux["BusNum"] != generators_m["GEN_BUS"]
    check("generators whose bus differs between the .m and .aux (row by row)", bus_differs.sum(), 0)

    # Step 2: Rename to the full-word names
    generators = generators_m.rename(columns={
        "GEN_BUS": "bus_number",
        "PG": "output_snapshot_mw",
    })

    # Step 3: Add ID, unit number, fuel and status (rows 0 to 543 line up in every input)
    generators["generator_id"] = generators.index
    generators["unit_number"] = gen_aux["GenID"]
    generators["fuel"] = raw["fuel_types"]
    generators["in_service"] = generators["GEN_STATUS"] == 1

    # Step 4: Set output limits (wind/solar: the .m pins PMIN = PMAX = PG; APF is the nameplate)
    is_wind_or_solar = generators["fuel"].isin(["wind", "solar"])
    generators["min_output_mw"] = np.where(is_wind_or_solar, 0.0, generators["PMIN"])
    generators["max_output_mw"] = np.where(is_wind_or_solar, generators["APF"], generators["PMAX"])

    # Step 5: Add the cost curve (cost per hour = C2·P² + C1·P + C0; all 544 units are quadratic)
    generator_costs_m = raw["generator_costs_m"]
    generators["cost_quadratic"] = generator_costs_m["C2"]
    generators["cost_linear"] = generator_costs_m["C1"]
    generators["cost_fixed"] = generator_costs_m["C0"]

    # Step 6: Keep the 11 columns
    generators = generators[["generator_id", "bus_number", "unit_number", "fuel", "in_service",
                             "min_output_mw", "max_output_mw", "output_snapshot_mw",
                             "cost_quadratic", "cost_linear", "cost_fixed"]]

    return generators





# SECTION 5 - BUILDING THE INTERFACES TABLE ----------------------------------------------
def build_interfaces(raw):
    """
    What:   Builds the interfaces (flowgates) table: each flowgate's limit, and the two
            areas it joins, taken apart from its description ("AREA 7 8").
    Input:  raw  the dictionary from read_all_raw_files(); uses raw["interfaces_aux"],
                 raw["interf_elems_aux"], raw["area_aux"]
    Output: interfaces, 16 rows x 7 columns, sorted by interface_id (1 to 16):
                interface_id, interface_name, from_area_id, from_area, to_area_id,
                to_area, limit_mw
            Prints 1 agreement-check line (expected 0).
    Why:    A flowgate caps the total flow on all branches between two areas. The .aux keeps
            the limit in one section and the two areas, as text, in another.
    """

    # Step 1: Split each description ("AREA 7 8") into its words (the area numbers arrive as text)
    interface_elements = raw["interf_elems_aux"]
    first_words = []
    from_area_ids = []
    to_area_ids = []
    for description in interface_elements["IntElementDesc:1"]:
        words = description.split()
        first_words.append(words[0])
        from_area_ids.append(int(words[1]))
        to_area_ids.append(int(words[2]))

    # Step 2: Put the pieces in a table, one row per flowgate, keyed by its name
    flowgate_areas = pd.DataFrame({
        "FGName": interface_elements["FGName"].tolist(),
        "first_word": first_words,
        "from_area_id": from_area_ids,
        "to_area_id": to_area_ids,
    })

    # Step 3: Check every description is "AREA from to" (otherwise words 2 and 3 aren't area numbers)
    not_area = flowgate_areas["first_word"] != "AREA"
    check("flowgate descriptions that don't start with AREA", not_area.sum(), 0)

    # Step 4: Merge the areas onto the limits, by flowgate name
    limits_aux = raw["interfaces_aux"][["IntNum", "FGName", "FGLimA"]]
    interfaces_merged = pd.merge(limits_aux, flowgate_areas, on="FGName",
                                 how="left", validate="one_to_one")

    # Step 5: Rename to the full-word names
    interfaces = interfaces_merged.rename(columns={
        "IntNum": "interface_id",
        "FGName": "interface_name",
        "FGLimA": "limit_mw",
    })

    # Step 6: Add the area names (number -> name; keys are already integers)
    area_lookup = raw["area_aux"].set_index("AreaNum")["AreaName"]
    interfaces["from_area"] = interfaces["from_area_id"].map(area_lookup)
    interfaces["to_area"] = interfaces["to_area_id"].map(area_lookup)

    # Step 7: Sort by ID (the .aux lists them in another order) and renumber the rows 0 to 15
    interfaces = interfaces.sort_values("interface_id").reset_index(drop=True)

    # Step 8: Keep the 7 columns
    interfaces = interfaces[["interface_id", "interface_name", "from_area_id", "from_area",
                             "to_area_id", "to_area", "limit_mw"]]

    return interfaces





# SECTION 6 - BUILDING ALL FIVE TABLES ---------------------------------------------------
def build_all_tables(raw):
    """
    What:   Runs the five builders in order and collects their tables in one dictionary.
    Input:  raw  the dictionary from read_all_raw_files() (13 tables + the fuel list)
    Output: a dictionary of the five finished tables:
                "substations"  1,250 rows      "generators"  544 rows
                "buses"        2,000 rows      "interfaces"   16 rows
                "branches"     3,206 rows
            Prints the 13 agreement-check lines, under one heading per table that has them.
    Why:    network.py makes one call for its Step 2. The keys are the names
            check_final_tables() reads and the CSV file names network.py writes.
    """

    # Step 1: Build each table (substations has no agreement checks: only the .aux has substations)
    substations = build_substations(raw)

    print("Buses (.m vs .aux)")
    buses = build_buses(raw)

    print("Branches (.m vs .aux)")
    branches = build_branches(raw)

    print("Generators (.m vs .aux)")
    generators = build_generators(raw)

    print("Interfaces (.aux)")
    interfaces = build_interfaces(raw)

    # Step 2: Collect them under the names check_final_tables() and network.py expect
    tables = {}
    tables["substations"] = substations
    tables["buses"] = buses
    tables["branches"] = branches
    tables["generators"] = generators
    tables["interfaces"] = interfaces

    return tables
