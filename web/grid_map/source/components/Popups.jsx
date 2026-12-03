/*
Popups.jsx: what does the box that opens on a click say?

Where it sits in the pipeline (PLAN.md section 6):
    The two clickable map layers (CorridorLayer.jsx, SubstationLayer.jsx) hand one of these to
    GridMap.jsx when something is clicked; GridMap shows it in the map's one popup box. A click on a
    generator marker goes through to the substation underneath, whose popup lists its units.

Receives:
    one item from the data: a substation or a corridor, exactly as grid_map.py
    wrote it (PLAN.md 6.2 lists every key)

Draws:
    a title, one or two summary lines, and small tables (their look: styles.css Section 5)

-----------------------------------------------------------------------------------------------------------------

SubstationPopup({ substation })       Section 2: buses, transformers and units inside one substation
CorridorPopup({ corridor })           Section 3: every circuit between two substations
└── both use PopupTable()             Section 1
*/

import { FUELS } from "../colors.js";                     // fuel names as written on the page
import { formatNumber, formatKv } from "../format.js";    // numbers with thousands commas





// SECTION 1 - A SMALL TABLE -------------------------------------------------------------------
function PopupTable({ title, columns, rows }) {
    /*
    What:   Draws one small table with a title above it.
    Input:  title    the text above the table, e.g. "Buses (2)"
            columns  the column headings, e.g. ["Bus", "Name", "kV"]
            rows     a list of rows, each a list of texts in the same order as the columns
    Output: the title and the table
    Why:    All three popups list things in tables; writing the table once keeps them alike.
    */

    // Step 1: The heading row
    const headingCells = [];
    for (const column of columns) {
        headingCells.push(<th key={column}>{column}</th>);
    }

    // Step 2: One row per item (a key tells React which row is which: here, its position)
    const bodyRows = [];
    for (let rowNumber = 0; rowNumber < rows.length; rowNumber++) {
        const cells = [];
        for (let columnNumber = 0; columnNumber < columns.length; columnNumber++) {
            cells.push(<td key={columnNumber}>{rows[rowNumber][columnNumber]}</td>);
        }
        bodyRows.push(<tr key={rowNumber}>{cells}</tr>);
    }

    return (
        <>
            <h4 className="popup-table-title">{title}</h4>
            <table className="popup-table">
                <thead><tr>{headingCells}</tr></thead>
                <tbody>{bodyRows}</tbody>
            </table>
        </>
    );
}





// SECTION 2 - A SUBSTATION --------------------------------------------------------------------
export function SubstationPopup({ substation, lmp = null }) {
    /*
    What:   The popup of one substation: where it is, its voltages, and what is inside it.
    Input:  substation  one entry of MAP_DATA.substations
    Output: a title, a summary line, and up to three tables (buses, transformers, generating units)
    Why:    A substation is the map's point; everything electrical inside it is listed here,
            including the 860 transformers that never appear as lines on the map.
    */

    // Step 1: The buses (every substation has at least one)
    const busRows = [];
    for (const bus of substation.buses) {
        busRows.push([bus.bus_number, bus.bus_name, formatKv([bus.voltage_kv])]);
    }

    // Step 2: The transformers inside it, if any (high side first, as TAMU's names don't always say)
    let transformerTable = null;
    if (substation.transformers.length > 0) {
        const transformerRows = [];
        for (const transformer of substation.transformers) {
            let voltages = [transformer.from_voltage_kv, transformer.to_voltage_kv];
            if (transformer.from_voltage_kv < transformer.to_voltage_kv) {
                voltages = [transformer.to_voltage_kv, transformer.from_voltage_kv];
            }
            transformerRows.push([transformer.branch_name, formatKv(voltages), formatNumber(transformer.rating_mw)]);
        }
        transformerTable = (
            <PopupTable title={`Transformers (${transformerRows.length})`}
                        columns={["Name", "kV", "Rating MW"]} rows={transformerRows} />
        );
    }

    // Step 3: The generating units, if any
    let unitTable = null;
    if (substation.generators.length > 0) {
        const unitRows = [];
        for (const unit of substation.generators) {
            unitRows.push([`${unit.generator_id} (unit ${unit.unit_number})`, FUELS[unit.fuel].label,
                           formatNumber(unit.max_output_mw, 1)]);
        }
        unitTable = (
            <PopupTable title={`Generating units (${unitRows.length})`}
                        columns={["Generator", "Fuel", "Max MW"]} rows={unitRows} />
        );
    }

    return (
        <div className="popup">
            <h3 className="popup-title">{substation.name}</h3>
            {substation.is_reference_hub ? <p className="popup-line popup-tie">Simulation reference hub</p> : null}
            {substation.is_study_bus ? <p className="popup-line popup-tie">Study injection / data-center bus</p> : null}
            <p className="popup-line">Substation {substation.id} · {substation.area} area · {substation.zone} zone</p>
            <p className="popup-line">{formatKv(substation.voltages_kv)}</p>
            {lmp != null ? (
                <p className="popup-line popup-tie">Selected-hour LMP: ${formatNumber(lmp, 2)}/MWh</p>
            ) : null}
            <PopupTable title={`Buses (${busRows.length})`} columns={["Bus", "Name", "kV"]} rows={busRows} />
            {transformerTable}
            {unitTable}
        </div>
    );
}





// SECTION 3 - A CORRIDOR ----------------------------------------------------------------------
export function CorridorPopup({ corridor, loadingPct = null }) {
    /*
    What:   The popup of one corridor: its two ends, its total rating, and one row per circuit.
    Input:  corridor  one entry of MAP_DATA.corridors
    Output: a title, a summary line, a tie line when it crosses an area border, and the circuits table
    Why:    Parallel circuits share one line on the map; the popup is where each one shows up.
    */

    // Step 1: One row per circuit
    const circuitRows = [];
    const simulationRows = [];
    for (const circuit of corridor.circuits) {
        circuitRows.push([circuit.branch_name, formatKv([circuit.voltage_kv]), circuit.branch_type,
                          formatNumber(circuit.rating_mw), formatNumber(circuit.reactance_pu, 5)]);
        simulationRows.push([
            circuit.branch_id,
            formatNumber(circuit.baseline_flow_mw, 1),
            `${formatNumber(circuit.baseline_loading_pct, 1)}%`,
            `${formatNumber(100 * circuit.ptdf, 2)}%`,
            circuit.screen_rank === null ? "—" : circuit.screen_rank,
            circuit.predicted_max_loading_pct === null ? "—" : `${formatNumber(circuit.predicted_max_loading_pct, 1)}%`,
        ]);
    }

    // Step 2: A line about the flowgate, only for the 126 ties
    let tieLine = null;
    if (corridor.is_tie) {
        tieLine = corridor.flowgate_name
            ? <p className="popup-line popup-tie">Tie between two areas: part of flowgate {corridor.flowgate_name}</p>
            : <p className="popup-line popup-tie">Tie between two areas: no matching flowgate definition in the case</p>;
    }

    // Step 3: Singular or plural ("1 circuit", "3 circuits")
    let circuitWord = "circuits";
    if (corridor.circuit_count === 1) {
        circuitWord = "circuit";
    }

    return (
        <div className="popup">
            <h3 className="popup-title">{corridor.from_name} – {corridor.to_name}</h3>
            <p className="popup-line">
                {corridor.circuit_count} {circuitWord} · {formatKv(corridor.voltages_kv)} · {formatNumber(corridor.total_rating_mw)} MW in total
            </p>
            {loadingPct != null ? (
                <p className="popup-line popup-tie">Selected-hour loading: {formatNumber(loadingPct, 1)}%</p>
            ) : null}
            {tieLine}
            <PopupTable title="Circuits" columns={["Name", "kV", "Type", "Rating MW", "Reactance pu"]} rows={circuitRows} />
            <PopupTable title="Peak-hour simulation" columns={["ID", "Flow MW", "Loading", "PTDF", "Outage rank", "Post-outage max"]} rows={simulationRows} />
        </div>
    );
}
