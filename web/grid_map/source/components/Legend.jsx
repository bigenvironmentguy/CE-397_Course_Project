/*
Legend.jsx: what do the colors, widths and shapes on the map mean?

Where it sits in the pipeline (PLAN.md section 6):
    SidePanel.jsx draws it under the view switches. It follows the same switches as the map, so it
    always explains what is on the map right now.

Receives:
    theme             "light" or "dark"
    colorBy           "voltage" or "area"
    showGenerators    true or false
    largestRatingMw   the largest corridor rating, so the sample widths match the map's

Draws:
    voltage coloring: the four voltages, three sample line widths, the ringed dot;
    area coloring:    the eight areas and what dark lines mean;
    generators:       the six fuel shapes in their family colors (voltage coloring only)

-----------------------------------------------------------------------------------------------------------------

Legend(...)                           Section 3: drawn by SidePanel.jsx
├── LegendRow({ symbol, label })      Section 1
└── FuelSymbol({ fuel, theme })       Section 2
*/

import { VOLTAGE_CLASSES, VOLTAGE_COLORS, AREA_COLORS, FUELS, FUEL_FAMILY_COLORS, MAP_COLORS, SHIFT_COLORS, OUTAGE_COLORS, LOADING_COLORS, PRICE_COLORS } from "../colors.js";
import { SHAPE_PATHS, OUTLINE_WIDTH_PX } from "../shapes.js";
import { lineWidth } from "../sizes.js";
import { formatNumber } from "../format.js";





// SECTION 1 - ONE ROW OF THE LEGEND -----------------------------------------------------------
function LegendRow({ symbol, label }) {
    /*
    What:   One legend row: a small symbol, then its meaning.
    Input:  symbol  what to draw on the left (a line, a dot or a shape)
            label   the text on the right
    Output: one row
    Why:    Every row looks the same, whatever the symbol.
    */

    return (
        <li className="legend-row">
            <span className="legend-symbol">{symbol}</span>
            <span>{label}</span>
        </li>
    );
}





// SECTION 2 - ONE FUEL SHAPE ------------------------------------------------------------------
function FuelSymbol({ fuel, theme }) {
    /*
    What:   Draws one fuel's shape in its family color, as on the map.
    Input:  fuel   a key of FUELS (colors.js), e.g. "wind"
            theme  "light" or "dark"
    Output: a 16-pixel drawing
    Why:    The same drawing as the map marker (shapes.js), so the legend can't drift from the map.
    */

    const fill = FUEL_FAMILY_COLORS[theme][FUELS[fuel].family];
    return (
        <svg viewBox="0 0 100 100" width="16" height="16">
            <path d={SHAPE_PATHS[FUELS[fuel].shape]} fill={fill} fillOpacity="0.9" stroke={MAP_COLORS[theme].ink}
                  strokeWidth={OUTLINE_WIDTH_PX} vectorEffect="non-scaling-stroke" />
        </svg>
    );
}





// SECTION 3 - THE LEGEND ----------------------------------------------------------------------
// Sample corridor ratings for the width rows (inside the data's range of 98 to 6,292 MW)
const SAMPLE_RATINGS_MW = [250, 1500, 6000];

export default function Legend({ theme, colorBy, showGenerators, largestRatingMw }) {
    /*
    What:   Explains every color, width and shape currently on the map.
    Input:  as listed in the header
    Output: one to three short lists
    Why:    Colors alone never carry meaning on this page: each one is named here (and in the popups).
    */

    // Step 1: Voltage coloring: four voltages, three widths, the ring
    const colorRows = [];
    if (colorBy === "voltage") {
        for (const voltage of VOLTAGE_CLASSES) {
            const color = VOLTAGE_COLORS[theme][voltage];
            colorRows.push(
                <LegendRow key={voltage} label={`${voltage} kV`} symbol={
                    <>
                        <span className="legend-line" style={{ background: color, height: "3px" }} />
                        <span className="legend-dot" style={{ background: color }} />
                    </>
                } />
            );
        }
        for (const rating of SAMPLE_RATINGS_MW) {
            const width = lineWidth(rating, largestRatingMw);
            colorRows.push(
                <LegendRow key={rating} label={`${formatNumber(rating)} MW total rating`} symbol={
                    <span className="legend-line" style={{ background: MAP_COLORS[theme].ink, height: `${width}px` }} />
                } />
            );
        }
        colorRows.push(
            <LegendRow key="ring" label="Ringed dot: a transformer inside (the voltage changes there)" symbol={
                <span className="legend-dot legend-dot-ringed" style={{ background: VOLTAGE_COLORS[theme][230] }} />
            } />
        );
    }

    // Step 2: Area coloring: eight areas, then gray and dark lines
    if (colorBy === "area") {
        for (const area in AREA_COLORS[theme]) {
            colorRows.push(
                <LegendRow key={area} label={area} symbol={
                    <span className="legend-dot" style={{ background: AREA_COLORS[theme][area] }} />
                } />
            );
        }
        colorRows.push(
            <LegendRow key="quiet" label="Corridor inside an area" symbol={
                <span className="legend-line" style={{ background: MAP_COLORS[theme].quietLine, height: "3px" }} />
            } />
        );
        colorRows.push(
            <LegendRow key="tie" label="Tie: a corridor between two areas" symbol={
                <span className="legend-line" style={{ background: MAP_COLORS[theme].ink, height: "4px" }} />
            } />
        );
    }

    if (colorBy === "shift") {
        const entries = [
            [SHIFT_COLORS[theme].strongNegative, "PTDF ≤ −5%"],
            [SHIFT_COLORS[theme].negative, "PTDF −5% to −1%"],
            [SHIFT_COLORS[theme].neutral, "PTDF between −1% and +1%"],
            [SHIFT_COLORS[theme].positive, "PTDF +1% to +5%"],
            [SHIFT_COLORS[theme].strongPositive, "PTDF ≥ +5%"],
        ];
        for (const [color, label] of entries) {
            colorRows.push(<LegendRow key={label} label={label} symbol={<span className="legend-line" style={{ background: color, height: "4px" }} />} />);
        }
        colorRows.push(<LegendRow key="hub" label="Purple: simulation reference hub" symbol={<span className="legend-dot" style={{ background: "#7b3294" }} />} />);
        colorRows.push(<LegendRow key="study" label="Green: study injection / data-center bus" symbol={<span className="legend-dot" style={{ background: "#008837" }} />} />);
    }

    if (colorBy === "outage") {
        const entries = [
            [OUTAGE_COLORS[theme].top10, "LODF screen rank 1–10"],
            [OUTAGE_COLORS[theme].top50, "Rank 11–50"],
            [OUTAGE_COLORS[theme].top200, "Rank 51–200"],
            [OUTAGE_COLORS[theme].other, "Rank below 200 or not screened"],
        ];
        for (const [color, label] of entries) {
            colorRows.push(<LegendRow key={label} label={label} symbol={<span className="legend-line" style={{ background: color, height: "4px" }} />} />);
        }
    }

    if (colorBy === "loading") {
        const entries = [
            [LOADING_COLORS[theme].low, "Loading under 70%"],
            [LOADING_COLORS[theme].mid, "Loading 70–100%"],
            [LOADING_COLORS[theme].high, "At or over rating (≥ 100%)"],
            [LOADING_COLORS[theme].offline, "No flow in selected hour"],
        ];
        for (const [color, label] of entries) {
            colorRows.push(<LegendRow key={label} label={label} symbol={<span className="legend-line" style={{ background: color, height: "4px" }} />} />);
        }
    }

    if (colorBy === "price") {
        const entries = [
            [PRICE_COLORS[theme].low, "Lower LMP"],
            [PRICE_COLORS[theme].mid, "Mid LMP"],
            [PRICE_COLORS[theme].high, "Higher LMP"],
            [PRICE_COLORS[theme].missing, "No price for this substation"],
        ];
        for (const [color, label] of entries) {
            colorRows.push(<LegendRow key={label} label={label} symbol={<span className="legend-dot" style={{ background: color }} />} />);
        }
    }

    // Step 3: Generators (only drawn with voltage coloring)
    let generatorPart = null;
    if (showGenerators && colorBy === "voltage") {
        const fuelRows = [];
        for (const fuel in FUELS) {
            fuelRows.push(
                <LegendRow key={fuel} label={`${FUELS[fuel].label} (${FUELS[fuel].family})`}
                           symbol={<FuelSymbol fuel={fuel} theme={theme} />} />
            );
        }
        generatorPart = (
            <>
                <h3 className="legend-title">Generators</h3>
                <p className="panel-note">One marker per fuel per substation; its area grows with capacity.
                    Click its center to open the substation, which lists every unit.</p>
                <ul className="legend-list">{fuelRows}</ul>
            </>
        );
    }
    if (showGenerators && colorBy === "area") {
        generatorPart = <p className="panel-note">Generators are hidden while coloring by area (their colors would mix with the areas').</p>;
    }

    let colorTitle = "Lines and substations by voltage";
    if (colorBy === "area") {
        colorTitle = "Substations by area";
    }
    if (colorBy === "shift") colorTitle = "Line shift factors (PTDF)";
    if (colorBy === "outage") colorTitle = "Line-outage consequence screen";
    if (colorBy === "loading") colorTitle = "Line loading in selected hour";
    if (colorBy === "price") colorTitle = "Nodal prices (LMP) in selected hour";

    return (
        <>
            <h3 className="legend-title">{colorTitle}</h3>
            <ul className="legend-list">{colorRows}</ul>
            {generatorPart}
        </>
    );
}
