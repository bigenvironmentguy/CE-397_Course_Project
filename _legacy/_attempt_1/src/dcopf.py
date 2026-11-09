"""Our own DC optimal power flow, written with CVXPY.

The problem, for one hour:

    minimize    sum_g  c2_g * P_g^2 + c1_g * P_g                       ($/h)
    over        P_g (MW per generator), theta_n (voltage angle per bus, radians)
    subject to
      (balance)  sum_{g at n} P_g - D_n = sum_{l leaving n} F_l - sum_{l entering n} F_l   for every bus n   -> dual = LMP_n
      (flow)     F_l = S_base * (theta_from - theta_to) / (x_l * tau_l)                    for every branch l
      (limit)    -rate_l - V_l <= F_l <= rate_l + V_l,  V_l >= 0                            -> duals = mu_l (shadow price)
      (gen)      Pmin_g <= P_g <= Pmax_g
      (ref)      theta_slack = 0

LMP_n is the dual of bus n's balance: the cost of serving 1 more MW at n.
mu_l is the dual of line l's limit: the cost saved per MW of extra capacity on l.

V_l is a violation (MW above the rating) charged at VIOLATION_PENALTY $/MWh in the objective.
Like ERCOT's SCED, a constraint that cannot be met is violated with its shadow price capped at
the penalty, instead of the whole problem being infeasible. At TAMU's 2016 peak some load
pockets cannot be served within ratings, so this matters.
"""
import time
from pathlib import Path

import cvxpy as cp
import numpy as np
import pandas as pd
import scipy.sparse as sp

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
S_BASE = 100.0  # MVA, mpc.baseMVA
BINDING_TOL = 1e-3  # $/MWh; a limit counts as binding when its shadow price exceeds this
VIOLATION_PENALTY = 5000.0  # $/MWh per MW above a rating (ERCOT's current offer cap)


def load_network():
    """Read the static processed tables."""
    return {name: pd.read_csv(PROCESSED / f"{name}.csv")
            for name in ["buses", "branches", "generators", "substations", "interfaces"]}


def snapshot_case(net):
    """Inputs that reproduce TAMU's own snapshot (the pandapower answer key):
    the .m in-service flags and limits, with wind/solar pinned at their snapshot output."""
    gen = net["generators"]
    vre = gen.fuel.isin(["wind", "solar"])
    p_min = np.where(vre, gen.p_snapshot_mw, gen.p_min_mw)
    p_max = np.where(vre, gen.p_snapshot_mw, gen.p_max_mw)
    on = gen.in_service.values
    load = net["buses"].set_index("bus_num").load_snapshot_mw
    return load, np.where(on, p_min, 0.0), np.where(on, p_max, 0.0)


def hourly_case(net, load_row, ren_row, load_mode="area"):
    """Inputs for one 2016 hour. Assumptions (prototype): every unit is available,
    no unit commitment (Pmin = 0), wind/solar can produce up to the hour's availability.

    load_mode="area": each area's hourly total is split over its buses in snapshot proportions
                      (how TAMU's scenarios_ACTIVSg2000.m drives the case in MATPOWER).
    load_mode="bus":  each bus follows its own TAMU series. About 100 buses then run at more than
                      5x their snapshot load, beyond what their radial lines/transformers can carry.
    """
    gen = net["generators"]
    p_max = gen.p_max_mw.to_numpy(copy=True)
    vre_ids = ren_row.index.astype(int)
    p_max[vre_ids] = ren_row.values

    buses = net["buses"].set_index("bus_num")
    load = pd.Series(0.0, index=buses.index)
    load[load_row.index.astype(int)] = load_row.values
    if load_mode == "area":
        snap = buses.load_snapshot_mw
        share = snap / snap.groupby(buses.area_id).transform("sum")
        load = share * buses.area_id.map(load.groupby(buses.area_id).sum())
    elif load_mode != "bus":
        raise ValueError(f"unknown load_mode {load_mode!r}")
    return load, np.zeros(len(gen)), p_max


def solve(net, load, p_min, p_max, penalty=VIOLATION_PENALTY, solver=cp.CLARABEL):
    buses, br, gen = net["buses"], net["branches"], net["generators"]
    n_bus, n_br, n_gen = len(buses), len(br), len(gen)
    pos = pd.Series(np.arange(n_bus), index=buses.bus_num)  # bus_num -> row position

    # incidence matrix A (branches x buses): +1 at the from bus, -1 at the to bus
    f, t = pos[br.from_bus].values, pos[br.to_bus].values
    rows = np.arange(n_br)
    A = sp.csr_matrix((np.r_[np.ones(n_br), -np.ones(n_br)], (np.r_[rows, rows], np.r_[f, t])), shape=(n_br, n_bus))
    # generator map G (buses x generators): 1 where generator g sits at bus n
    G = sp.csr_matrix((np.ones(n_gen), (pos[gen.bus_num].values, np.arange(n_gen))), shape=(n_bus, n_gen))

    tau = np.where(br.tap.values == 0, 1.0, br.tap.values)  # tap 0 means "line" (ratio 1)
    b = S_BASE / (br.x_pu.values * tau) * br.in_service.values  # MW per radian
    rate = br.rate_mw.values
    demand = load.reindex(buses.bus_num).fillna(0.0).values

    P = cp.Variable(n_gen)
    theta = cp.Variable(n_bus)
    V = cp.Variable(n_br, nonneg=True)  # MW above rating
    F = cp.multiply(b, A @ theta)  # branch flows, MW (positive = from -> to)

    balance = G @ P - demand == A.T @ F
    limit_hi = F <= rate + V
    limit_lo = -F <= rate + V
    constraints = [balance, limit_hi, limit_lo, P >= p_min, P <= p_max,
                   theta[int(np.flatnonzero(buses.is_slack)[0])] == 0]
    energy_cost = cp.sum(cp.multiply(gen.c2.values, cp.square(P)) + cp.multiply(gen.c1.values, P))
    cost = energy_cost + penalty * cp.sum(V)

    prob = cp.Problem(cp.Minimize(cost), constraints)
    t0 = time.perf_counter()
    prob.solve(solver=solver)
    if prob.status != cp.OPTIMAL:
        raise RuntimeError(f"DC-OPF not optimal: {prob.status}")

    # CVXPY's dual for "G P - D == A' F" is -(d cost / d D); flip the sign to get $/MWh
    lmp = -balance.dual_value
    mu_hi, mu_lo = limit_hi.dual_value, limit_lo.dual_value
    flow = np.asarray(F.value).ravel()
    p = P.value

    bus_res = pd.DataFrame({"bus_num": buses.bus_num, "lmp": lmp, "theta_deg": np.degrees(theta.value),
                            "load_mw": demand, "gen_mw": G @ p})
    br_res = pd.DataFrame({"branch_id": br.branch_id, "flow_mw": flow, "rate_mw": rate,
                           "loading_pct": 100 * np.abs(flow) / rate,
                           "mu": mu_hi + mu_lo,  # $/MWh; at most one side is nonzero
                           "mu_direction": np.where(mu_hi > mu_lo, 1, -1)})
    br_res["binding"] = br_res.mu > BINDING_TOL
    br_res["violation_mw"] = np.where(V.value > 1e-3, V.value, 0.0)
    br_res["violated"] = br_res.violation_mw > 0
    gen_res = pd.DataFrame({"gen_id": gen.gen_id, "p_mw": p, "p_min_mw": p_min, "p_max_mw": p_max,
                            "lmp": lmp[pos[gen.bus_num].values]})
    summary = {"status": prob.status, "solve_s": round(time.perf_counter() - t0, 2),
               "variable_cost": float(energy_cost.value), "penalty_cost": float(penalty * V.value.sum()),
               "load_mw": float(demand.sum()), "gen_mw": float(p.sum()),
               "n_binding": int(br_res.binding.sum()), "n_violated": int(br_res.violated.sum()),
               "lmp_min": float(lmp.min()), "lmp_max": float(lmp.max()),
               "lmp_mean_load_weighted": float((lmp * demand).sum() / demand.sum())}
    return {"summary": summary, "buses": bus_res, "branches": br_res, "generators": gen_res}


def interface_flows(net, br_res):
    """Flowgate flow = sum of flows on every branch tying the two areas, measured from -> to."""
    area = net["buses"].set_index("bus_num").area_id
    br = net["branches"]
    fa, ta = area[br.from_bus].values, area[br.to_bus].values
    rows = []
    for _, it in net["interfaces"].iterrows():
        a, z = it.from_area_id, it.to_area_id
        sign = np.where((fa == a) & (ta == z), 1, np.where((fa == z) & (ta == a), -1, 0))
        flow = float((sign * br_res.flow_mw.values).sum())
        rows.append({"interface_id": it.interface_id, "name": it["name"], "flow_mw": flow,
                     "limit_mw": it.limit_mw, "loading_pct": 100 * abs(flow) / it.limit_mw,
                     "n_ties": int((sign != 0).sum())})
    return pd.DataFrame(rows)
