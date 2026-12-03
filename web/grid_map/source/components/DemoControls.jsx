/*
DemoControls.jsx: pick a simulation scenario and hour; play through the day.
*/

import { useEffect } from "react";
import { formatNumber } from "../format.js";

export default function DemoControls({
    demoPack,
    scenarioId,
    onChangeScenario,
    hour,
    onChangeHour,
    playing,
    onTogglePlaying,
}) {
    if (!demoPack) {
        return (
            <section className="panel-section">
                <h2>Market replay</h2>
                <p className="panel-note">
                    No demo pack yet. From the project folder run:
                    <code> python source/build_demo_pack.py</code>
                </p>
            </section>
        );
    }

    const scenario = demoPack.scenarios.find((item) => item.id === scenarioId)
        || demoPack.scenarios[0];
    const hourRow = scenario?.hourly?.find((row) => row.hour === hour);

    useEffect(() => {
        if (!playing) return undefined;
        const timer = setInterval(() => {
            onChangeHour((current) => (current >= 24 ? 1 : current + 1));
        }, 900);
        return () => clearInterval(timer);
    }, [playing, onChangeHour]);

    return (
        <section className="panel-section demo-controls">
            <h2>Market replay</h2>
            <p className="panel-note">{demoPack.notes}</p>

            <label className="demo-label" htmlFor="demo-scenario">Scenario / contingency</label>
            <select
                id="demo-scenario"
                className="demo-select"
                value={scenario.id}
                onChange={(event) => onChangeScenario(event.target.value)}
            >
                {demoPack.scenarios.map((item) => (
                    <option key={item.id} value={item.id}>{item.label}</option>
                ))}
            </select>

            {demoPack.unavailable_scenarios?.length ? (
                <details className="demo-unavailable">
                    <summary>
                        {demoPack.unavailable_scenarios.length} screened contingencies infeasible
                    </summary>
                    <ul>
                        {demoPack.unavailable_scenarios.map((item) => (
                            <li key={item.id}>
                                <strong>{item.label}</strong>
                                {item.predicted_max_loading_pct != null
                                    ? ` — predicted max ${formatNumber(item.predicted_max_loading_pct, 1)}%`
                                    : ""}
                                <div className="panel-note">{item.error}</div>
                            </li>
                        ))}
                    </ul>
                </details>
            ) : null}

            <label className="demo-label" htmlFor="demo-hour">
                Hour {hour}:00
            </label>
            <div className="demo-hour-row">
                <input
                    id="demo-hour"
                    className="demo-slider"
                    type="range"
                    min="1"
                    max="24"
                    step="1"
                    value={hour}
                    onChange={(event) => onChangeHour(Number(event.target.value))}
                />
                <button type="button" className="demo-play" onClick={onTogglePlaying}>
                    {playing ? "Pause" : "Play"}
                </button>
            </div>

            {hourRow ? (
                <table className="panel-table">
                    <tbody>
                        <tr>
                            <td>Load</td>
                            <td className="number-cell">{formatNumber(hourRow.total_load_mw, 0)} MW</td>
                        </tr>
                        <tr>
                            <td>Production cost</td>
                            <td className="number-cell">${formatNumber(hourRow.production_cost_usd, 0)}</td>
                        </tr>
                        <tr>
                            <td>Load-weighted LMP</td>
                            <td className="number-cell">${formatNumber(hourRow.load_weighted_lmp, 2)}/MWh</td>
                        </tr>
                        <tr>
                            <td>Binding lines</td>
                            <td className="number-cell">{hourRow.binding_branches}</td>
                        </tr>
                        <tr>
                            <td>Wind curtailed</td>
                            <td className="number-cell">{formatNumber(hourRow.wind_curtailed_mw, 1)} MW</td>
                        </tr>
                    </tbody>
                </table>
            ) : null}
        </section>
    );
}
