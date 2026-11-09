"""
network.py: how do we go from the two raw TAMU files to five checked CSVs, with one command?

Where it sits in the pipeline (PLAN.md section 5):
    read_files.py  ->  build_tables.py  ->  checks.py  ->  network.py saves the CSVs
    This is the file you run: python source/network.py (from the grid-model folder).
    It calls the other three scripts in order, and saves only if every check passed.

Reads:
    the two raw TAMU files, through read_files.py:
    data/raw/ACTIVSg2000/case_ACTIVSg2000.m and data/raw/ACTIVSg2000/ACTIVSg2000.aux

Writes:
    data/processed/substations.csv, buses.csv, branches.csv, generators.csv, interfaces.csv
    (nothing at all if any check fails)

-----------------------------------------------------------------------------------------------------------------

main(output_folder)                          Section 3: runs when you run this file
├── read_all_raw_files()                     Step 1, from read_files.py
├── build_all_tables(raw)                    Step 2, from build_tables.py   + 13 agreement checks
├── check_final_tables(tables)               Step 3, from checks.py         + 56 table checks
├── stop_if_any_failed()                     Step 3, from checks.py         stops here on any ✗
└── save_tables(tables, output_folder)       Step 4, Section 2              into OUTPUT_FOLDER (Section 1)
"""

from read_files import GRID_MODEL_FOLDER, read_all_raw_files
from build_tables import build_all_tables
from checks import check_final_tables, stop_if_any_failed





# SECTION 1 - WHERE THE CSVs GO ----------------------------------------------------------
# Built from GRID_MODEL_FOLDER, like CASE_FILE and AUX_FILE in read_files.py, so the command
# works from any folder. main() uses it unless a test passes its own (temporary) folder.
OUTPUT_FOLDER = GRID_MODEL_FOLDER / "data" / "processed"





# SECTION 2 - SAVING THE FIVE TABLES -----------------------------------------------------
def save_tables(tables, output_folder):
    """
    What:   Writes each finished table to its own CSV file and prints its row count.
    Input:  tables          dictionary of the five finished tables, from build_all_tables()
            output_folder   the folder to write into
    Output: nothing is returned. Writes five files and prints one line per file, e.g.
                substations.csv   1,250 rows
    Why:    The CSVs are what grid_map.py (and later the DC-OPF) read, so they never redo the build.
            The folder is an input, so tests can write somewhere else than data/processed/.
    """

    # Step 1: Create the folder if it's missing
    output_folder.mkdir(parents=True, exist_ok=True)

    # Step 2: Write each table under its dictionary name
    for name in tables:
        table = tables[name]
        file_path = output_folder / f"{name}.csv"
        table.to_csv(file_path, index=False)
        print(f"  {file_path.name:<16} {len(table):>5,} rows")





# SECTION 3 - RUNNING THE WHOLE PIPELINE -------------------------------------------------
def main(output_folder=OUTPUT_FOLDER):
    """
    What:   Reads the raw files, builds the five tables, checks them, and saves them only if every check passed.
    Input:  output_folder  where the CSVs go: data/processed/, unless a test passes another folder
    Output: nothing is returned. Prints the four step headings, the 69 ✓ lines and the five saved files.
            On any ✗, stops the program (exit code 1) before Step 4, so nothing is saved.
    Why:    One command rebuilds everything from the raw files. The order of the calls is the pipeline,
            and the stop gate sits between checking and saving.
    """

    # Step 1: Read the two raw files
    print("Step 1 of 4: reading the raw files")
    raw = read_all_raw_files()

    # Step 2: Build the five tables (the agreement checks run inside the builders)
    print("Step 2 of 4: building the five tables")
    tables = build_all_tables(raw)

    # Step 3: Check the finished tables, then stop here if any check failed
    print("Step 3 of 4: checking the finished tables")
    check_final_tables(tables)
    stop_if_any_failed()

    # Step 4: Save (only reached when every check passed)
    print("Step 4 of 4: saving")
    save_tables(tables, output_folder)


# Runs main() only when this file is run (python source/network.py), not when a test imports it
if __name__ == "__main__":
    main()
