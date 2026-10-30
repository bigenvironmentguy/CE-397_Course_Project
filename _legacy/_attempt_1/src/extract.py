"""Turn the raw TAMU ACTIVSg2000 files into the clean tables in data/processed/.

Run from the grid-model folder:  python _attempt_1/src/extract.py

Sources (never edited):
  data/ACTIVSg2000/case_ACTIVSg2000.m      network, limits, costs (Aug 2018 release, canonical)
  data/ACTIVSg2000/Misc/ACTIVSg2000.aux    coordinates, names, areas, zones, circuit IDs, interfaces
  data/Time_Series/*.csv                   hourly 2016 load and wind/solar availability

The .aux is from an earlier (Feb 2018) release. It is only used for fields that did
not change between releases; check_consistency() fails loudly if that stops being true.
"""
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", module="matpowercaseframes")
from matpowercaseframes import CaseFrames  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]  # _attempt_1/
REPO = ROOT.parent  # grid-model/, where the raw TAMU data lives
RAW = REPO / "data" / "ACTIVSg2000"
TS = REPO / "data" / "Time_Series"
OUT = ROOT / "data" / "processed"

CASE_M = RAW / "case_ACTIVSg2000.m"
AUX = RAW / "Misc" / "ACTIVSg2000.aux"
SCENARIOS_M = RAW / "scenarios_ACTIVSg2000.m"
LOAD_CSV = TS / "ACTIVISg2000_load_time_series_MW.csv"
REN_CSV = TS / "ACTIVISg2000_renewable_time_series_MW.csv"

FUEL_NAMES = {"ng": "gas", "coal": "coal", "nuclear": "nuclear",
              "hydro": "hydro", "wind": "wind", "solar": "solar"}


# ---------------------------------------------------------------- readers
def read_aux(path):
    """Parse a PowerWorld .aux file into {section: [DataFrame, ...]}.

    Each section looks like  DATA (Name, [col1, col2, ...]) { one record per line }.
    Some names (Branch) appear twice, so every section maps to a list of tables.
    All values come back as strings; callers convert what they use.
    """
    token = re.compile(r'"[^"]*"|\S+')
    lines = path.read_text(encoding="latin-1").splitlines()
    sections, i = {}, 0
    while i < len(lines):
        m = re.match(r"DATA \((\w+), \[(.*)", lines[i])
        if not m:
            i += 1
            continue
        name, header = m.group(1), m.group(2)
        while not header.rstrip().endswith("])"):  # header can wrap over lines
            i += 1
            header += lines[i].strip()
        cols = [c.strip() for c in header.rstrip()[:-2].split(",") if c.strip()]
        i += 2  # skip the "{" line
        rows = []
        while lines[i].strip() != "}":
            s = lines[i].strip()
            if s and not s.startswith(("<", "//")):
                vals = [t.strip('"').strip() for t in token.findall(s)][: len(cols)]
                rows.append(vals + [None] * (len(cols) - len(vals)))
            i += 1
        sections.setdefault(name, []).append(pd.DataFrame(rows, columns=cols))
        i += 1
    return sections


def read_m_cell(path, block):
    """Read a MATPOWER cell array such as mpc.genfuel = { 'ng'; ... };"""
    text = path.read_text()
    body = text.split(f"mpc.{block} = {{")[1].split("};")[0]
    return re.findall(r"'([^']*)'", body)


def read_hourly_csv(path):
    """TAMU time-series CSV -> DataFrame indexed by timestamp (hour beginning)."""
    df = pd.read_csv(path, skiprows=1, low_memory=False)  # row 0 is a junk "PWOPFTimePoint" line
    df.index = pd.to_datetime(df["Date"] + " " + df["Time"], format="%m/%d/%Y %I:%M:%S %p")
    df.index.name = "timestamp"
    return df


# ---------------------------------------------------------------- tables
def build_tables():
    cf = CaseFrames(CASE_M)
    aux = read_aux(AUX)
    m_bus = cf.bus.reset_index(drop=True)
    m_gen = cf.gen.reset_index(drop=True)
    m_br = cf.branch.reset_index(drop=True)
    m_cost = cf.gencost.reset_index(drop=True)

    areas = aux["Area"][0].set_index(aux["Area"][0].AreaNum.astype(int)).AreaName
    zones = aux["Zone"][0].set_index(aux["Zone"][0].ZoneNum.astype(int)).ZoneName

    # substations: the map points
    s = aux["Substation"][0]
    substations = pd.DataFrame({
        "substation_id": s.SubNum.astype(int),
        "name": s.SubName,
        "lat": s.Latitude.astype(float).round(6),
        "lon": s.Longitude.astype(float).round(6),
    })

    # buses: electrical nodes; several buses (voltage levels) share one substation
    a = aux["Bus"][0].set_index(aux["Bus"][0].BusNum.astype(int))
    bus_num = m_bus.BUS_I.astype(int)
    buses = pd.DataFrame({
        "bus_num": bus_num,
        "name": a.loc[bus_num, "BusName"].values,
        "kv": m_bus.BASE_KV.astype(float),
        "area_id": m_bus.BUS_AREA.astype(int),
        "zone_id": m_bus.ZONE.astype(int),
        "substation_id": a.loc[bus_num, "SubNum"].astype(int).values,
        "is_slack": m_bus.BUS_TYPE.astype(int).eq(3),
        "load_snapshot_mw": m_bus.PD.astype(float),
    })
    buses.insert(4, "area", buses.area_id.map(areas).values)
    buses.insert(6, "zone", buses.zone_id.map(zones).values)
    buses = buses.merge(substations[["substation_id", "lat", "lon"]], on="substation_id", how="left")

    # branches: lines and transformers, in .m row order (branch_id = row position)
    ab = pd.concat([aux["Branch"][0], aux["Branch"][1]], ignore_index=True)
    ab_key = ab.BusNum.astype(int).astype(str) + "-" + ab["BusNum:1"].astype(int).astype(str)
    ab = ab.assign(key=ab_key, circuit=ab.LineCircuit.str.strip().astype(int))
    ab["type"] = ab.BranchDeviceType.str.lower()
    # .m rows that share a bus pair are matched to .aux circuits in ascending circuit order
    ab = ab.sort_values(["key", "circuit"])
    ab["nth"] = ab.groupby("key").cumcount()
    m_key = m_br.F_BUS.astype(int).astype(str) + "-" + m_br.T_BUS.astype(int).astype(str)
    m_nth = m_key.groupby(m_key).cumcount()
    match = pd.DataFrame({"key": m_key, "nth": m_nth}).merge(ab[["key", "nth", "circuit", "type"]],
                                                            on=["key", "nth"], how="left")
    branches = pd.DataFrame({
        "branch_id": np.arange(len(m_br)),
        "from_bus": m_br.F_BUS.astype(int),
        "to_bus": m_br.T_BUS.astype(int),
        "circuit": match.circuit.values,
        "type": match.type.values,
        "r_pu": m_br.BR_R.astype(float),
        "x_pu": m_br.BR_X.astype(float),
        "b_pu": m_br.BR_B.astype(float),
        "tap": m_br.TAP.astype(float),
        "rate_mw": m_br.RATE_A.astype(float),
        "in_service": m_br.BR_STATUS.astype(int).eq(1),
        "pf_snapshot_mw": m_br.PF.astype(float),
    })
    branches.insert(1, "name", branches.from_bus.astype(str) + "-" + branches.to_bus.astype(str)
                    + " ckt " + branches.circuit.astype(str))

    # generators, in .m row order (gen_id = row position)
    fuel = pd.Series(read_m_cell(CASE_M, "genfuel")).map(FUEL_NAMES)
    is_vre = fuel.isin(["wind", "solar"])
    # For wind/solar the .m pins PMAX = PMIN = snapshot output; the nameplate sits in the APF column.
    generators = pd.DataFrame({
        "gen_id": np.arange(len(m_gen)),
        "bus_num": m_gen.GEN_BUS.astype(int),
        "unit_id": aux["Gen"][0].GenID.astype(int).values,
        "fuel": fuel,
        "in_service": m_gen.GEN_STATUS.astype(int).eq(1),
        "p_min_mw": np.where(is_vre, 0.0, m_gen.PMIN.astype(float)),
        "p_max_mw": np.where(is_vre, m_gen.APF.astype(float), m_gen.PMAX.astype(float)),
        "p_snapshot_mw": m_gen.PG.astype(float),
        "c2": m_cost.C2.astype(float),
        "c1": m_cost.C1.astype(float),
        "c0": m_cost.C0.astype(float),
    })

    # interfaces (flowgates): all tie lines between two areas, with a MW limit
    it, ie = aux["Interface"][0], aux["InterfaceElement"][0]
    elem = ie.set_index("FGName")["IntElementDesc:1"].str.split()
    interfaces = pd.DataFrame({
        "interface_id": it.IntNum.astype(int),
        "name": it.FGName,
        "from_area_id": it.FGName.map(lambda n: int(elem[n][1])),
        "to_area_id": it.FGName.map(lambda n: int(elem[n][2])),
        "limit_mw": it.FGLimA.astype(float),
    }).sort_values("interface_id")
    interfaces.insert(3, "from_area", interfaces.from_area_id.map(areas))
    interfaces.insert(5, "to_area", interfaces.to_area_id.map(areas))

    return dict(cf=cf, aux=aux, substations=substations, buses=buses,
                branches=branches, generators=generators, interfaces=interfaces)


def build_time_series(generators):
    # load: TAMU gives one column per load ("Bus 1013 #2 MW"); several loads per bus -> sum per bus
    raw = read_hourly_csv(LOAD_CSV)
    load_cols = [c for c in raw.columns if c.startswith("Bus ")]
    bus_of = {c: int(c.split()[1]) for c in load_cols}
    load = raw[load_cols].T.groupby(bus_of).sum().T
    load = load[sorted(load.columns)]
    load_total = raw["Total MW Load"]

    # renewables: one column per unit ("Gen 1090 #2 MW") -> gen_id via (bus, unit id)
    raw = read_hourly_csv(REN_CSV)
    ren_cols = [c for c in raw.columns if c.startswith("Gen ")]
    gid = generators.set_index(["bus_num", "unit_id"]).gen_id
    ren = raw[ren_cols].rename(columns=lambda c: int(gid[(int(c.split()[1]), int(c.split("#")[1].split()[0]))]))
    ren = ren[sorted(ren.columns)]
    return load, load_total, ren


# ---------------------------------------------------------------- checks
def check_consistency(t, load, load_total, ren):
    cf, aux, buses, br, gen = t["cf"], t["aux"], t["buses"], t["branches"], t["generators"]
    ab = aux["Bus"][0].set_index(aux["Bus"][0].BusNum.astype(int))
    checks = {
        "2000 buses, 1250 substations, 3206 branches, 544 gens, 16 interfaces":
            (len(buses), len(t["substations"]), len(br), len(gen), len(t["interfaces"])) == (2000, 1250, 3206, 544, 16),
        ".aux areas/zones/kV equal the .m":
            (ab.loc[buses.bus_num, "AreaNum"].astype(int).values == buses.area_id).all()
            and (ab.loc[buses.bus_num, "ZoneNum"].astype(int).values == buses.zone_id).all()
            and np.allclose(ab.loc[buses.bus_num, "BusNomVolt"].astype(float).values, buses.kv),
        "every bus has coordinates": buses[["lat", "lon"]].notna().all().all(),
        "every branch matched to a .aux circuit": br.circuit.notna().all() and br.type.notna().all(),
        "transformer flag (.aux) == tap != 0 (.m)": (br.type.eq("transformer") == br.tap.ne(0)).all(),
        "generator bus order identical in .aux and .m":
            (aux["Gen"][0].BusNum.astype(int).values == gen.bus_num.values).all(),
        "one slack bus": buses.is_slack.sum() == 1,
        "load: 8784 hours, 1125 buses": load.shape == (8784, 1125),
        "load buses == buses with snapshot load": set(load.columns) == set(buses.bus_num[buses.load_snapshot_mw > 0]),
        "per-bus load sums to TAMU total every hour": np.allclose(load.sum(axis=1), load_total, atol=1e-3),
        "renewables: 109 units, all wind/solar": ren.shape[1] == 109 and gen.loc[ren.columns, "fuel"].isin(["wind", "solar"]).all(),
        "no negative or missing time-series values": not (load.isna().any().any() or ren.isna().any().any()
                                                          or (load < 0).any().any() or (ren < 0).any().any()),
    }
    # area loads vs TAMU's scenarios file (independent export of the same .tsb)
    rows = re.findall(r"^\s*(\d+)\s+0\s+CT_TAREALOAD\s+(\d+)\s+CT_LOAD_ALL_P\s+CT_REP\s+([\d.]+);",
                      SCENARIOS_M.read_text(), flags=re.M)
    sc = pd.DataFrame(rows, columns=["hour", "area", "mw"]).astype({"hour": int, "area": int, "mw": float})
    sc = sc.pivot(index="hour", columns="area", values="mw")
    ours = load.T.groupby(buses.set_index("bus_num").area_id).sum().T
    # scenarios (Oct 2017) puts one small load in a different area than the 2018 case: areas 5 and 6
    # differ by up to ~4 MW in opposite directions, while the system total matches.
    checks["hourly total matches scenarios_ACTIVSg2000.m"] = np.allclose(ours.sum(axis=1).values, sc.sum(axis=1).values, atol=0.5)
    checks["area loads match scenarios_ACTIVSg2000.m (within 5 MW)"] = np.abs(ours.values - sc.values).max() < 5

    for name, ok in checks.items():
        print(f"  {'OK  ' if ok else 'FAIL'} {name}")
    if not all(checks.values()):
        raise SystemExit("consistency checks failed")

    over = (ren.max() - gen.loc[ren.columns, "p_max_mw"])
    over = over[over > 1e-3]
    print(f"  note: {len(over)} renewable series exceed nameplate (gen_id {list(over.index)}); series kept as-is")


# ---------------------------------------------------------------- main
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print("reading raw files ...")
    t = build_tables()
    load, load_total, ren = build_time_series(t["generators"])
    print("checks:")
    check_consistency(t, load, load_total, ren)

    for name in ["substations", "buses", "branches", "generators", "interfaces"]:
        t[name].to_csv(OUT / f"{name}.csv", index=False)
    stamp = "%Y-%m-%d %H:%M"
    load.round(3).to_csv(OUT / "load_hourly.csv", date_format=stamp)
    ren.round(3).to_csv(OUT / "renewables_hourly.csv", date_format=stamp)

    print("wrote:")
    for f in sorted(OUT.glob("*.csv")):
        print(f"  {f.name:24s} {f.stat().st_size / 1e6:6.1f} MB")


if __name__ == "__main__":
    main()
