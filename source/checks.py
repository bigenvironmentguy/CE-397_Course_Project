"""
checks.py: how do we know the tables are right?

Where it sits in the pipeline (PLAN.md section 5):
    read_files.py  ->  build_tables.py  ->  checks.py  ->  network.py saves the CSVs
    build_tables.py calls check() while it builds (agreement checks: do the .m and .aux agree?).
    network.py calls check_final_tables(), then stop_if_any_failed() just before saving.

Reads:
    nothing from disk. It receives the finished tables from the other scripts.

Writes:
    nothing to disk. It prints one line per check (✓ or ✗), and stops the program
    before anything is saved if any check failed.

Expected values:
    copied from PLAN.md section 8 (verified against the raw TAMU files on 2026-10-25).
    From now on, this file is where they live.

-----------------------------------------------------------------------------------------------------------------

check_final_tables(tables)                   Section 9: one call from network.py
├── check_substations_table(...)             Section 4
├── check_buses_table(...)                   Section 5
├── check_branches_table(...)                Section 6
├── check_generators_table(...)              Section 7
└── check_interfaces_table(...)              Section 8
        └── each one calls check(...)        Section 2, which adds every ✗ to FAILED_CHECKS (Section 1)

stop_if_any_failed()                         Section 3: one call from network.py, just before saving
"""

import sys                                  # sys.exit() stops the program when a check has failed






# SECTION 1 - THE LIST OF FAILURES -------------------------------------------------------
# Starts empty. Every time check() finds a mismatch, it adds that check's description here.
# Nothing stops while the checks run, so one run reports every problem at once;
# stop_if_any_failed() reads this list at the end and decides whether saving may go ahead.
FAILED_CHECKS = []






# SECTION 2 - ONE CHECK ------------------------------------------------------------------
def check(description, actual, expected):
    """
    What:   Compares one result with its expected value and prints one line, ✓ or ✗.
    Input:  description  what is being checked, in plain words, e.g. "rows in buses"
            actual       the value we got. One value (a number, text, True/False), a list
                         or a dictionary; not a whole table column (turn it into a number,
                         list or dictionary first, with .sum(), .tolist() or .to_dict())
            expected     the value it should be (from PLAN.md section 8)
    Output: nothing is returned. Prints, for example:
                ✓ rows in buses: 2000
                ✗ rows in buses: expected 2000, got 1998
            and adds the description of every ✗ to FAILED_CHECKS.
    Why:    One readable line per check (PLAN 4.1 rule 9), written the same way everywhere.
            Recording failures instead of stopping lets one run report every problem.
    """


    # Step 1: Compare (decimals must be rounded by the caller first: 0.1 + 0.2 is not exactly 0.3)
    passed = actual == expected


    # Step 2: Print the result; remember the failures for stop_if_any_failed()
    if passed:
        print(f"  ✓ {description}: {expected}")
    else:
        print(f"  ✗ {description}: expected {expected}, got {actual}")
        FAILED_CHECKS.append(description)






# SECTION 3 - THE STOP GATE --------------------------------------------------------------
def stop_if_any_failed():
    """
    What:   Ends the checking: if any check failed, lists the failures and stops the program.
    Input:  nothing (reads FAILED_CHECKS, filled by check())
    Output: nothing is returned.
              all passed  ->  prints "All checks passed." and the program carries on
              any failed  ->  prints each failed check, then stops the program
    Why:    network.py calls this just before saving, so a wrong table never reaches
            data/processed/. Stopping with exit code 1 also tells the terminal it failed, so in
            `python source/network.py && python source/grid_map.py` the map step doesn't run.
    """


    # Step 1: Nothing failed -> say so, and let the caller carry on
    if len(FAILED_CHECKS) == 0:
        print("All checks passed.")
        return


    # Step 2: Something failed -> list every failure in one place
    print(f"{len(FAILED_CHECKS)} check(s) failed, so nothing will be saved:")
    for description in FAILED_CHECKS:
        print(f"  ✗ {description}")


    # Step 3: Stop the program. Exit code 1 means "failed" (0 would mean "all fine").
    sys.exit(1)






# SECTION 4 - CHECKING THE SUBSTATIONS TABLE ---------------------------------------------
def check_substations_table(substations):
    """
    What:   Checks the finished substations table against PLAN.md sections 8.1 and 8.2.
    Input:  substations  the finished table (one row per substation)
    Output: nothing is returned; prints one ✓/✗ line per check (through check()).
    Why:    Every bus, line and marker on the map is placed through its substation, so
            a missing, repeated or misplaced substation would show up everywhere.
    """


    # Step 1: Size and columns (names and order as in PLAN.md 4.2)
    check("rows in substations", len(substations), 1250)
    check("columns in substations", substations.columns.tolist(),
          ["substation_id", "substation_name", "latitude", "longitude"])


    # Step 2: Each substation once, and nothing missing
    repeated_ids = substations["substation_id"].duplicated()
    check("substation IDs listed more than once", repeated_ids.sum(), 0)

    missing_per_column = substations.isna().sum()
    check("missing values in substations", missing_per_column.sum(), 0)


    # Step 3: Coordinates inside Texas (the extremes in PLAN.md 8.2)
    check("lowest latitude", substations["latitude"].min(), 25.9131)
    check("highest latitude", substations["latitude"].max(), 35.830763)
    check("lowest longitude (farthest west)", substations["longitude"].min(), -104.624514)
    check("highest longitude (farthest east)", substations["longitude"].max(), -94.367277)






# SECTION 5 - CHECKING THE BUSES TABLE ---------------------------------------------------
def check_buses_table(buses):
    """
    What:   Checks the finished buses table against PLAN.md section 8.1.
    Input:  buses  the finished table (one row per bus)
    Output: nothing is returned; prints one ✓/✗ line per check (through check()).
    Why:    Buses are where load, generators and branches attach. If a bus lost its
            substation, area or voltage in the merges, the map and the model would be wrong.
    """


    # Step 1: Size and columns (names and order as in PLAN.md 4.2)
    check("rows in buses", len(buses), 2000)
    check("columns in buses", buses.columns.tolist(),
          ["bus_number", "bus_name", "voltage_kv", "area_id", "area", "zone_id", "zone",
           "substation_id", "is_slack", "load_snapshot_mw", "angle_snapshot_deg", "latitude", "longitude"])


    # Step 2: Each bus once, and nothing missing (no lost coordinates, area or zone)
    repeated_numbers = buses["bus_number"].duplicated()
    check("bus numbers listed more than once", repeated_numbers.sum(), 0)

    missing_per_column = buses.isna().sum()
    check("missing values in buses", missing_per_column.sum(), 0)


    # Step 3: Exactly one slack bus (the reference bus whose angle is fixed at 0)
    slack_buses = buses.loc[buses["is_slack"], "bus_number"]
    check("slack bus", slack_buses.tolist(), [7098])
    slack_angles = buses.loc[buses["is_slack"], "angle_snapshot_deg"]
    check("slack bus angle (degrees)", slack_angles.tolist(), [0.0])


    # Step 4: Buses per substation
    check("substations with at least one bus", buses["substation_id"].nunique(), 1250)

    buses_per_substation = buses["substation_id"].value_counts()
    single_bus_substations = buses_per_substation == 1
    check("substations with exactly one bus", single_bus_substations.sum(), 984)
    check("most buses in one substation", buses_per_substation.max(), 16)


    # Step 5: Buses per voltage (the low ones, 13.2 to 24 kV, are generator terminals)
    buses_per_voltage = buses["voltage_kv"].value_counts()
    check("buses per voltage (kV)", buses_per_voltage.to_dict(),
          {115.0: 826, 161.0: 453, 13.8: 278, 230.0: 152, 500.0: 120,
           18.0: 96, 13.2: 21, 20.0: 20, 24.0: 20, 22.0: 14})


    # Step 6: Buses per area
    buses_per_area = buses["area"].value_counts()
    check("buses per area", buses_per_area.to_dict(),
          {"North Central": 483, "Coast": 432, "South Central": 358, "South": 196,
           "East": 160, "West": 147, "North": 133, "Far West": 91})


    # Step 7: Snapshot angles (every other bus lags the slack; the furthest is bus 5062, North Central)
    check("lowest bus angle (degrees)", buses["angle_snapshot_deg"].min(), -73.777618)




# SECTION 6 - CHECKING THE BRANCHES TABLE ------------------------------------------------
def check_branches_table(branches, buses):
    """
    What:   Checks the finished branches table against PLAN.md section 8.1.
    Input:  branches  the finished table (one row per line or transformer)
            buses     the finished buses table, to look up the voltage at each end
    Output: nothing is returned; prints one ✓/✗ line per check (through check()).
    Why:    Branches carry the power flow. The .m/.aux merge is the trickiest step of the
            build (parallel circuits), so this checks counts, circuits and voltages from several sides.
    """


    # Step 1: Size and columns (names and order as in PLAN.md 4.2)
    check("rows in branches", len(branches), 3206)
    check("columns in branches", branches.columns.tolist(),
          ["branch_id", "branch_name", "from_bus_number", "to_bus_number", "circuit_number",
           "branch_type", "resistance_pu", "reactance_pu", "susceptance_pu", "tap_ratio",
           "rating_mw", "in_service", "flow_snapshot_mw"])


    # Step 2: IDs follow the .m row order, each branch once, nothing missing
    out_of_order = branches["branch_id"] != branches.index
    check("branch IDs that differ from their row position", out_of_order.sum(), 0)
    
    repeated_names = branches["branch_name"].duplicated()
    check("branch names listed more than once", repeated_names.sum(), 0)
    
    missing_per_column = branches.isna().sum()
    check("missing values in branches", missing_per_column.sum(), 0)


    # Step 3: Lines vs transformers, status, circuit numbers
    branches_per_type = branches["branch_type"].value_counts()
    check("branches per type", branches_per_type.to_dict(), {"line": 2345, "transformer": 861})
    check("branches in service", branches["in_service"].sum(), 3206)

    branches_per_circuit = branches["circuit_number"].value_counts()
    check("branches per circuit number", branches_per_circuit.to_dict(),
          {1: 2667, 2: 420, 3: 83, 4: 23, 5: 5, 6: 3, 7: 2, 8: 2, 9: 1})


    # Step 4: Parallel circuits (several branches between the same two buses; never deduplicated)
    circuits_per_pair = branches.groupby(["from_bus_number", "to_bus_number"]).size()
    check("distinct bus pairs", len(circuits_per_pair), 2668)
    pairs_with_parallels = circuits_per_pair[circuits_per_pair >= 2]
    check("bus pairs with 2 or more circuits", len(pairs_with_parallels), 419)
    check("branches in those pairs", pairs_with_parallels.sum(), 957)

    is_pair_7087_7127 = (branches["from_bus_number"] == 7087) & (branches["to_bus_number"] == 7127)
    check("circuits between buses 7087 and 7127", is_pair_7087_7127.sum(), 9)

    is_pair_1071_1019 = (branches["from_bus_number"] == 1071) & (branches["to_bus_number"] == 1019)
    circuits_1071_1019 = branches.loc[is_pair_1071_1019, "circuit_number"]
    check("circuit numbers between buses 1071 and 1019", circuits_1071_1019.tolist(), [2])


    # Step 5: Voltages, looked up from the buses table at both ends of each branch
    voltage_lookup = buses.set_index("bus_number")["voltage_kv"]

    lines = branches[branches["branch_type"] == "line"].copy()
    lines["from_voltage_kv"] = lines["from_bus_number"].map(voltage_lookup)
    lines["to_voltage_kv"] = lines["to_bus_number"].map(voltage_lookup)

    mixed_voltage_lines = lines["from_voltage_kv"] != lines["to_voltage_kv"]
    check("lines whose two ends differ in voltage", mixed_voltage_lines.sum(), 0)

    lines_per_voltage = lines["from_voltage_kv"].value_counts()
    check("lines per voltage (kV)", lines_per_voltage.to_dict(),
          {115.0: 1308, 161.0: 669, 230.0: 210, 500.0: 158})

    median_rating = lines.groupby("from_voltage_kv")["rating_mw"].median()
    check("median line rating per voltage (MW)", median_rating.to_dict(),
          {115.0: 221.0, 161.0: 251.0, 230.0: 548.0, 500.0: 2020.0})

    transformers = branches[branches["branch_type"] == "transformer"].copy()
    transformers["from_voltage_kv"] = transformers["from_bus_number"].map(voltage_lookup)
    transformers["to_voltage_kv"] = transformers["to_bus_number"].map(voltage_lookup)

    same_voltage_transformers = transformers["from_voltage_kv"] == transformers["to_voltage_kv"]
    check("transformers with the same voltage on both sides", same_voltage_transformers.sum(), 14)






# SECTION 7 - CHECKING THE GENERATORS TABLE ----------------------------------------------
def check_generators_table(generators):
    """
    What:   Checks the finished generators table against PLAN.md section 8.1.
    Input:  generators  the finished table (one row per generating unit)
    Output: nothing is returned; prints one ✓/✗ line per check (through check()).
    Why:    Capacity by fuel is what the side panel shows and what the model dispatches.
            It also guards the wind/solar fix (nameplate from APF, minimum 0).
    """


    # Step 1: Size and columns (names and order as in PLAN.md 4.2)
    check("rows in generators", len(generators), 544)
    check("columns in generators", generators.columns.tolist(),
          ["generator_id", "bus_number", "unit_number", "fuel", "in_service", "min_output_mw",
           "max_output_mw", "output_snapshot_mw", "cost_quadratic", "cost_linear", "cost_fixed"])


    # Step 2: IDs follow the .m row order, nothing missing
    out_of_order = generators["generator_id"] != generators.index
    check("generator IDs that differ from their row position", out_of_order.sum(), 0)

    missing_per_column = generators.isna().sum()
    check("missing values in generators", missing_per_column.sum(), 0)


    # Step 3: Units per fuel, status, unit numbers
    units_per_fuel = generators["fuel"].value_counts()
    check("units per fuel", units_per_fuel.to_dict(),
          {"gas": 367, "wind": 87, "coal": 39, "hydro": 25, "solar": 22, "nuclear": 4})
    check("units in service (in TAMU's snapshot hour)", generators["in_service"].sum(), 432)

    first_units = generators["unit_number"] == 1
    check("units numbered 1", first_units.sum(), 485)


    # Step 4: Capacity (rounded to whole MW: these are sums of decimals)
    capacity_per_fuel = generators.groupby("fuel")["max_output_mw"].sum()
    capacity_per_fuel = capacity_per_fuel.round().astype(int)
    check("capacity per fuel (MW)", capacity_per_fuel.to_dict(),
          {"gas": 63810, "coal": 14502, "wind": 12574, "nuclear": 5139, "hydro": 2603, "solar": 782})

    total_capacity = round(generators["max_output_mw"].sum())
    check("total capacity (MW)", total_capacity, 99410)


    # Step 5: The wind/solar fix: they can always be turned down to 0
    is_wind_or_solar = generators["fuel"].isin(["wind", "solar"])
    wind_and_solar = generators[is_wind_or_solar]
    minimum_above_zero = wind_and_solar["min_output_mw"] > 0
    check("wind/solar units with a minimum above 0 MW", minimum_above_zero.sum(), 0)






# SECTION 8 - CHECKING THE INTERFACES TABLE ----------------------------------------------
def check_interfaces_table(interfaces):
    """
    What:   Checks the finished interfaces (flowgates) table against PLAN.md section 8.1.
    Input:  interfaces  the finished table (one row per flowgate between two areas)
    Output: nothing is returned; prints one ✓/✗ line per check (through check()).
    Why:    Flowgates limit the total flow between two areas; each must join two
            different, named areas and carry its own limit.
    """


    # Step 1: Size and columns (names and order as in PLAN.md 4.2)
    check("rows in interfaces", len(interfaces), 16)
    check("columns in interfaces", interfaces.columns.tolist(),
          ["interface_id", "interface_name", "from_area_id", "from_area", "to_area_id",
           "to_area", "limit_mw"])


    # Step 2: IDs 1 to 16 in order, nothing missing (every area ID found its name)
    check("interface IDs", interfaces["interface_id"].tolist(),
          [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16])

    missing_per_column = interfaces.isna().sum()
    check("missing values in interfaces", missing_per_column.sum(), 0)


    # Step 3: Each flowgate joins two different areas
    same_area = interfaces["from_area_id"] == interfaces["to_area_id"]
    check("interfaces that start and end in the same area", same_area.sum(), 0)


    # Step 4: The smallest and largest limits, and which flowgates they belong to
    check("lowest limit (MW)", interfaces["limit_mw"].min(), 561.0)
    check("highest limit (MW)", interfaces["limit_mw"].max(), 18450.0)

    lowest_row = interfaces["limit_mw"].idxmin()
    highest_row = interfaces["limit_mw"].idxmax()
    check("interface with the lowest limit", interfaces.loc[lowest_row, "interface_name"], "Far West-North")
    check("interface with the highest limit", interfaces.loc[highest_row, "interface_name"], "East-North Central")






# SECTION 9 - CHECKING ALL FIVE TABLES ---------------------------------------------------
def check_final_tables(tables):
    """
    What:   Runs the five table checkers, with a heading before each one's lines.
    Input:  tables  dictionary of the five finished tables, from build_all_tables():
                    "substations", "buses", "branches", "generators", "interfaces"
    Output: nothing is returned; prints a heading and the ✓/✗ lines for each table.
    Why:    network.py makes one call. Any ✗ is recorded in FAILED_CHECKS, and
            stop_if_any_failed() decides afterwards whether saving may go ahead.
    """
    print("Substations")
    check_substations_table(tables["substations"])

    print("Buses")
    check_buses_table(tables["buses"])

    print("Branches")
    check_branches_table(tables["branches"], tables["buses"])

    print("Generators")
    check_generators_table(tables["generators"])

    print("Interfaces")
    check_interfaces_table(tables["interfaces"])
