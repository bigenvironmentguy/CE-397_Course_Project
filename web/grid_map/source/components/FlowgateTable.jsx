/*
FlowgateTable.jsx: which flowgates limit the flow between areas, and how many ties does each have?

Where it sits in the pipeline (PLAN.md section 6):
    SidePanel.jsx draws it. Clicking a flowgate tells Page.jsx, which tells the map to highlight
    that flowgate's tie corridors (CorridorLayer.jsx).

Receives:
    interfaces         MAP_DATA.interfaces: the 16 flowgates (grid_map.py Section 8)
    selectedFlowgate   the name of the selected flowgate, or null
    onSelectFlowgate   Page.jsx's function that selects a flowgate (or clears it, on a second click)

Draws:
    a table: flowgate, limit (MW), ties (circuits crossing that border; PLAN.md 8.2), and a note
    on the selected one

-----------------------------------------------------------------------------------------------------------------

FlowgateTable(...)                    Section 1: drawn by SidePanel.jsx
*/

import { formatNumber } from "../format.js";





// SECTION 1 - THE TABLE -----------------------------------------------------------------------
export default function FlowgateTable({ interfaces, selectedFlowgate, onSelectFlowgate }) {
    /*
    What:   Lists the 16 flowgates; a click on one highlights its ties on the map.
    Input:  as listed in the header
    Output: the table and one line under it
    Why:    A flowgate caps the total flow across one area border; the map shows where those
            border-crossing circuits run.
    */

    // Step 1: What a click does: the button carries its flowgate's name (data-flowgate)
    function handleFlowgateClick(event) {
        onSelectFlowgate(event.currentTarget.dataset.flowgate);
    }

    // Step 2: One row per flowgate, the selected one marked
    const rows = [];
    let selectedTieCount = null;
    for (const flowgate of interfaces) {
        let rowClass = "";
        if (flowgate.interface_name === selectedFlowgate) {
            rowClass = "is-selected";
            selectedTieCount = flowgate.tie_count;
        }
        rows.push(
            <tr key={flowgate.interface_name} className={rowClass}>
                <td>
                    <button className="flowgate-button" data-flowgate={flowgate.interface_name}
                            onClick={handleFlowgateClick} aria-pressed={rowClass === "is-selected"}>
                        {flowgate.interface_name}
                    </button>
                </td>
                <td className="number-cell">{formatNumber(flowgate.limit_mw)}</td>
                <td className="number-cell">{flowgate.tie_count}</td>
            </tr>
        );
    }

    // Step 3: The line under the table: how to use it, or what is highlighted
    let note = "Click a flowgate to highlight its ties on the map; click it again to clear.";
    if (selectedFlowgate !== null) {
        note = `Highlighted: the ties of ${selectedFlowgate}. Click it again to clear.`;
        if (selectedTieCount === 0) {
            note = `${selectedFlowgate} has a limit but no ties in the files: nothing to highlight.`;
        }
    }

    return (
        <>
            <table className="panel-table">
                <thead>
                    <tr><th>Flowgate</th><th className="number-cell">Limit MW</th><th className="number-cell">Ties</th></tr>
                </thead>
                <tbody>{rows}</tbody>
            </table>
            <p className="panel-note">{note}</p>
        </>
    );
}
