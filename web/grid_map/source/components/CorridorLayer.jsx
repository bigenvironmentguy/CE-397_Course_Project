/*
CorridorLayer.jsx: how is each corridor drawn on the map?

Where it sits in the pipeline (PLAN.md section 6):
    GridMap.jsx draws it inside the map, under the substations. A click on a line hands its popup
    (Popups.jsx) to GridMap.

Receives:
    corridors         MAP_DATA.corridors: 1,890 lines, one per pair of substations (grid_map.py Section 6)
    theme             "light" or "dark"
    colorBy           "voltage" (lines in four blues) or "area" (lines gray, ties dark)
    selectedFlowgate  the name of the flowgate picked in the side panel, or null
    redrawKey         changes whenever the lines must be redrawn in a new order (set by GridMap.jsx)
    onOpenPopup       GridMap's function that opens the popup box

Draws:
    1,890 lines: color by voltage, width by total rating; 115 kV first so 500 kV lies on top;
    highlighted lines (ties, the selected flowgate) last, so they lie on top of everything.
    Console: "drawn 1890 corridors (115 kV 1006 · 161 kV 548 · 230 kV 182 · 500 kV 154), colored by voltage"

-----------------------------------------------------------------------------------------------------------------

CorridorLayer(...)                    Section 3: drawn by GridMap.jsx
└── buildCorridorLines(...)           Section 2: once per change of theme, coloring or flowgate
    └── corridorStyle(...)  × 1,890   Section 1
*/

import { useMemo } from "react";                                    // remember the lines between redraws
import { Polyline } from "react-leaflet";                           // one line on the map
import { VOLTAGE_CLASSES, VOLTAGE_COLORS, MAP_COLORS, SHIFT_COLORS, OUTAGE_COLORS, loadingColor } from "../colors.js";
import { lineWidth, largestValue } from "../sizes.js";
import { CorridorPopup } from "./Popups.jsx";





// SECTION 1 - THE LOOK OF ONE CORRIDOR --------------------------------------------------------
function corridorStyle(corridor, largestRatingMw, theme, colorBy, selectedFlowgate, selectedOutage, loadingPct) {
    /*
    What:   Decides the color, width and see-through level of one corridor.
    Input:  corridor          one entry of MAP_DATA.corridors
            largestRatingMw   the largest total_rating_mw, for the width scale
            theme, colorBy, selectedFlowgate   as received by CorridorLayer (see the header)
    Output: { color, weight, opacity, isHighlighted }  (weight = width in pixels, Leaflet's word)
    Why:    Every rule about how a line looks sits here, in one place, in plain if-statements.
    */

    // Step 1: The normal look: blue by voltage, width by rating
    let color = VOLTAGE_COLORS[theme][corridor.voltage_kv];
    let weight = lineWidth(corridor.total_rating_mw, largestRatingMw);
    let opacity = 0.9;
    let isHighlighted = false;

    // Step 2: Colored by area: lines step back to gray, and the ties between areas turn dark
    if (colorBy === "area") {
        color = MAP_COLORS[theme].quietLine;
        if (corridor.is_tie) {
            color = MAP_COLORS[theme].ink;
            weight = weight + 1.5;
            isHighlighted = true;
        }
    }

    if (colorBy === "shift") {
        const value = corridor.ptdf || 0;
        color = SHIFT_COLORS[theme].neutral;
        if (value >= 0.05) color = SHIFT_COLORS[theme].strongPositive;
        else if (value >= 0.01) color = SHIFT_COLORS[theme].positive;
        else if (value <= -0.05) color = SHIFT_COLORS[theme].strongNegative;
        else if (value <= -0.01) color = SHIFT_COLORS[theme].negative;
        weight = 1.5 + 5 * Math.min(corridor.max_abs_ptdf || 0, 0.25) / 0.25;
    }

    if (colorBy === "outage") {
        const rank = corridor.best_outage_rank;
        color = OUTAGE_COLORS[theme].other;
        if (rank !== null && rank <= 10) color = OUTAGE_COLORS[theme].top10;
        else if (rank !== null && rank <= 50) color = OUTAGE_COLORS[theme].top50;
        else if (rank !== null && rank <= 200) color = OUTAGE_COLORS[theme].top200;
        weight = rank !== null && rank <= 10 ? weight + 2 : weight;
    }

    if (colorBy === "loading") {
        color = loadingColor(theme, loadingPct);
        weight = 1.5 + 4 * Math.min((loadingPct || 0) / 100, 1.25);
        if ((loadingPct || 0) >= 100) {
            weight = weight + 1.5;
            isHighlighted = true;
        }
    }

    // Step 3: A flowgate is selected: its ties stand out, every other line fades
    if (selectedFlowgate !== null) {
        if (corridor.flowgate_name === selectedFlowgate) {
            color = MAP_COLORS[theme].ink;
            weight = weight + 3;
            isHighlighted = true;
        } else {
            opacity = 0.25;
            isHighlighted = false;
        }
    }


    if (selectedOutage !== null) {
        if (corridor.circuits.some((circuit) => circuit.branch_id === selectedOutage)) {
            color = MAP_COLORS[theme].ink;
            weight = weight + 4;
            opacity = 1;
            isHighlighted = true;
        } else {
            opacity = 0.18;
            isHighlighted = false;
        }
    }

    return { color, weight, opacity, isHighlighted };
}





// SECTION 2 - ALL THE LINES -------------------------------------------------------------------
function buildCorridorLines(corridors, theme, colorBy, selectedFlowgate, selectedOutage, hourLoading, redrawKey, onOpenPopup) {
    /*
    What:   Builds the 1,890 map lines, in drawing order, and prints how many were drawn.
    Input:  as received by CorridorLayer (see the header)
    Output: a list of <Polyline> elements: the normal lines by voltage (115 kV first), then the
            highlighted ones
    Why:    Leaflet paints lines in the order they arrive, so the order of this list is the order
            of the layers on the map.
    */

    // Step 1: What a click does: find the clicked corridor by its number, open its popup
    function handleCorridorClick(event) {
        const corridorNumber = event.target.options.corridorNumber;
        const corridor = corridors[corridorNumber];
        const loadingPct = hourLoading ? hourLoading[corridorNumber] : null;
        onOpenPopup({
            position: event.latlng,
            content: <CorridorPopup corridor={corridor} loadingPct={loadingPct} />,
        });
    }

    // Step 2: The largest rating, so the widest line is 6 px
    const largestRatingMw = largestValue(corridors, "total_rating_mw");

    // Step 3: One line per corridor, voltage class by voltage class (the highlighted ones wait)
    const normalLines = [];
    const highlightedLines = [];
    const linesPerVoltage = {};
    for (const voltage of VOLTAGE_CLASSES) {
        linesPerVoltage[voltage] = 0;
        for (let corridorNumber = 0; corridorNumber < corridors.length; corridorNumber++) {
            const corridor = corridors[corridorNumber];
            if (corridor.voltage_kv !== voltage) {
                continue;
            }
            linesPerVoltage[voltage] = linesPerVoltage[voltage] + 1;

            // The key names the line for React. It ends with redrawKey (see GridMap.jsx), so when the
            // view changes every line is removed and added again, and Leaflet paints them in this
            // list's order (an existing line would otherwise keep its old place in the stack)
            const loadingPct = hourLoading ? hourLoading[corridorNumber] : null;
            const style = corridorStyle(
                corridor, largestRatingMw, theme, colorBy, selectedFlowgate, selectedOutage, loadingPct
            );
            const key = `${corridor.from_substation}-${corridor.to_substation} ${redrawKey}`;

            const line = (
                <Polyline
                    key={key}
                    positions={corridor.coordinates}
                    pathOptions={{ color: style.color, weight: style.weight, opacity: style.opacity }}
                    corridorNumber={corridorNumber}
                    eventHandlers={{ click: handleCorridorClick }}
                />
            );
            if (style.isHighlighted) {
                highlightedLines.push(line);
            } else {
                normalLines.push(line);
            }
        }
    }

    // Step 4: Report in the console (the browser check for this layer)
    const perVoltageTexts = [];
    for (const voltage of VOLTAGE_CLASSES) {
        perVoltageTexts.push(`${voltage} kV ${linesPerVoltage[voltage]}`);
    }
    let report = `drawn ${normalLines.length + highlightedLines.length} corridors (${perVoltageTexts.join(" · ")}), colored by ${colorBy}`;
    if (highlightedLines.length > 0) {
        report = report + `, ${highlightedLines.length} highlighted`;
    }
    console.log(report);

    return normalLines.concat(highlightedLines);
}





// SECTION 3 - THE LAYER -----------------------------------------------------------------------
export default function CorridorLayer({
    corridors, theme, colorBy, selectedFlowgate, selectedOutage, hourLoading, redrawKey, onOpenPopup,
}) {
    /*
    What:   Draws the corridors on the map.
    Input:  as listed in the header
    Output: the 1,890 lines
    Why:    useMemo keeps the lines between redraws and rebuilds them only when one of the listed
            settings changes (not, say, every time a popup opens).
    */

    const lines = useMemo(
        function buildLines() {
            return buildCorridorLines(
                corridors, theme, colorBy, selectedFlowgate, selectedOutage, hourLoading, redrawKey, onOpenPopup
            );
        },
        [corridors, theme, colorBy, selectedFlowgate, selectedOutage, hourLoading, redrawKey, onOpenPopup]
    );

    return <>{lines}</>;
}
