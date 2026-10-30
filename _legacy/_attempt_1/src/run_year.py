"""Solve the DC-OPF for every hour of 2016 and save compact summaries.

Run from the grid-model folder:  python _attempt_1/src/run_year.py [area|bus]

Writes output/year_<mode>_hours.csv    one row per hour (load, LMP stats, binding count, ...)
       output/year_<mode>_branches.csv one row per branch (hours binding, mean shadow price, ...)
"""
import sys
import time
import warnings

import numpy as np
import pandas as pd

import _legacy._attempt_1.src.dcopf as dcopf

warnings.filterwarnings("ignore")
OUTPUT = dcopf.ROOT / "output"


def main(load_mode="area"):
    OUTPUT.mkdir(exist_ok=True)
    net = dcopf.load_network()
    load = pd.read_csv(dcopf.PROCESSED / "load_hourly.csv", index_col=0, parse_dates=True)
    ren = pd.read_csv(dcopf.PROCESSED / "renewables_hourly.csv", index_col=0, parse_dates=True)
    vre = net["generators"].fuel.isin(["wind", "solar"]).values
    n_br = len(net["branches"])
    hours_binding, mu_sum, max_loading = np.zeros(n_br), np.zeros(n_br), np.zeros(n_br)

    rows, t0 = [], time.time()
    for k, ts in enumerate(load.index):
        l, p_min, p_max = dcopf.hourly_case(net, load.loc[ts], ren.loc[ts], load_mode)
        r = dcopf.solve(net, l, p_min, p_max)
        s, b = r["summary"], r["branches"]
        hours_binding += b.binding.values
        mu_sum += b.mu.values
        max_loading = np.maximum(max_loading, b.loading_pct.values)
        rows.append({"timestamp": ts, **{k_: s[k_] for k_ in
                     ["load_mw", "variable_cost", "n_binding", "n_violated", "lmp_min", "lmp_max", "lmp_mean_load_weighted"]},
                     "vre_available_mw": p_max[vre].sum(),
                     "curtailed_mw": (p_max[vre] - r["generators"].p_mw.values[vre]).sum()})
        if k % 500 == 0:
            print(f"  {k:5d}/{len(load)}  {time.time() - t0:5.0f}s", flush=True)

    pd.DataFrame(rows).round(3).to_csv(OUTPUT / f"year_{load_mode}_hours.csv", index=False)
    pd.DataFrame({"branch_id": net["branches"].branch_id, "hours_binding": hours_binding.astype(int),
                  "mean_mu": (mu_sum / len(load)).round(4), "max_loading_pct": max_loading.round(2)}
                 ).to_csv(OUTPUT / f"year_{load_mode}_branches.csv", index=False)
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(*sys.argv[1:])
