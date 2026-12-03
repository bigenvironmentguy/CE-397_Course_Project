/*
SubstationLayer.jsx: how is each substation drawn on the map?

Where it sits in the pipeline (PLAN.md section 6):
    GridMap.jsx draws it above the corridors and under the generators. A click on a dot hands its
    popup (Popups.jsx) to GridMap.

Receives:
    substations   MAP_DATA.substations: 1,250 points (grid_map.py Section 5)
    theme         "light" or "dark"
    colorBy       "voltage" (dot colored by its highest voltage) or "area" (by its area)
    redrawKey     changes whenever the lines are redrawn; the dots are then redrawn too, after the
                  lines, so they stay on top (set by GridMap.jsx)
    onOpenPopup   GridMap's function that opens the popup box

Draws:
    1,250 dots. A dark ring marks the 266 substations with a transformer inside (a voltage change);
    the others have a thin light ring that keeps overlapping dots apart.
    Console: "drawn 1250 substations (266 ringed), colored by voltage"

-----------------------------------------------------------------------------------------------------------------

SubstationLayer(...)                  Section 2: drawn by GridMap.jsx
└── buildSubstationDots(...)          Section 1: once per change of theme or coloring
*/

import { useMemo } from "react";                                    // remember the dots between redraws
import { CircleMarker } from "react-leaflet";                       // one dot on the map
import { VOLTAGE_COLORS, AREA_COLORS, MAP_COLORS, priceColor } from "../colors.js";
import { SubstationPopup } from "./Popups.jsx";





// SECTION 1 - ALL THE DOTS --------------------------------------------------------------------
// Dot size in pixels (radius: the distance from the center to the edge; the dot is 8 px across)
const DOT_RADIUS_PX = 4;

function buildSubstationDots(substations, theme, colorBy, hourLmps, priceRange, redrawKey, onOpenPopup) {
    /*
    What:   Builds the 1,250 dots and prints how many were drawn.
    Input:  as received by SubstationLayer (see the header)
    Output: a list of <CircleMarker> elements
    Why:    One dot per substation, the map's points; the color tells the voltage or the area.
    */

    // Step 1: What a click does: find the clicked substation by its number, open its popup
    function handleSubstationClick(event) {
        const substationNumber = event.target.options.substationNumber;
        const substation = substations[substationNumber];
        const lmp = hourLmps ? hourLmps[substationNumber] : null;
        onOpenPopup({
            position: event.latlng,
            content: <SubstationPopup substation={substation} lmp={lmp} />,
        });
    }

    // Step 2: One dot per substation
    const dots = [];
    let ringedCount = 0;
    for (let substationNumber = 0; substationNumber < substations.length; substationNumber++) {
        const substation = substations[substationNumber];

        // The fill: its highest voltage (voltages_kv is listed highest first), or its area
        let fillColor = VOLTAGE_COLORS[theme][substation.voltages_kv[0]];
        if (colorBy === "area") {
            fillColor = AREA_COLORS[theme][substation.area];
        }
        if (colorBy === "shift" || colorBy === "outage" || colorBy === "loading") {
            fillColor = MAP_COLORS[theme].quietLine;
        }
        if (colorBy === "price") {
            const lmp = hourLmps ? hourLmps[substationNumber] : null;
            fillColor = priceColor(theme, lmp, priceRange.min, priceRange.max);
        }

        // The ring: dark and thicker when a transformer is inside
        let ringColor = MAP_COLORS[theme].markerRing;
        let ringWidth = 1;
        if (substation.has_transformer) {
            ringColor = MAP_COLORS[theme].ink;
            ringWidth = 1.5;
            ringedCount = ringedCount + 1;
        }
        let radius = DOT_RADIUS_PX;
        if (substation.is_reference_hub) {
            fillColor = "#7b3294";
            ringColor = MAP_COLORS[theme].ink;
            ringWidth = 3;
            radius = 8;
        } else if (substation.is_study_bus) {
            fillColor = "#008837";
            ringColor = MAP_COLORS[theme].ink;
            ringWidth = 2.5;
            radius = 7;
        }

        dots.push(
            <CircleMarker
                key={`${substation.id} ${redrawKey}`}
                center={[substation.latitude, substation.longitude]}
                radius={radius}
                pathOptions={{ color: ringColor, weight: ringWidth, fillColor: fillColor, fillOpacity: 1 }}
                substationNumber={substationNumber}
                eventHandlers={{ click: handleSubstationClick }}
            />
        );
    }

    // Step 3: Report in the console (the browser check for this layer)
    console.log(`drawn ${dots.length} substations (${ringedCount} ringed), colored by ${colorBy}`);

    return dots;
}





// SECTION 2 - THE LAYER -----------------------------------------------------------------------
export default function SubstationLayer({
    substations, theme, colorBy, hourLmps, priceRange, redrawKey, onOpenPopup,
}) {
    /*
    What:   Draws the substations on the map.
    Input:  as listed in the header
    Output: the 1,250 dots
    Why:    useMemo rebuilds the dots only when the theme, the coloring or the redraw key changes.
    */

    const dots = useMemo(
        function buildDots() {
            return buildSubstationDots(
                substations, theme, colorBy, hourLmps, priceRange, redrawKey, onOpenPopup
            );
        },
        [substations, theme, colorBy, hourLmps, priceRange, redrawKey, onOpenPopup]
    );

    return <>{dots}</>;
}
