/*
Page.jsx: what does the page show, and what can the viewer change?

Where it sits in the pipeline (PLAN.md section 6):
    main.jsx hands it the map data; it lays out the header, the map and the side panel, and keeps
    the four settings the viewer can change. When a setting changes, React redraws what depends on it.

Receives:
    mapData   the data from loadMapData() in main.jsx, or null

Draws:
    the header across the top; the map on the left; the side panel on the right (under the map on
    narrow windows)

Settings it keeps (React calls them "state"):
    theme             "light" or "dark"                (the header's button)
    colorBy           "voltage" or "area"              (the side panel's round buttons)
    showGenerators    true or false                    (the side panel's tick box)
    selectedFlowgate  a flowgate's name, or null       (the side panel's flowgate table)

-----------------------------------------------------------------------------------------------------------------

Page({ mapData })                    Section 1: drawn by main.jsx
├── <Header />                       components/Header.jsx
├── <GridMap />                      components/GridMap.jsx
└── <SidePanel />                    components/SidePanel.jsx
*/

import { useState } from "react";                               // remember the four settings
import Header from "./components/Header.jsx";                   // the bar across the top
import GridMap from "./components/GridMap.jsx";                 // the map
import SidePanel from "./components/SidePanel.jsx";             // the panel beside the map
import "./styles.css";                                          // the page's look (after Leaflet's, so ours wins)





// SECTION 1 - THE PAGE -----------------------------------------------------------------------
export default function Page({ mapData }) {
    /*
    What:   Keeps the four settings, and lays out the header, the map and the side panel.
    Input:  mapData  the map data, or null
    Output: the whole page; with no data, the map still shows Texas and the panel says how to make the data
    Why:    The settings live here, above both the map and the panel, so one click in the panel
            changes both at once.
    */

    // Step 1: The four settings and their starting values (useState gives a value and its "set" function)
    const [theme, setTheme] = useState("light");
    const [colorBy, setColorBy] = useState("voltage");
    const [showGenerators, setShowGenerators] = useState(true);
    const [selectedFlowgate, setSelectedFlowgate] = useState(null);
    const [selectedOutage, setSelectedOutage] = useState(null);

    // Step 2: What the switches do
    function toggleTheme() {
        let nextTheme = "dark";
        if (theme === "dark") {
            nextTheme = "light";
        }
        // styles.css switches the page's colors on this mark (data-theme="dark" on the page)
        document.documentElement.dataset.theme = nextTheme;
        setTheme(nextTheme);
        console.log(`theme: ${nextTheme}`);
    }

    function toggleGenerators() {
        setShowGenerators(!showGenerators);
    }

    // A second click on the selected flowgate clears the selection
    function selectFlowgate(flowgateName) {
        if (flowgateName === selectedFlowgate) {
            setSelectedFlowgate(null);
        } else {
            setSelectedFlowgate(flowgateName);
        }
        setSelectedOutage(null);
    }

    function selectOutage(branchId) {
        setSelectedOutage(branchId === selectedOutage ? null : branchId);
        setSelectedFlowgate(null);
    }

    // Step 3: The three parts (each className names the rule in styles.css that places and styles it)
    return (
        <div className="page">
            <Header theme={theme} onToggleTheme={toggleTheme} />
            <main className="map-area">
                <GridMap mapData={mapData} theme={theme} colorBy={colorBy} showGenerators={showGenerators}
                         selectedFlowgate={selectedFlowgate} selectedOutage={selectedOutage} />
            </main>
            <aside className="side-panel">
                <SidePanel mapData={mapData} theme={theme}
                           colorBy={colorBy} onChangeColorBy={setColorBy}
                           showGenerators={showGenerators} onToggleGenerators={toggleGenerators}
                           selectedFlowgate={selectedFlowgate} onSelectFlowgate={selectFlowgate}
                           selectedOutage={selectedOutage} onSelectOutage={selectOutage} />
            </aside>
        </div>
    );
}
