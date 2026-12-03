/*
Page.jsx: what does the page show, and what can the viewer change?
*/

import { useMemo, useState } from "react";
import Header from "./components/Header.jsx";
import GridMap from "./components/GridMap.jsx";
import SidePanel from "./components/SidePanel.jsx";
import "./styles.css";

export default function Page({ mapData, demoPack }) {
    const [theme, setTheme] = useState("light");
    const [colorBy, setColorBy] = useState(demoPack ? "loading" : "voltage");
    const [showGenerators, setShowGenerators] = useState(true);
    const [selectedFlowgate, setSelectedFlowgate] = useState(null);
    const [selectedOutage, setSelectedOutage] = useState(null);
    const [scenarioId, setScenarioId] = useState(demoPack?.default_scenario_id || "normal");
    const [hour, setHour] = useState(demoPack?.default_hour || 17);
    const [playing, setPlaying] = useState(false);

    const activeScenario = useMemo(() => {
        if (!demoPack) return null;
        return demoPack.scenarios.find((item) => item.id === scenarioId) || demoPack.scenarios[0];
    }, [demoPack, scenarioId]);

    const hourIndex = hour - 1;
    const hourLoading = activeScenario?.corridor_loading_pct?.[hourIndex] || null;
    const hourLmps = activeScenario?.substation_lmp?.[hourIndex] || null;

    const priceRange = useMemo(() => {
        if (!hourLmps) return { min: 0, max: 1 };
        let min = Infinity;
        let max = -Infinity;
        for (const value of hourLmps) {
            if (value == null) continue;
            if (value < min) min = value;
            if (value > max) max = value;
        }
        if (!Number.isFinite(min) || !Number.isFinite(max)) return { min: 0, max: 1 };
        return { min, max };
    }, [hourLmps]);

    function toggleTheme() {
        const nextTheme = theme === "dark" ? "light" : "dark";
        document.documentElement.dataset.theme = nextTheme;
        setTheme(nextTheme);
    }

    function toggleGenerators() {
        setShowGenerators(!showGenerators);
    }

    function selectFlowgate(flowgateName) {
        setSelectedFlowgate(flowgateName === selectedFlowgate ? null : flowgateName);
        setSelectedOutage(null);
    }

    function selectOutage(branchId) {
        setSelectedOutage(branchId === selectedOutage ? null : branchId);
        setSelectedFlowgate(null);
        if (demoPack && branchId != null) {
            const match = demoPack.scenarios.find((item) => item.outage_branch_id === branchId);
            if (match) {
                setScenarioId(match.id);
                setColorBy("loading");
            }
        }
    }

    function changeScenario(nextId) {
        setScenarioId(nextId);
        setPlaying(false);
        const match = demoPack?.scenarios.find((item) => item.id === nextId);
        if (match?.outage_branch_id != null) {
            setSelectedOutage(match.outage_branch_id);
        }
        if (colorBy !== "loading" && colorBy !== "price") {
            setColorBy("loading");
        }
    }

    return (
        <div className="page">
            <Header theme={theme} onToggleTheme={toggleTheme} />
            <main className="map-area">
                <GridMap
                    mapData={mapData}
                    theme={theme}
                    colorBy={colorBy}
                    showGenerators={showGenerators}
                    selectedFlowgate={selectedFlowgate}
                    selectedOutage={selectedOutage}
                    hourLoading={hourLoading}
                    hourLmps={hourLmps}
                    priceRange={priceRange}
                    hour={hour}
                />
                {activeScenario ? (
                    <div className="map-demo-badge">
                        {activeScenario.label} · hour {hour}:00
                    </div>
                ) : null}
            </main>
            <aside className="side-panel">
                <SidePanel
                    mapData={mapData}
                    demoPack={demoPack}
                    theme={theme}
                    colorBy={colorBy}
                    onChangeColorBy={setColorBy}
                    showGenerators={showGenerators}
                    onToggleGenerators={toggleGenerators}
                    selectedFlowgate={selectedFlowgate}
                    onSelectFlowgate={selectFlowgate}
                    selectedOutage={selectedOutage}
                    onSelectOutage={selectOutage}
                    scenarioId={activeScenario?.id}
                    onChangeScenario={changeScenario}
                    hour={hour}
                    onChangeHour={setHour}
                    playing={playing}
                    onTogglePlaying={() => setPlaying((value) => !value)}
                />
            </aside>
        </div>
    );
}
