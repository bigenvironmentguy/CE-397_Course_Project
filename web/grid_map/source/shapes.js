/*
shapes.js: what does each generator shape look like?

Where it sits in the pipeline (PLAN.md section 6):
    colors.js gives each fuel a shape name (gas "circle", wind "triangle", ...). This file draws
    those shapes: GeneratorLayer.jsx for the markers on the map, Legend.jsx for the side panel.

How a shape is written: as an SVG "path", a list of pen moves on a 100 × 100 drawing sheet:
    M x y = move the pen to (x, y)    L x y = draw a straight line to (x, y)
    H x / V y = draw a horizontal / vertical line    A ... = draw an arc    C ... = draw a curve
    Z = close the shape back to its start
The sheet is then shrunk or enlarged to the marker's size, so one drawing serves every size.

-----------------------------------------------------------------------------------------------------------------

SHAPE_PATHS                            Section 1: the six drawings
shapeSvgText(shape, fill, outline)     Section 2: one drawing as text, for a map marker
*/





// SECTION 1 - THE SIX DRAWINGS ----------------------------------------------------------------
export const SHAPE_PATHS = {
    circle: "M 50 6 A 44 44 0 1 1 49.9 6 Z",
    square: "M 12 12 H 88 V 88 H 12 Z",
    hexagon: "M 50 4 L 90 27 L 90 73 L 50 96 L 10 73 L 10 27 Z",
    triangle: "M 50 6 L 95 88 L 5 88 Z",
    diamond: "M 50 3 L 97 50 L 50 97 L 3 50 Z",
    drop: "M 50 4 C 50 4 84 44 84 64 A 34 34 0 0 1 16 64 C 16 44 50 4 50 4 Z",
};

// The outline keeps its width whatever the marker's size (non-scaling-stroke), so small markers
// still get a visible edge against the gray map
export const OUTLINE_WIDTH_PX = 1.5;





// SECTION 2 - ONE DRAWING AS TEXT -------------------------------------------------------------
export function shapeSvgText(shape, fill, outline) {
    /*
    What:   Writes one shape as SVG text, the form Leaflet needs for a map marker.
    Input:  shape    a shape name from colors.js, e.g. "triangle"
            fill     the fill color, e.g. "#1baf7a"
            outline  the outline color
    Output: text such as '<svg viewBox="0 0 100 100"><path d="M 50 6 ..." fill="#1baf7a" .../></svg>'
    Why:    Leaflet places markers as small pieces of HTML text; the legend draws the same path
            directly (Legend.jsx), so the two always match.
    */

    return `<svg viewBox="0 0 100 100" width="100%" height="100%">`
        + `<path d="${SHAPE_PATHS[shape]}" fill="${fill}" fill-opacity="0.9" stroke="${outline}" `
        + `stroke-width="${OUTLINE_WIDTH_PX}" vector-effect="non-scaling-stroke"/></svg>`;
}
