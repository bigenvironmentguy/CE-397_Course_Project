/*
colors.js: which color does each thing on the map get, in the light and in the dark theme?

Where it sits in the pipeline (PLAN.md section 6):
    The map layers (components/CorridorLayer.jsx, SubstationLayer.jsx, GeneratorLayer.jsx) and the
    side panel (components/SidePanel.jsx, Legend.jsx) all read their colors from here, so every map
    color is written once, in one place. The page's own colors (background, text, borders) are in
    styles.css Section 1.

How the colors were chosen (checked 2026-10-30 with a colorblind-safety checker, against the base
map's land color: light theme #efefef, dark theme #414143; details in PLAN.md section 6.3):
    voltages  one blue in four shades, so the order 115 < 161 < 230 < 500 kV shows in the color itself:
              light theme light-to-dark, dark theme dark-to-light (the highest voltage stands out most)
    fuels     three colors for three fuel families (fossil, nuclear, renewable); each fuel also has its
              own shape. Six colors cannot all stay easy to tell apart on a map; three can.
    areas     eight colors placed so that two areas sharing a border never get colors that are hard to
              tell apart, with normal or colorblind vision; every popup also names the area

Each setting below holds a "light" and a "dark" version; the page picks one with the current theme,
e.g. VOLTAGE_COLORS[theme][500].
*/





// SECTION 1 - VOLTAGES ------------------------------------------------------------------------
// The four transmission voltages of the grid, lowest first (also the order the lines are drawn in,
// so the 500 kV lines end up on top).
export const VOLTAGE_CLASSES = [115, 161, 230, 500];

export const VOLTAGE_COLORS = {
    light: { 115: "#5598e7", 161: "#2a78d6", 230: "#1c5cab", 500: "#0d366b" },
    dark: { 115: "#3987e5", 161: "#6da7ec", 230: "#9ec5f4", 500: "#cde2fb" },
};





// SECTION 2 - FUELS ---------------------------------------------------------------------------
// One entry per fuel, in the order the legend lists them: its name on the page, its family
// (which sets the color) and its shape (which tells the fuels of one family apart).
export const FUELS = {
    gas: { label: "Gas", family: "fossil", shape: "circle" },
    coal: { label: "Coal", family: "fossil", shape: "square" },
    nuclear: { label: "Nuclear", family: "nuclear", shape: "hexagon" },
    wind: { label: "Wind", family: "renewable", shape: "triangle" },
    solar: { label: "Solar", family: "renewable", shape: "diamond" },
    hydro: { label: "Hydro", family: "renewable", shape: "drop" },
};

export const FUEL_FAMILY_COLORS = {
    light: { fossil: "#eb6834", nuclear: "#6250d6", renewable: "#1baf7a" },
    dark: { fossil: "#d95926", nuclear: "#9085e9", renewable: "#199e70" },
};





// SECTION 3 - AREAS ---------------------------------------------------------------------------
// The eight areas (ERCOT's weather-zone names). North is blue like the voltages, which is why the
// lines turn gray when the map is colored by area.
export const AREA_COLORS = {
    light: {
        "Far West": "#eb6834", "North": "#2a78d6", "West": "#1baf7a", "South": "#eda100",
        "North Central": "#e34948", "South Central": "#6250d6", "Coast": "#e87ba4", "East": "#008300",
    },
    dark: {
        "Far West": "#d95926", "North": "#3987e5", "West": "#199e70", "South": "#c98500",
        "North Central": "#e66767", "South Central": "#9085e9", "Coast": "#d55181", "East": "#008300",
    },
};





// SECTION 4 - EVERYTHING ELSE ON THE MAP ------------------------------------------------------
// ink:         ties and outlines: the strongest color, the text color of the page
// quietLine:   corridors when the map is colored by area (they step back so the areas show)
// markerRing:  the thin ring around every substation dot, so overlapping dots stay apart
export const MAP_COLORS = {
    light: { ink: "#1f2328", quietLine: "#a3a29d", markerRing: "#ffffff" },
    dark: { ink: "#f0efec", quietLine: "#7d7c78", markerRing: "#1f1f1f" },
};

export const SHIFT_COLORS = {
    light: { strongNegative: "#2166ac", negative: "#67a9cf", neutral: "#b8b8b3", positive: "#ef8a62", strongPositive: "#b2182b" },
    dark: { strongNegative: "#4393c3", negative: "#92c5de", neutral: "#777773", positive: "#f4a582", strongPositive: "#d6604d" },
};

export const OUTAGE_COLORS = {
    light: { top10: "#b2182b", top50: "#ef8a00", top200: "#f6c85f", other: "#b8b8b3" },
    dark: { top10: "#ef6a67", top50: "#f3a642", top200: "#f6d47a", other: "#777773" },
};

// Line loading (% of rating) and nodal price ($/MWh) for the market-replay views.
export const LOADING_COLORS = {
    light: { low: "#2c7bb6", mid: "#fdae61", high: "#d7191c", offline: "#b8b8b3" },
    dark: { low: "#abd9e9", mid: "#fdae61", high: "#d7191c", offline: "#777773" },
};

export const PRICE_COLORS = {
    light: { low: "#1a9641", mid: "#ffffbf", high: "#d7191c", missing: "#b8b8b3" },
    dark: { low: "#a6d96a", mid: "#ffffbf", high: "#d7191c", missing: "#777773" },
};

export function loadingColor(theme, loadingPct) {
    if (loadingPct == null) return LOADING_COLORS[theme].offline;
    if (loadingPct >= 100) return LOADING_COLORS[theme].high;
    if (loadingPct >= 70) return LOADING_COLORS[theme].mid;
    return LOADING_COLORS[theme].low;
}

export function priceColor(theme, price, minPrice, maxPrice) {
    if (price == null || maxPrice <= minPrice) return PRICE_COLORS[theme].missing;
    const t = Math.max(0, Math.min(1, (price - minPrice) / (maxPrice - minPrice)));
    if (t < 0.5) return PRICE_COLORS[theme].low;
    if (t < 0.75) return PRICE_COLORS[theme].mid;
    return PRICE_COLORS[theme].high;
}
