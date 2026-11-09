"""Solve selected hours and build a standalone HTML dashboard.

Run from the grid-model folder:
    python _attempt_1/src/build_dashboard.py                       # default hours (picked from the year run if present)
    python _attempt_1/src/build_dashboard.py "2016-08-11 15:00"    # specific hours

Python does every calculation; web/template.html + dashboard.js + styles.css only draw.
The build step copies the template and splices the CSS, JS and results JSON into it,
so output/dashboard.html is a single file that can be emailed or opened anywhere
(it needs internet only for the map tiles and the Leaflet library).
"""
import json
import sys
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

import _legacy._attempt_1.src.dcopf as dcopf

warnings.filterwarnings("ignore")
WEB = dcopf.ROOT / "web"
OUTPUT = dcopf.ROOT / "output"
LOAD_MODE = "area"

ASSUMPTIONS = [
    "DC power flow: no losses, no voltages, no reactive power.",
    "Line and transformer ratings are fixed (independent of temperature).",
    "Every generator is available; no unit commitment (minimum output 0), no ramp limits, no reserves, no N-1.",
    "Generators offer at their TAMU cost curves; wind and solar at $0 up to the hour's availability.",
    "Load: each area's hourly 2016 total, split across its buses in the snapshot's proportions.",
    f"A rating that cannot be met is violated at a ${dcopf.VIOLATION_PENALTY:,.0f}/MWh penalty (shadow price capped there).",
    "2016 synthetic data: the grid is ERCOT-like, not ERCOT.",
]


def default_hours(load):
    """Named hours worth looking at. Uses the full-year run when it exists."""
    tot = load.sum(axis=1)
    hours = {"Peak load": tot.idxmax(), "Minimum load": tot.idxmin()}
    year = OUTPUT / f"year_{LOAD_MODE}_hours.csv"
    if year.exists():
        y = pd.read_csv(year, parse_dates=["timestamp"]).set_index("timestamp")
        hours["Most binding constraints"] = y.n_binding.idxmax()
        hours["Widest price spread"] = (y.lmp_max - y.lmp_min).idxmax()
        hours["Most wind curtailed"] = y.curtailed_mw.idxmax()
        hours["Typical hour (median spread)"] = ((y.lmp_max - y.lmp_min) - (y.lmp_max - y.lmp_min).median()).abs().idxmin()
    merged = {}  # one entry per hour; labels of hours picked twice are joined
    for label, ts in hours.items():
        merged.setdefault(ts, []).append(label)
    return {" / ".join(labels): ts for ts, labels in merged.items()}


def static_payload(net):
    """Network geometry and labels: everything that does not change with the hour."""
    buses, br, gen, subs = net["buses"], net["branches"], net["generators"], net["substations"]
    sub_of = buses.set_index("bus_num").substation_id
    kv_of = buses.set_index("bus_num").kv
    br = br.assign(sub_a=sub_of[br.from_bus].values, sub_b=sub_of[br.to_bus].values,
                   kv_from=kv_of[br.from_bus].values, kv_to=kv_of[br.to_bus].values)
    internal = br.sub_a == br.sub_b  # transformers (and a few short ties) inside one substation

    # corridors: all circuits between the same two substations, drawn as one map line
    ext = br[~internal]
    key = np.minimum(ext.sub_a, ext.sub_b).astype(str) + "-" + np.maximum(ext.sub_a, ext.sub_b).astype(str)
    corridors = []
    corridor_of = {}
    for i, (_, grp) in enumerate(ext.groupby(key, sort=False)):
        a, b = int(grp.sub_a.iloc[0]), int(grp.sub_b.iloc[0])
        corridors.append({"a": a, "b": b, "kv": float(grp[["kv_from", "kv_to"]].max().max()),
                          "branches": grp.branch_id.tolist()})
        for bid in grp.branch_id:
            corridor_of[bid] = i

    # readable branch labels: substation names instead of bus numbers
    sub_name = subs.set_index("substation_id").name
    br["label"] = np.where(
        internal,
        sub_name[br.sub_a].values + " transformer " + br.kv_from.map("{:g}".format) + "/" + br.kv_to.map("{:g}".format) + " kV",
        sub_name[br.sub_a].values + " – " + sub_name[br.sub_b].values + " " + br.kv_from.map("{:g}".format) + " kV")
    br["label"] += np.where(br.circuit > 1, " #" + br.circuit.astype(str), "")

    sub_buses = buses.groupby("substation_id").bus_num.apply(list)
    sub_internal = br[internal].groupby("sub_a").branch_id.apply(list)
    sub_xfmr = set(br[internal & br.type.eq("transformer")].sub_a)
    substations = [{"id": int(s.substation_id), "name": s["name"], "lat": s.lat, "lon": s.lon,
                    "kv": float(kv_of[sub_buses[s.substation_id]].max()),
                    "xfmr": s.substation_id in sub_xfmr,
                    "buses": sub_buses[s.substation_id],
                    "internal": sub_internal.get(s.substation_id, [])}
                   for _, s in subs.iterrows()]

    # generator groups: one map marker per (substation, fuel)
    gen = gen.assign(sub=sub_of[gen.bus_num].values)
    groups = [{"sub": int(sub), "fuel": fuel, "gens": grp.gen_id.tolist(), "p_max": round(grp.p_max_mw.sum(), 1)}
              for (sub, fuel), grp in gen.groupby(["sub", "fuel"])]

    return {
        "substations": substations,
        "corridors": corridors,
        "buses": {"cols": ["bus_num", "name", "kv", "area", "zone", "substation_id"],
                  "rows": buses[["bus_num", "name", "kv", "area", "zone", "substation_id"]].values.tolist()},
        "branches": {"cols": ["branch_id", "name", "label", "type", "kv_from", "kv_to", "rate_mw", "corridor"],
                     "rows": [[int(r.branch_id), r["name"], r.label, r.type, r.kv_from, r.kv_to, r.rate_mw,
                               corridor_of.get(r.branch_id, -1)] for _, r in br.iterrows()]},
        "generators": {"cols": ["gen_id", "bus_num", "fuel", "p_max_mw"],
                       "rows": gen[["gen_id", "bus_num", "fuel", "p_max_mw"]].values.tolist()},
        "gen_groups": groups,
        "interfaces": net["interfaces"][["interface_id", "name", "limit_mw"]].to_dict("records"),
    }


def hour_payload(net, static, label, ts, res, iface, p_max):
    b, bus_res, g = res["branches"], res["buses"], res["generators"]
    s = res["summary"]
    lmp = bus_res.lmp.values
    bus_pos = {n: i for i, n in enumerate(bus_res.bus_num)}

    # state per branch: 0 normal, 1 binding, 2 violated
    state = np.where(b.violated, 2, np.where(b.binding, 1, 0))
    sub_lmp = [float(np.mean([lmp[bus_pos[n]] for n in sub["buses"]])) for sub in static["substations"]]
    sub_state = [int(max([state[i] for i in sub["internal"]], default=0)) for sub in static["substations"]]
    corr = []
    for c in static["corridors"]:
        ids = c["branches"]
        # flow measured from substation a to b; circuits drawn b->a count negative
        sign = [1 if _from_sub(net, i) == c["a"] else -1 for i in ids]
        corr.append([round(float(sum(sg * b.flow_mw[i] for sg, i in zip(sign, ids))), 1),
                     round(float(b.loading_pct[ids].max()), 1), int(state[ids].max())])

    load_w = bus_res.load_mw.values
    mid = s["lmp_mean_load_weighted"]
    lo, hi = np.percentile(lmp, [2, 98])
    half = max(abs(hi - mid), abs(mid - lo), 1.0)

    constraints = b[b.binding | b.violated].sort_values("mu", ascending=False)
    gen_p = g.p_mw.values
    return {
        "label": label,
        "timestamp": ts.strftime("%Y-%m-%d %H:%M"),
        "summary": {
            "load_mw": round(s["load_mw"], 0), "cost": round(s["variable_cost"], 0),
            "lmp_avg": round(mid, 2), "lmp_min": round(s["lmp_min"], 2), "lmp_max": round(s["lmp_max"], 2),
            "n_binding": s["n_binding"], "n_violated": s["n_violated"],
            "wind_mw": round(float(gen_p[net["generators"].fuel.eq("wind")].sum()), 0),
            "solar_mw": round(float(gen_p[net["generators"].fuel.eq("solar")].sum()), 0),
            "curtailed_mw": round(float((p_max - gen_p)[net["generators"].fuel.isin(["wind", "solar"])].sum()), 0),
        },
        "lmp_scale": {"mid": round(mid, 2), "half": round(float(half), 2)},
        "bus_lmp": np.round(lmp, 2).tolist(),
        "bus_load": np.round(load_w, 1).tolist(),
        "sub_lmp": np.round(sub_lmp, 2).tolist(),
        "sub_state": sub_state,
        "corridors": corr,
        "branch_flow": np.round(b.flow_mw.values, 1).tolist(),
        "branch_loading": np.round(b.loading_pct.values, 1).tolist(),
        "branch_mu": np.round(b.mu.values, 2).tolist(),
        "branch_state": state.tolist(),
        "constraints": [{"branch_id": int(r.branch_id), "mu": round(r.mu, 2), "flow_mw": round(r.flow_mw, 1),
                         "rate_mw": r.rate_mw, "violation_mw": round(r.violation_mw, 1)}
                        for _, r in constraints.iterrows()],
        "group_p": [round(float(gen_p[grp["gens"]].sum()), 1) for grp in static["gen_groups"]],
        "group_avail": [round(float(p_max[grp["gens"]].sum()), 1) for grp in static["gen_groups"]],
        "gen_p": np.round(gen_p, 1).tolist(),
        "interfaces": iface[["flow_mw", "loading_pct"]].round(1).values.tolist(),
    }


_FROM_SUB = {}


def _from_sub(net, branch_id):
    if not _FROM_SUB:
        sub_of = net["buses"].set_index("bus_num").substation_id
        _FROM_SUB.update(zip(net["branches"].branch_id, sub_of[net["branches"].from_bus].values))
    return _FROM_SUB[branch_id]


def main(argv):
    net = dcopf.load_network()
    load = pd.read_csv(dcopf.PROCESSED / "load_hourly.csv", index_col=0, parse_dates=True)
    ren = pd.read_csv(dcopf.PROCESSED / "renewables_hourly.csv", index_col=0, parse_dates=True)
    hours = {"Selected hour" + (f" {i + 1}" if len(argv) > 1 else ""): pd.Timestamp(a)
             for i, a in enumerate(argv)} if argv else default_hours(load)

    static = static_payload(net)
    payload = {"meta": {"title": "Synthetic Texas Grid — Nodal Dashboard",
                        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "load_mode": LOAD_MODE, "assumptions": ASSUMPTIONS},
               **static, "hours": []}
    for label, ts in sorted(hours.items(), key=lambda kv: kv[1]):
        l, p_min, p_max = dcopf.hourly_case(net, load.loc[ts], ren.loc[ts], LOAD_MODE)
        res = dcopf.solve(net, l, p_min, p_max)
        iface = dcopf.interface_flows(net, res["branches"])
        payload["hours"].append(hour_payload(net, static, label, ts, res, iface, p_max))
        s = res["summary"]
        print(f"  {label:30s} {ts}  LMP {s['lmp_min']:7.2f}..{s['lmp_max']:7.2f}  binding {s['n_binding']:2d}  violated {s['n_violated']}")

    OUTPUT.mkdir(exist_ok=True)
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    (OUTPUT / "results.json").write_text(data)

    html = (WEB / "template.html").read_text()
    html = html.replace("/*__STYLES__*/", (WEB / "styles.css").read_text())
    html = html.replace("/*__SCRIPT__*/", (WEB / "dashboard.js").read_text())
    html = html.replace("/*__DATA__*/null", data.replace("</", "<\\/"))
    out = OUTPUT / "dashboard.html"
    out.write_text(html)
    print(f"wrote {out.relative_to(dcopf.ROOT)} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1:])
