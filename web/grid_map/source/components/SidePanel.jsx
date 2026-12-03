/*
SidePanel.jsx: what does the panel beside the map show?

Where it sits in the pipeline (PLAN.md section 6):
    Page.jsx draws it to the right of the map (under it on narrow windows). Its switches change
    Page.jsx's settings, which redraw both the map and this panel.

Receives:
    mapData             the map data, or null
    theme               "light" or "dark"
    colorBy             "voltage" or "area", and onChangeColorBy, the function that changes it
    showGenerators      true or false, and onToggleGenerators, the function that flips it
    selectedFlowgate    a flowgate name or null, and onSelectFlowgate, the function that changes it

Draws, top to bottom:
    the view switches · the legend · the grid in numbers (summary.counts) · capacity by fuel and by
    area (bars) · the flowgates · where the data comes from. Every number is copied from the data.
    Console, once: "side panel: 9 counts, 6 fuels, 8 areas, 16 flowgates"

-----------------------------------------------------------------------------------------------------------------

SidePanel(...)                        Section 4: drawn by Page.jsx
├── ViewSwitches(...)                 Section 1
├── <Legend />                        components/Legend.jsx
├── CountTable({ counts })            Section 2
├── CapacityBars(...)  × 2            Section 3
└── <FlowgateTable />                 components/FlowgateTable.jsx
*/

import { useEffect } from "react";                                  // print the console line once
import { FUELS, FUEL_FAMILY_COLORS, AREA_COLORS } from "../colors.js";
import { barPercent, largestValue } from "../sizes.js";
import { formatNumber } from "../format.js";
import Legend from "./Legend.jsx";
import FlowgateTable from "./FlowgateTable.jsx";
import DemoControls from "./DemoControls.jsx";





// SECTION 1 - THE VIEW SWITCHES ---------------------------------------------------------------
function ViewSwitches({ colorBy, onChangeColorBy, showGenerators, onToggleGenerators }) {
    /*
    What:   Two round buttons (color substations by voltage or by area) and one tick box (generators).
    Input:  as received by SidePanel (see the header)
    Output: the switches
    Why:    The two ways of looking at the grid: its voltage levels, or its areas and their borders.
    */

    // A change on a round button hands over its value: "voltage" or "area"
    function handleColorChange(event) {
        onChangeColorBy(event.target.value);
    }

    return (
        <fieldset className="view-switches">
            <legend>Color the map by</legend>
            <label>
                <input type="radio" name="color-by" value="voltage" checked={colorBy === "voltage"}
                       onChange={handleColorChange} /> Voltage
            </label>
            <label>
                <input type="radio" name="color-by" value="area" checked={colorBy === "area"}
                       onChange={handleColorChange} /> Area (ties between areas in dark)
            </label>
            <label>
                <input type="radio" name="color-by" value="shift" checked={colorBy === "shift"}
                       onChange={handleColorChange} /> Shift factor (PTDF)
            </label>
            <label>
                <input type="radio" name="color-by" value="outage" checked={colorBy === "outage"}
                       onChange={handleColorChange} /> Outage consequence (LODF rank)
            </label>
            <label>
                <input type="radio" name="color-by" value="loading" checked={colorBy === "loading"}
                       onChange={handleColorChange} /> Line loading (selected hour)
            </label>
            <label>
                <input type="radio" name="color-by" value="price" checked={colorBy === "price"}
                       onChange={handleColorChange} /> Nodal price / LMP (selected hour)
            </label>
            <label className="view-switches-generators">
                <input type="checkbox" checked={showGenerators} onChange={onToggleGenerators}
                       disabled={colorBy !== "voltage"} /> Show generators
            </label>
        </fieldset>
    );
}


function ReferenceHub({ data, selectedOutage, onSelectOutage }) {
    const hub = data.reference_hub;
    const study = data.study_injection;
    const rows = data.top_outages.map((outage) => {
        let validation = "not run";
        if (outage.status === "optimal") {
            validation = `optimal, +${formatNumber(outage.daily_cost_change_usd, 0)} USD/day`;
        } else if (outage.status === "failed") {
            validation = "infeasible in OPF";
        }
        return (
            <tr key={outage.branch_id} className={selectedOutage === outage.branch_id ? "is-selected" : ""}>
                <td className="number-cell">{outage.screen_rank}</td>
                <td><button className="flowgate-button" onClick={() => onSelectOutage(outage.branch_id)}>
                    {outage.branch_name}
                </button></td>
                <td className="number-cell">{formatNumber(outage.predicted_max_loading_pct, 1)}%</td>
                <td>{validation}</td>
            </tr>
        );
    });
    return (
        <>
            <p className="panel-note"><strong>Hub:</strong> bus {hub.bus_number}, {hub.bus_name}, {hub.base_voltage_kv} kV ({hub.area}).</p>
            <p className="panel-note"><strong>Study injection:</strong> bus {study.bus_number}, {study.bus_name}. PTDF is for +1 MW here and −1 MW at the hub.</p>
            <p className="panel-note">LODF screening uses normal peak hour {data.baseline_hour}. Click an outage to locate its line.</p>
            <table className="panel-table outage-table">
                <thead><tr><th>Rank</th><th>Line</th><th>Pred. max</th><th>24h OPF</th></tr></thead>
                <tbody>{rows}</tbody>
            </table>
        </>
    );
}





// SECTION 2 - THE GRID IN NUMBERS -------------------------------------------------------------
// The page's names for the keys of summary.counts, in the order grid_map.py writes them
const COUNT_LABELS = {
    substations: "Substations",
    buses: "Buses",
    lines: "Lines",
    transformers: "Transformers",
    generating_units: "Generating units",
    corridors: "Corridors (lines on the map)",
    generator_groups: "Generator markers",
    flowgates: "Flowgates",
    ties: "Ties (circuits between areas)",
};

function CountTable({ counts }) {
    /*
    What:   One row per count in the summary, e.g. "Substations 1,250".
    Input:  counts  MAP_DATA.summary.counts (9 numbers)
    Output: a two-column table
    Why:    The size of the grid at a glance, straight from grid_map.py's summary.
    */

    const rows = [];
    for (const key in counts) {
        rows.push(
            <tr key={key}>
                <td>{COUNT_LABELS[key]}</td>
                <td className="number-cell">{formatNumber(counts[key])}</td>
            </tr>
        );
    }
    return <table className="panel-table"><tbody>{rows}</tbody></table>;
}





// SECTION 3 - CAPACITY BARS -------------------------------------------------------------------
function CapacityBars({ capacities, labels, colors }) {
    /*
    What:   One bar per fuel (or area), as long as its capacity, with the number beside it.
    Input:  capacities  MAP_DATA.summary.capacity_by_fuel or capacity_by_area, e.g. {gas: 63810, ...}
                        (largest first, as grid_map.py wrote them)
            labels      the page's name for each key, e.g. {gas: "Gas", ...}
            colors      the color of each key's bar, the same as on the map
    Output: a list of labeled bars
    Why:    Where the generation is, compared by length; the colors link each bar to the map.
    */

    // Step 1: The largest value gets the full width
    let largest = 0;
    for (const key in capacities) {
        if (capacities[key] > largest) {
            largest = capacities[key];
        }
    }

    // Step 2: One row per key: name, bar, number
    const rows = [];
    for (const key in capacities) {
        rows.push(
            <li key={key} className="bar-row">
                <span className="bar-label">{labels[key]}</span>
                <span className="bar-track">
                    <span className="bar" style={{ width: `${barPercent(capacities[key], largest)}%`, background: colors[key] }} />
                </span>
                <span className="bar-value">{formatNumber(capacities[key])}</span>
            </li>
        );
    }
    return <ul className="bar-list">{rows}</ul>;
}





// SECTION 4 - THE PANEL -----------------------------------------------------------------------
export default function SidePanel({
    mapData, demoPack, theme, colorBy, onChangeColorBy, showGenerators, onToggleGenerators,
    selectedFlowgate, onSelectFlowgate, selectedOutage, onSelectOutage,
    scenarioId, onChangeScenario, hour, onChangeHour, playing, onTogglePlaying,
}) {
    /*
    What:   Puts the panel's parts together, top to bottom.
    Input:  as listed in the header
    Output: the panel, or a "no data" note when there is no data
    Why:    Everything that explains or controls the map, in one column.
    */

    // Step 1: Print once what the panel shows (the browser check for this part)
    useEffect(function reportPanel() {
        if (mapData !== null) {
            const summary = mapData.summary;
            console.log(`side panel: ${Object.keys(summary.counts).length} counts, `
                + `${Object.keys(summary.capacity_by_fuel).length} fuels, `
                + `${Object.keys(summary.capacity_by_area).length} areas, ${mapData.interfaces.length} flowgates`);
        }
    }, [mapData]);

    // Step 2: No data: only say how to make it
    if (mapData === null) {
        return <p>No data: run python source/grid_map.py, then open output/grid_map.html.</p>;
    }

    // Step 3: Names and colors for the bars (fuel bars take their family's color, area bars their area's)
    const summary = mapData.summary;
    const fuelLabels = {};
    const fuelColors = {};
    for (const fuel in summary.capacity_by_fuel) {
        fuelLabels[fuel] = FUELS[fuel].label;
        fuelColors[fuel] = FUEL_FAMILY_COLORS[theme][FUELS[fuel].family];
    }
    const areaLabels = {};
    for (const area in summary.capacity_by_area) {
        areaLabels[area] = area;
    }

    // Step 4: The panel, top to bottom
    return (
        <>
            <DemoControls
                demoPack={demoPack}
                scenarioId={scenarioId}
                onChangeScenario={onChangeScenario}
                hour={hour}
                onChangeHour={onChangeHour}
                playing={playing}
                onTogglePlaying={onTogglePlaying}
            />

            <section className="panel-section">
                <ViewSwitches colorBy={colorBy} onChangeColorBy={onChangeColorBy}
                              showGenerators={showGenerators} onToggleGenerators={onToggleGenerators} />
            </section>

            <section className="panel-section">
                <h2>Legend</h2>
                <Legend theme={theme} colorBy={colorBy} showGenerators={showGenerators}
                        largestRatingMw={largestValue(mapData.corridors, "total_rating_mw")} />
            </section>

            {mapData.reference_hub ? (
                <section className="panel-section">
                    <h2>Reference hub and contingency screen</h2>
                    <ReferenceHub data={mapData.reference_hub} selectedOutage={selectedOutage}
                                  onSelectOutage={onSelectOutage} />
                </section>
            ) : null}

            <section className="panel-section">
                <h2>The grid in numbers</h2>
                <CountTable counts={summary.counts} />
            </section>

            <section className="panel-section">
                <h2>Generating capacity (MW)</h2>
                <p className="panel-note">{formatNumber(summary.total_capacity_mw)} MW in all, by fuel and by area.</p>
                <h3 className="legend-title">By fuel</h3>
                <CapacityBars capacities={summary.capacity_by_fuel} labels={fuelLabels} colors={fuelColors} />
                <h3 className="legend-title">By area</h3>
                <CapacityBars capacities={summary.capacity_by_area} labels={areaLabels} colors={AREA_COLORS[theme]} />
            </section>

            <section className="panel-section">
                <h2>Flowgates</h2>
                <p className="panel-note">A flowgate limits the total flow on all circuits between two areas.</p>
                <FlowgateTable interfaces={mapData.interfaces} selectedFlowgate={selectedFlowgate}
                               onSelectFlowgate={onSelectFlowgate} />
            </section>

            <section className="panel-section panel-credits">
                <h2>Sources</h2>
                <p>Grid: ACTIVSg2000, a synthetic grid of Texas from the Texas A&M University Electric Grid Test
                   Case Repository. It is fictional but realistic; no real utility data.</p>
                <p>Geography comes from the MATPOWER/PowerWorld case. Shift factors and outage ranks use the complete
                   simulation CSV topology and the normal 24-hour DC-OPF baseline. Base map: Esri. Map library: Leaflet.</p>
            </section>
        </>
    );
}
