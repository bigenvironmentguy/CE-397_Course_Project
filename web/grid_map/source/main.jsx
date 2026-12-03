/*
main.jsx: where does the map data come from, and where does the page start?

Where it sits in the pipeline (PLAN.md section 6):
    index.html loads this file first. It finds the data and hands it to Page.jsx, which draws everything.

Reads:
    the map-data tag in index.html (in the finished page, grid_map.py has put grid_map.json there);
    under npm run dev, /grid_map.json instead (served from output/ by vite.config.js)

Draws:
    nothing itself: <Page> into the page's #root box

-----------------------------------------------------------------------------------------------------------------

start()                              Section 2: runs when the page opens
├── loadMapData()                    Section 1
└── <Page mapData={mapData} />       Page.jsx
*/

import { createRoot } from "react-dom/client";   // React's way to draw into one box of the page
import Page from "./Page.jsx";                   // the whole page





// SECTION 1 - FINDING THE DATA ---------------------------------------------------------------
async function loadMapData() {
    /*
    What:   Finds the map data: inside the page, or (under npm run dev) in output/grid_map.json.
    Input:  nothing (it reads the map-data tag in index.html)
    Output: the map data {summary, substations, corridors, generator_groups, interfaces}, or null
            when there is none. Prints one console line saying which.
    Why:    The finished page carries its data inside; while developing, the data stays in output/.
            One function decides, so no other part of the code asks where the data came from.
    */

    // Step 1: Read the tag (JSON.parse turns its text into data; the empty shell holds null)
    const dataText = document.getElementById("map-data").textContent;
    const inlinedData = JSON.parse(dataText);
    if (inlinedData !== null) {
        console.log("grid_map: data inlined in the page");
        return inlinedData;
    }

    // Step 2: Under npm run dev, fetch the file Vite serves from output/ (await = wait until it arrives)
    if (import.meta.env.DEV) {
        const response = await fetch("/grid_map.json");
        if (response.ok) {
            console.log("grid_map: data from grid_map.json (dev mode)");
            return await response.json();
        }
    }

    // Step 3: No data anywhere (the built shell opened directly, or output/grid_map.json is missing)
    console.log("grid_map: no data, run python source/grid_map.py");
    return null;
}

async function loadDemoPack() {
    const tag = document.getElementById("demo-data");
    if (tag && tag.textContent.trim() && tag.textContent.trim() !== "null") {
        console.log("demo_pack: data inlined in the page");
        return JSON.parse(tag.textContent);
    }
    if (import.meta.env.DEV) {
        const response = await fetch("/demo_pack.json");
        if (response.ok) {
            console.log("demo_pack: data from demo_pack.json (dev mode)");
            return await response.json();
        }
    }
    console.log("demo_pack: missing; run python source/build_demo_pack.py");
    return null;
}





// SECTION 2 - STARTING THE PAGE --------------------------------------------------------------
async function start() {
    /*
    What:   Loads the data, then draws the page into the #root box of index.html.
    Input:  nothing
    Output: nothing returned; the page appears
    Why:    The one place the page starts, so the order is visible: data first, then drawing.
    */

    // Step 1: Wait for the data (null is fine: Page shows a "no data" note)
    const [mapData, demoPack] = await Promise.all([loadMapData(), loadDemoPack()]);

    // Step 2: Draw <Page> into #root (from here on React redraws whatever changes)
    const root = createRoot(document.getElementById("root"));
    root.render(<Page mapData={mapData} demoPack={demoPack} />);
}


// Runs once, when the page opens
start();
