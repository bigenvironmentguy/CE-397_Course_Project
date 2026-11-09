/*
NameLabels.jsx: which substation names are written on the map?

Where it sits in the pipeline (PLAN.md section 6):
    GridMap.jsx draws it inside the map. It follows the map's zoom and position by itself.

Receives:
    substations   MAP_DATA.substations (their names and coordinates)

Draws:
    from zoom 10 on (about a county on screen), the names of the substations in view; nothing when
    zoomed out further, where 1,250 names would cover the map.

-----------------------------------------------------------------------------------------------------------------

NameLabels({ substations })           Section 2: drawn by GridMap.jsx
└── labelIcon(name)                   Section 1: one per name in view
*/

import L from "leaflet";                                            // for L.divIcon, a marker made of HTML
import { useState } from "react";                                   // remember the current zoom and view
import { Marker, useMap, useMapEvents } from "react-leaflet";       // a marker; the map and its events





// SECTION 1 - ONE LABEL -----------------------------------------------------------------------
function labelIcon(name) {
    /*
    What:   Makes the text label for one substation name.
    Input:  name  the substation's name, e.g. "ODESSA 1"
    Output: a Leaflet icon holding the name (its look: .substation-label in styles.css Section 6)
    Why:    The name goes in as plain text (textContent), never as HTML, so no name can break the page.
    */

    const label = document.createElement("span");
    label.textContent = name;

    // iconSize null: the label is as wide as its text; iconAnchor: start 7 px right of the dot
    return L.divIcon({ className: "substation-label", html: label, iconSize: null, iconAnchor: [-7, 7] });
}





// SECTION 2 - THE LABELS ----------------------------------------------------------------------
// The zoom from which names appear (Texas fills the screen at about 6; each step doubles the scale)
const FIRST_LABEL_ZOOM = 10;

export default function NameLabels({ substations }) {
    /*
    What:   Writes the names of the substations in view, once the map is zoomed in far enough.
    Input:  substations  MAP_DATA.substations
    Output: one label per substation in view (none below zoom 10)
    Why:    Names help find a place, but only where there is room for them.
    */

    // Step 1: Remember the map's zoom and visible area, and update both after every move or zoom
    const map = useMap();
    const [view, setView] = useState({ zoom: map.getZoom(), bounds: map.getBounds() });

    function updateView() {
        setView({ zoom: map.getZoom(), bounds: map.getBounds() });
    }
    useMapEvents({ moveend: updateView, zoomend: updateView });

    // Step 2: Zoomed out: no labels
    if (view.zoom < FIRST_LABEL_ZOOM) {
        return null;
    }

    // Step 3: Zoomed in: one label per substation inside the visible area (labels can't be clicked)
    const labels = [];
    for (const substation of substations) {
        const position = [substation.latitude, substation.longitude];
        if (view.bounds.contains(position)) {
            labels.push(
                <Marker key={substation.id} position={position} icon={labelIcon(substation.name)}
                        interactive={false} />
            );
        }
    }
    return <>{labels}</>;
}
