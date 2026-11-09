"""Check our DC-OPF against pandapower's rundcopp on TAMU's snapshot (the answer key).

Run from the grid-model folder:  python _attempt_1/src/validate_snapshot.py
"""
import warnings

import numpy as np
import pandas as pd

import _legacy._attempt_1.src.dcopf as dcopf

warnings.filterwarnings("ignore")


def pandapower_answer():
    import pandapower as pp
    from pandapower.converter.matpower import from_mpc

    net = from_mpc(str(dcopf.ROOT.parent / "data" / "ACTIVSg2000" / "case_ACTIVSg2000.m"), f_hz=60)
    pp.rundcopp(net)
    # .m branch row -> pandapower (element_type, element), so flows line up with our branch_id
    lookup = net._from_ppc_lookups["branch"].sort_index()
    res = {"line": net.res_line.p_from_mw, "impedance": net.res_impedance.p_from_mw}
    flows = np.array([res[typ][el] for el, typ in zip(lookup.element.astype(int), lookup.element_type)])
    lmp = net.res_bus.lam_p
    gen_mw = net.res_gen.p_mw.sum() + net.res_sgen.p_mw.sum() + net.res_ext_grid.p_mw.sum()
    return {"cost": net.res_cost, "flows": flows, "lmp": lmp.values, "gen_mw": gen_mw}


def main():
    net = dcopf.load_network()
    load, p_min, p_max = dcopf.snapshot_case(net)
    res = dcopf.solve(net, load, p_min, p_max)
    s = res["summary"]
    c0_online = net["generators"].c0[net["generators"].in_service].sum()
    total_cost = s["variable_cost"] + c0_online

    print("pandapower answer key ...")
    pp_ans = pandapower_answer()
    flow_diff = np.abs(res["branches"].flow_mw.values - pp_ans["flows"])
    checks = {
        f"total cost {total_cost:,.2f} vs {pp_ans['cost']:,.2f} $/h": abs(total_cost - pp_ans["cost"]) < 1.0,
        f"generation {s['gen_mw']:,.2f} = load {s['load_mw']:,.2f} MW": abs(s["gen_mw"] - s["load_mw"]) < 1e-3,
        f"LMP range {s['lmp_min']:.4f}-{s['lmp_max']:.4f} vs pandapower {pp_ans['lmp'].min():.4f}-{pp_ans['lmp'].max():.4f}":
            np.allclose(res["buses"].lmp.values, pp_ans["lmp"], atol=0.01),
        f"branch flows match (max diff {flow_diff.max():.3f} MW)": flow_diff.max() < 0.5,
        f"binding limits: {s['n_binding']}": True,
    }

    # LMP meaning check: 1 extra MW at one load bus should raise cost by that bus's LMP
    bus = int(load.idxmax())
    load2 = load.copy()
    load2[bus] += 1.0
    res2 = dcopf.solve(net, load2, p_min, p_max)
    delta = res2["summary"]["variable_cost"] - s["variable_cost"]
    lmp_bus = float(res["buses"].set_index("bus_num").lmp[bus])
    checks[f"+1 MW at bus {bus}: cost +{delta:.3f} $/h vs LMP {lmp_bus:.3f} $/MWh"] = abs(delta - lmp_bus) < 0.05

    for name, ok in checks.items():
        print(f"  {'OK  ' if ok else 'FAIL'} {name}")
    print(f"  solve time {s['solve_s']} s;  max line/transformer loading {res['branches'].loading_pct.max():.1f} %")


if __name__ == "__main__":
    main()
