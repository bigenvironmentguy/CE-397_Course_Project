/*
GeneratorLayer.jsx: how is each generator group drawn on the map?

Where it sits in the pipeline (PLAN.md section 6):
    GridMap.jsx draws it above the substations, when "Show generators" is ticked in the side panel.

Receives:
    generatorGroups   MAP_DATA.generator_groups: 188 groups, the units of one fuel at one substation
                      (grid_map.py Section 7)
    theme             "light" or "dark"

Draws:
    188 markers: shape by fuel, color by fuel family (colors.js, shapes.js), area by capacity;
    the smaller markers sit on top of the bigger ones, so none is hidden.
    The markers can't be clicked: a click goes through to the substation dot underneath, whose
    popup lists every unit (fuel, MW). Otherwise the marker would cover that dot.
    Console: "drawn 188 generator markers (gas 79 · coal 16 · nuclear 2 · wind 75 · solar 8 · hydro 8)"

-----------------------------------------------------------------------------------------------------------------

GeneratorLayer(...)                   Section 2: drawn by GridMap.jsx
└── buildGeneratorMarkers(...)        Section 1: once per change of theme
*/

import L from "leaflet";                                                    // for L.divIcon, a marker made of HTML
import { useMemo } from "react";                                            // remember the markers between redraws
import { Marker } from "react-leaflet";                                     // one marker on the map
import { FUELS, FUEL_FAMILY_COLORS, MAP_COLORS } from "../colors.js";
import { shapeSvgText } from "../shapes.js";
import { markerSize, largestValue } from "../sizes.js";





// SECTION 1 - ALL THE MARKERS -----------------------------------------------------------------
function buildGeneratorMarkers(generatorGroups, theme) {
    /*
    What:   Builds the 188 generator markers and prints how many of each fuel were drawn.
    Input:  as received by GeneratorLayer (see the header)
    Output: a list of <Marker> elements
    Why:    One marker per fuel per substation (544 units sit at only 188 substations).
    */

    // Step 1: The largest capacity, so the biggest marker is 34 px across
    const largestCapacityMw = largestValue(generatorGroups, "capacity_mw");

    // Step 2: One marker per group
    const markers = [];
    const markersPerFuel = {};
    for (const fuel in FUELS) {
        markersPerFuel[fuel] = 0;
    }
    for (const group of generatorGroups) {
        const fuel = FUELS[group.fuel];
        markersPerFuel[group.fuel] = markersPerFuel[group.fuel] + 1;

        // The marker is a small drawing (shapes.js) placed with its center on the substation
        const size = markerSize(group.capacity_mw, largestCapacityMw);
        const fill = FUEL_FAMILY_COLORS[theme][fuel.family];
        const icon = L.divIcon({
            className: "generator-marker",
            html: shapeSvgText(fuel.shape, fill, MAP_COLORS[theme].ink),
            iconSize: [size, size],
        });

        // Leaflet stacks markers by their zIndexOffset: the bigger the capacity, the lower it sits.
        // interactive={false}: clicks pass through to the substation dot underneath
        markers.push(
            <Marker
                key={`${group.substation_id}-${group.fuel}`}
                position={[group.latitude, group.longitude]}
                icon={icon}
                zIndexOffset={-Math.round(group.capacity_mw)}
                interactive={false}
            />
        );
    }

    // Step 3: Report in the console (the browser check for this layer)
    const perFuelTexts = [];
    for (const fuel in FUELS) {
        perFuelTexts.push(`${fuel} ${markersPerFuel[fuel]}`);
    }
    console.log(`drawn ${markers.length} generator markers (${perFuelTexts.join(" · ")})`);

    return markers;
}





// SECTION 2 - THE LAYER -----------------------------------------------------------------------
export default function GeneratorLayer({ generatorGroups, theme }) {
    /*
    What:   Draws the generator markers on the map.
    Input:  as listed in the header
    Output: the 188 markers
    Why:    useMemo rebuilds the markers only when the theme changes.
    */

    const markers = useMemo(
        function buildMarkers() {
            return buildGeneratorMarkers(generatorGroups, theme);
        },
        [generatorGroups, theme]
    );

    return <>{markers}</>;
}
