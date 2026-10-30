/*
sizes.js: how thick is a line, how big is a marker, how long is a bar?

Where it sits in the pipeline (PLAN.md section 6):
    The map layers and the side panel call these functions. They only turn numbers from the data
    into sizes on the screen; they never change or add up the data (Python does every calculation).

Why square roots (Sections 1 and 2): a 6,292 MW corridor next to a 98 MW one, drawn in proportion,
would be 64 times wider, so the small ones would vanish. With a square root the big one is 8 times
wider instead. For markers it means the marker's AREA grows in proportion to MW, which is how the
eye compares the size of shapes.

-----------------------------------------------------------------------------------------------------------------

lineWidth(ratingMw, largestRatingMw)          Section 1: CorridorLayer.jsx
markerSize(capacityMw, largestCapacityMw)     Section 2: GeneratorLayer.jsx
barPercent(value, largestValue)               Section 3: SidePanel.jsx
largestValue(items, key)                      Section 4: all three, for "the largest one"
*/





// SECTION 1 - LINE WIDTH ----------------------------------------------------------------------
// 1 px for the smallest corridor, 6 px for the largest (PLAN.md 6.3)
const THINNEST_LINE_PX = 1;
const THICKEST_LINE_PX = 6;

export function lineWidth(ratingMw, largestRatingMw) {
    /*
    What:   The width of a corridor on the map, from its total rating.
    Input:  ratingMw         the corridor's total_rating_mw (98 to 6,292 MW)
            largestRatingMw  the largest total_rating_mw of all corridors
    Output: a width in screen pixels, between 1 and 6
    Why:    Thicker means more transfer capability, at a glance, without hiding the small lines.
    */

    const share = Math.sqrt(ratingMw / largestRatingMw);
    return THINNEST_LINE_PX + (THICKEST_LINE_PX - THINNEST_LINE_PX) * share;
}





// SECTION 2 - GENERATOR MARKER SIZE -----------------------------------------------------------
// 10 px across for the smallest group (so AUSTIN 3, at 0 MW, stays visible), 34 px for the largest
const SMALLEST_MARKER_PX = 10;
const LARGEST_MARKER_PX = 34;

export function markerSize(capacityMw, largestCapacityMw) {
    /*
    What:   The width of a generator marker, from its capacity.
    Input:  capacityMw         the group's capacity_mw (0 to 4,786.72 MW)
            largestCapacityMw  the largest capacity_mw of all groups
    Output: a width in screen pixels, between 10 and 34
    Why:    The marker's area grows with MW, so a plant twice as big looks twice as big.
    */

    const share = Math.sqrt(capacityMw / largestCapacityMw);
    return SMALLEST_MARKER_PX + (LARGEST_MARKER_PX - SMALLEST_MARKER_PX) * share;
}





// SECTION 3 - BAR LENGTH ----------------------------------------------------------------------
export function barPercent(value, largestValue) {
    /*
    What:   The length of a side-panel bar, as a percentage of the longest bar.
    Input:  value         one number from the summary, e.g. gas capacity 63,810 MW
            largestValue  the largest number in the same list
    Output: a percentage, 0 to 100 (the largest value gets the full width)
    Why:    Bars are compared by length, so they are drawn in plain proportion (no square root).
    */

    return (100 * value) / largestValue;
}





// SECTION 4 - THE LARGEST VALUE IN A LIST -----------------------------------------------------
export function largestValue(items, key) {
    /*
    What:   Finds the largest value of one key in a list of items.
    Input:  items  a list from the data, e.g. MAP_DATA.corridors
            key    the key to compare, e.g. "total_rating_mw"
    Output: the largest value (a number)
    Why:    Every scale above needs "the largest one" to know what full size means.
    */

    let largest = 0;
    for (const item of items) {
        if (item[key] > largest) {
            largest = item[key];
        }
    }
    return largest;
}
