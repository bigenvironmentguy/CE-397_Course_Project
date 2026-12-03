/*
GridMap.jsx: where is the map, and what is drawn on it?

Where it sits in the pipeline (PLAN.md section 6):
    Page.jsx draws it in the map area and tells it what to show (the switches in the side panel).

Receives:
    mapData           the map data from main.jsx, or null (then only the base map is drawn)
    theme             "light" or "dark": which base map and which colors
    colorBy           "voltage" or "area": how lines and substations are colored
    showGenerators    true or false: draw the generator markers or not
    selectedFlowgate  the name of the flowgate picked in the side panel, or null

Draws, bottom to top:
    the base map (Esri light or dark gray) → 1,890 corridors → 1,250 substations → 188 generator
    markers → substation names (zoom 10 and closer) → the popup of whatever was clicked last;
    plus zoom buttons, a scale bar and the credits

-----------------------------------------------------------------------------------------------------------------

GridMap(...)                          Section 4: drawn by Page.jsx
├── reportMapReady(event)             Section 2: once, when the map has opened
├── <CorridorLayer />                 components/CorridorLayer.jsx
├── <SubstationLayer />               components/SubstationLayer.jsx
├── <GeneratorLayer />                components/GeneratorLayer.jsx
├── <NameLabels />                    components/NameLabels.jsx
└── <ZoomToFlowgate />                Section 3: moves the map to a selected flowgate's ties
*/

import L from "leaflet";                                                        // the map library itself
import { useEffect, useState } from "react";                                    // remember the popup; act after a change
import { MapContainer, TileLayer, ScaleControl, Popup, useMap } from "react-leaflet";   // Leaflet's pieces as components
import "leaflet/dist/leaflet.css";                                              // Leaflet's own look (zoom buttons, popups)
import CorridorLayer from "./CorridorLayer.jsx";
import SubstationLayer from "./SubstationLayer.jsx";
import GeneratorLayer from "./GeneratorLayer.jsx";
import NameLabels from "./NameLabels.jsx";





// SECTION 1 - MAP SETTINGS -------------------------------------------------------------------
// TEXAS_BOUNDS: the corners of the substations' area (PLAN 8.2), so the map opens on the whole grid,
// with or without data. Esri's gray base maps have detail up to zoom 16; closer, Leaflet enlarges
// the zoom-16 tiles (the server sends blank tiles beyond 16). One canvas draws all lines and dots
// quickly; tolerance 6 (pixels) makes thin lines easier to click.
const TEXAS_BOUNDS = [[25.9131, -104.624514], [35.830763, -94.367277]];
const TILE_URLS = {
    light: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    dark: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
};
const TILE_CREDITS = "Tiles © Esri: Esri, HERE, Garmin, (c) OpenStreetMap contributors, and the GIS user community";
const DETAILED_ZOOM = 16;
const CLOSEST_ZOOM = 18;
const CANVAS_RENDERER = L.canvas({ tolerance: 6 });





// SECTION 2 - REPORTING THAT THE MAP OPENED --------------------------------------------------
function reportMapReady(event) {
    /*
    What:   Prints the map's starting zoom to the console, once the map has opened.
    Input:  event  Leaflet's "ready" message; event.target is the map
    Output: nothing returned; one console line, e.g. "map: fitted to Texas, zoom 6"
    Why:    The browser check for this step: the line proves the map exists and was fitted to Texas.
    */

    const map = event.target;
    console.log(`map: fitted to Texas, zoom ${map.getZoom()}`);
}





// SECTION 3 - ZOOMING TO A FLOWGATE ----------------------------------------------------------
function ZoomToFlowgate({ corridors, selectedFlowgate }) {
    /*
    What:   When a flowgate is selected, moves the map so all its tie corridors fit on screen.
    Input:  corridors         MAP_DATA.corridors
            selectedFlowgate  the selected flowgate's name, or null
    Output: nothing drawn; the map moves (it stays where it is when the selection is cleared,
            or when the flowgate has no ties)
    Why:    At the scale of Texas the highlighted lines hide under the substation dots; zoomed to
            the border they are easy to see.
    */

    // Step 1: The map itself (useMap works inside MapContainer)
    const map = useMap();

    // Step 2: After each change of selection, collect the ends of its corridors and fit the map to them
    useEffect(function zoomToSelectedFlowgate() {
        if (selectedFlowgate === null) {
            return;
        }
        const tieEnds = [];
        for (const corridor of corridors) {
            if (corridor.flowgate_name === selectedFlowgate) {
                tieEnds.push(corridor.coordinates[0]);
                tieEnds.push(corridor.coordinates[1]);
            }
        }
        if (tieEnds.length > 0) {
            map.fitBounds(tieEnds, { padding: [60, 60], maxZoom: 9 });
        }
    }, [map, corridors, selectedFlowgate]);

    return null;
}

function ZoomToOutage({ corridors, selectedOutage }) {
    const map = useMap();
    useEffect(function zoomToSelectedOutage() {
        if (selectedOutage === null) return;
        const corridor = corridors.find((item) => item.circuits.some((circuit) => circuit.branch_id === selectedOutage));
        if (corridor) map.fitBounds(corridor.coordinates, { padding: [100, 100], maxZoom: 10 });
    }, [map, corridors, selectedOutage]);
    return null;
}





// SECTION 4 - THE MAP ------------------------------------------------------------------------
export default function GridMap({
    mapData, theme, colorBy, showGenerators, selectedFlowgate, selectedOutage,
    hourLoading, hourLmps, priceRange, hour,
}) {
    /*
    What:   Draws the base map and, when there is data, the grid's layers on top of it.
    Input:  as listed in the header
    Output: the map, filling the map area (its size comes from .grid-map in styles.css)
    Why:    The one place that decides what is on the map and in which order.
    */

    // Step 1: The popup box: what it says and where, or null when nothing was clicked yet.
    // The layers receive setPopup itself as "onOpenPopup", and call it with the clicked item's popup.
    const [popup, setPopup] = useState(null);

    // Step 2: The grid's layers (only when there is data). redrawKey changes with the coloring or
    // the flowgate; both layers then redraw everything, lines first, so the dots stay on top.
    let gridLayers = null;
    if (mapData !== null) {
        const redrawKey = `${colorBy} ${selectedFlowgate} ${selectedOutage} ${hour}`;

        // Generators are hidden while the map is colored by area: their colors would mix with the areas'
        let generatorLayer = null;
        if (showGenerators && colorBy === "voltage") {
            generatorLayer = (
                <GeneratorLayer generatorGroups={mapData.generator_groups} theme={theme} />
            );
        }

        gridLayers = (
            <>
                <CorridorLayer corridors={mapData.corridors} theme={theme} colorBy={colorBy}
                               selectedFlowgate={selectedFlowgate} selectedOutage={selectedOutage}
                               hourLoading={hourLoading}
                               redrawKey={redrawKey} onOpenPopup={setPopup} />
                <SubstationLayer substations={mapData.substations} theme={theme} colorBy={colorBy}
                                 hourLmps={hourLmps} priceRange={priceRange || { min: 0, max: 1 }}
                                 redrawKey={redrawKey} onOpenPopup={setPopup} />
                {generatorLayer}
                <NameLabels substations={mapData.substations} />
                <ZoomToFlowgate corridors={mapData.corridors} selectedFlowgate={selectedFlowgate} />
                <ZoomToOutage corridors={mapData.corridors} selectedOutage={selectedOutage} />
            </>
        );
    }

    // Step 3: The popup, where the last click was (maxHeight: long tables scroll inside it)
    let popupBox = null;
    if (popup !== null) {
        popupBox = (
            <Popup position={popup.position} maxWidth={420} maxHeight={360}>
                {popup.content}
            </Popup>
        );
    }

    // Step 4: The map. Whole zoom steps only (Leaflet's default): between steps the tiles would be
    // stretched and show seams. key={theme} swaps the whole base map when the theme changes.
    return (
        <MapContainer
            className="grid-map"
            bounds={TEXAS_BOUNDS}
            maxZoom={CLOSEST_ZOOM}
            renderer={CANVAS_RENDERER}
            whenReady={reportMapReady}
        >
            <TileLayer
                key={theme}
                url={TILE_URLS[theme]}
                attribution={TILE_CREDITS}
                maxNativeZoom={DETAILED_ZOOM}
                maxZoom={CLOSEST_ZOOM}
            />
            <ScaleControl position="bottomleft" />
            {gridLayers}
            {popupBox}
        </MapContainer>
    );
}
