"""
read_files.py: how do we get the data out of the two raw TAMU files?

Where it sits in the pipeline (PLAN.md section 5):
    read_files.py  ->  build_tables.py  ->  checks.py  ->  network.py saves the CSVs
    network.py calls read_all_raw_files() from this file as its Step 1.

Reads:
    data/raw/ACTIVSg2000/case_ACTIVSg2000.m  MATPOWER case: the electrical data (wins when the two disagree)
    data/raw/ACTIVSg2000/ACTIVSg2000.aux     PowerWorld export: names, coordinates, circuits, areas, flowgates

Writes:
    nothing to disk. It returns one dictionary, `raw`, holding 13 tables and the fuel list,
    with every ID already a whole number (int) and every measurement already a decimal (float).

-----------------------------------------------------------------------------------------------------------------    

read_all_raw_files()                            Section 8: one call from network.py
├── read_case_file()                            Section 6
│   ├── CaseFrames(CASE_FILE)                       the 4 number tables
│   ├── convert_columns(...)   × 4              Section 5, using COLUMN_TYPES (Section 2)
│   └── read_fuel_types(case_text)              Section 4
└── read_aux_file()                             Section 7
    ├── read_aux_section(aux_text, ...)  × 9    Section 3
    └── convert_columns(...)   × 9              Section 5, using COLUMN_TYPES (Section 2)
                    │
                    ▼
               raw: 14 entries, types fixed  →  build_tables.py
"""

import re                                   # finds the fuel names between single quotes
import shlex                                # splits .aux lines on spaces, but keeps "ODESSA 2" together
from pathlib import Path                    # builds file paths that work on any computer

import pandas as pd                         # tables
from matpowercaseframes import CaseFrames   # reads the .m file into tables





# SECTION 1 - FILE LOCATIONS -------------------------------------------------------------
# __file__ is this script; .parents[1] is two levels up = the grid-model folder.
# Building paths from here means the scripts work no matter which folder you run them from.
GRID_MODEL_FOLDER = Path(__file__).resolve().parents[1]

CASE_FILE = GRID_MODEL_FOLDER / "data" / "raw" / "ACTIVSg2000" / "case_ACTIVSg2000.m"
AUX_FILE = GRID_MODEL_FOLDER / "data" / "raw" / "ACTIVSg2000" / "ACTIVSg2000.aux"





# SECTION 2 - COLUMN TYPES ---------------------------------------------------------------
# Every cell the .aux gives us is text, and CaseFrames gives every .m column as a decimal.
# This table says, once, what each column we use should become:
#   "int"   = whole numbers, for IDs (bus numbers, area numbers, status flags)
#   "float" = decimals, for measurements (kV, latitude, resistance, MW)
# Measurements must never go to int: 13.8 kV would silently become 13.
# Empty lists mean nothing needs converting in that table.
COLUMN_TYPES = {
    # from the .m (CaseFrames already made everything a decimal, so only IDs change)
    # (names are CaseFrames' standard MATPOWER names, not the "%" comment lines in the .m file)

    "buses_m": {
        "int": ["BUS_I", "BUS_TYPE", "BUS_AREA", "ZONE"],   # mpc.bus  -->  `bus_i`, `type`, `area`, `zone``
        "float": [],                                        
    },
    "branches_m": {
        "int": ["F_BUS", "T_BUS", "BR_STATUS"],             # mpc.branch  -->  `fbus`, `tbus`, `status`
        "float": [],
    },
    "generators_m": {
        "int": ["GEN_BUS", "GEN_STATUS"],                   # mpc.gen  -->  `bus`, `status`
        "float": [],
    },
    "generator_costs_m": {                                  # mpc.gencost  -->  (all decimals)
        "int": [],
        "float": [],                                       
    },

    # from the .aux (everything arrives as text)
    "subs_aux": {
        "int": ["SubNum"],
        "float": ["Latitude", "Longitude"],
    },
    "buses_aux": {
        "int": ["BusNum", "SubNum", "AreaNum", "ZoneNum"],
        "float": ["BusNomVolt"],
    },
    "gen_aux": {
        "int": ["BusNum", "GenID"],
        "float": [],
    },
    "lines_aux": {
        "int": ["BusNum", "BusNum:1", "LineCircuit"],       # circuit values like " 1" convert fine
        "float": ["LineR", "LineX", "LineAMVA"],
    },
    "xfrms_aux": {
        "int": ["BusNum", "BusNum:1", "LineCircuit"],
        "float": ["LineR:1", "LineX:1", "LineAMVA"],        # transformers add ":1" to R and X
    },
    "area_aux": {
        "int": ["AreaNum"],
        "float": [],
    },
    "zone_aux": {
        "int": ["ZoneNum"],
        "float": [],
    },
    "interfaces_aux": {
        "int": ["IntNum"],
        "float": ["FGLimA"],
    },
    "interf_elems_aux": {
        "int": [],
        "float": [],                                        # "AREA 7 8" stays text; split later in build_tables.py
    },
}





# SECTION 3 - READING ONE .aux SECTION ---------------------------------------------------
def read_aux_section(aux_text, section_name, which=1):
    """
    What:   Cuts one section out of the .aux text and turns it into a table.
    Input:  aux_text      the whole .aux file as one string
            section_name  the name after "DATA (", e.g. "Bus" or "Substation"
            which         which copy of that section to take (1 = first, 2 = second).
                          Only "Branch" appears twice: 1 = lines, 2 = transformers.
    Output: a pandas table, one row per record, columns named from the section's header.
            Every cell is still text; convert_columns() fixes the types afterwards.
    Why:    The .aux stores each table as a block of text:
                DATA (Bus, [BusNum, BusName, ...])
                {
                1001 "ODESSA 2 0" 115.0 ...
                1002 "PRESIDIO 2 0" 115.0 ...
                }
            so the same four cuts work for every section.
    """

    # Step 1: Find the section (trailing comma matters)
    marker = f"DATA ({section_name},"
    text_after_marker = aux_text.split(marker)[which]

    # Step 2: Extract header (everything between the first "[" and "]" after the marker)
    header_and_rest = text_after_marker.split("[")[1]
    header_text = header_and_rest.split("]")[0]

    # Step 3: Extract rows (everything between "{" and the first "}" after the marker)
    section_text = text_after_marker.split("}")[0]
    rows_text = section_text.split("{")[1]

    # Step 4: Extract column names (headers wrap over several lines, so strip spaces & line breaks)
    column_names = []
    for piece in header_text.split(","):
        column_names.append(piece.strip())

    # Step 5: Extract values per row (shlex.split cuts on spaces but keeps quoted text together) 
    rows = []
    for line in rows_text.strip().splitlines():
        rows.append(shlex.split(line))

    # Step 6: Create table (rows + column names)
    table = pd.DataFrame(rows, columns=column_names)
    
    return table





# SECTION 4 - READING THE FUEL LIST FROM THE .m -------------------------------------------
def read_fuel_types(case_text):
    """
    What:   Reads each generator's fuel from the .m file's "mpc.genfuel" block.
    Input:  case_text  the whole .m file as one string
    Output: a list of 544 fuel names ("gas", "coal", "wind", ...), one per generator,
            in the same order as the generator table.
    Why:    CaseFrames doesn't read mpc.genfuel, so we cut it out of the raw text.
            The block looks like:
                mpc.genfuel = {
                    'wind';
                    'wind';
                    ...
                    'ng';
                };
    """

    # Step 1: Extract raw text (everything inside "mpc.genfuel = {...}")
    text_after_marker = case_text.split("mpc.genfuel = {")[1]
    fuel_block = text_after_marker.split("};")[0]

    # Step 2: Extract each fuel type (every word between single quotes)
    fuel_codes = re.findall(r"'([^']*)'", fuel_block)

    # Step 3: Convert "ng" to "gas" (other fuels keep their names)
    fuel_types = []
    for fuel_code in fuel_codes:
        if fuel_code == "ng":
            fuel_types.append("gas")
        else:
            fuel_types.append(fuel_code)
    
    return fuel_types





# SECTION 5 - FIXING COLUMN TYPES --------------------------------------------------------
def convert_columns(table, integer_columns, float_columns):
    """
    What:   Converts the listed columns of a table to integers or floats.
    Input:  table                 pandas table, straight from the file
            integer_columns       list of ID columns to turn into `int` (e.g. ["BusNum", "SubNum"])
            float_columns       list of measurement columns to turn into `float` (e.g. ["BusNomVolt"])
    Output: a copy of the table with those columns converted; all other columns unchanged.
    Why:    The .aux gives every value as text ("1001", "115.0"), and CaseFrames gives IDs as
            floats (1001.0). Text numbers break merges and lookups, so every table goes
            through here once, right after reading (PLAN 4.1 rule 8).
    """

    # Step 1: Create a copy of the table 
    converted_table = table.copy()

    # Step 2: Convert all column entries into integers
    for column in integer_columns:
        converted_table[column] = converted_table[column].astype(int)

    # Step 3: Convert all column entries into floats
    for column in float_columns:
        converted_table[column] = converted_table[column].astype(float)

    return converted_table





# SECTION 6 - READING THE .m FILE --------------------------------------------------------
def read_case_file():
    """
    What:   Reads the .m file into four tables and the fuel list, with types fixed.
    Input:  nothing (uses CASE_FILE from the top of this file)
    Output: a dictionary:
                "buses_m"            2,000 rows x 17 columns   (mpc.bus)
                "branches_m"         3,206 rows x 21 columns   (mpc.branch)
                "generators_m"         544 rows x 25 columns   (mpc.gen)
                "generator_costs_m"    544 rows x  7 columns   (mpc.gencost)
                "fuel_types"         list of 544 fuels, in generator order
    Why:    The .m is the canonical electrical data. CaseFrames reads its number tables;
            read_fuel_types() reads the one text block we need.
    """

    # Step 1: Read content from `CASE_FILE` with CaseFrames
    # `case_frames` holds 7 items  -->  `version`, `baseMVA`, `bus`, `gen`, `branch`, `gencost`, `bus_name`
    case_frames = CaseFrames(CASE_FILE)

    # Step 2: Convert all row labels from required tables to 0-base IDs 
    # CaseFrames' row label IDs are inconsistent  -->  bus rows by bus name, gen/branch rows by number (1-base)
    case_tables = {}
    case_tables["buses_m"] = case_frames.bus.reset_index(drop=True)
    case_tables["branches_m"] = case_frames.branch.reset_index(drop=True)
    case_tables["generators_m"] = case_frames.gen.reset_index(drop=True)
    case_tables["generator_costs_m"] = case_frames.gencost.reset_index(drop=True)

    # Step 3: Fix types using each table's entry in COLUMN_TYPES
    for table_name in case_tables:
        types = COLUMN_TYPES[table_name]
        case_tables[table_name] = convert_columns(case_tables[table_name], types["int"], types["float"])

    # Step 4: Add the fuel list (must be after Step 3: it's a list, not a table, so it has no types to fix)
    case_text = CASE_FILE.read_text()
    case_tables["fuel_types"] = read_fuel_types(case_text)

    return case_tables





# SECTION 7 - READING THE .aux FILE ------------------------------------------------------
def read_aux_file():
    """
    What:   Reads the nine .aux sections we use into tables, with types fixed.
    Input:  nothing (uses AUX_FILE from the top of this file)
    Output: a dictionary of 9 tables:
                "subs_aux"           1,250 rows   (Substation: names, coordinates)
                "buses_aux"          2,000 rows   (Bus: names, bus -> substation)
                "gen_aux"              544 rows   (Gen: unit numbers)
                "lines_aux"          2,345 rows   (1st Branch section: lines)
                "xfrms_aux"            861 rows   (2nd Branch section: transformers)
                "area_aux"               8 rows   (Area: area names)
                "zone_aux"              28 rows   (Zone: zone names)
                "interfaces_aux"        16 rows   (Interface: flowgate limits)
                "interf_elems_aux"      16 rows   (InterfaceElement: which areas each flowgate joins)
    Why:    The .aux holds what the .m lacks (names, coordinates, circuit numbers, line vs
            transformer, areas, flowgates). This is the one place that knows which sections we use.
    """

    # Step 1: Read content from `AUX_FILE` as one string
    aux_text = AUX_FILE.read_text()

    # Step 2: Extract each section required ("Branch" appears twice: lines + transformers)
    aux_tables = {}
    aux_tables["subs_aux"] = read_aux_section(aux_text, "Substation")
    aux_tables["buses_aux"] = read_aux_section(aux_text, "Bus")
    aux_tables["gen_aux"] = read_aux_section(aux_text, "Gen")
    aux_tables["lines_aux"] = read_aux_section(aux_text, "Branch", which=1)
    aux_tables["xfrms_aux"] = read_aux_section(aux_text, "Branch", which=2)
    aux_tables["area_aux"] = read_aux_section(aux_text, "Area")
    aux_tables["zone_aux"] = read_aux_section(aux_text, "Zone")
    aux_tables["interfaces_aux"] = read_aux_section(aux_text, "Interface")
    aux_tables["interf_elems_aux"] = read_aux_section(aux_text, "InterfaceElement")

    # Step 3: Fix types using each table's entry in COLUMN_TYPES
    for table_name in aux_tables:
        types = COLUMN_TYPES[table_name]
        aux_tables[table_name] = convert_columns(aux_tables[table_name], types["int"], types["float"])

    return aux_tables





# SECTION 8 - READING BOTH FILES ---------------------------------------------------------
def read_all_raw_files():
    """
    What:   Reads both raw files and puts everything into one dictionary.
    Input:  nothing (uses CASE_FILE and AUX_FILE from the top of this file)
    Output: a dictionary `raw` with 14 entries:
                4 tables from the .m    (names end in _m)
                1 fuel list from the .m ("fuel_types")
                9 tables from the .aux  (names end in _aux)
    Why:    network.py makes one call and gets everything. The builders in build_tables.py
            then look tables up by name, e.g. raw["buses_aux"], without caring which file it came from.
    """

    # Step 1: Read each file (types already fixed inside both functions)
    case_tables = read_case_file()
    aux_tables = read_aux_file()

    # Step 2: Combine both dictionaries into one (nothing gets overwritten because of suffixes)
    raw = {}
    raw.update(case_tables)
    raw.update(aux_tables)

    return raw





# SECTION 9 - SELF-TEST ------------------------------------------------------------------
# Runs only when this file is run directly (python source/read_files.py).
# Prints every raw entry & its size, comparing it with outputs of read_case_file() & read_aux_file().
if __name__ == "__main__":
    raw = read_all_raw_files()

    print("read_files.py self-test: the 14 entries in raw")
    for name in raw:
        value = raw[name]
        if name == "fuel_types":
            # the one entry that is a list, not a table, so it has no columns
            print(f"  {name:<20} list of {len(value)}")
        else:
            row_count, column_count = value.shape
            print(f"  {name:<20} {row_count:>5,} rows x {column_count:>2} columns")
