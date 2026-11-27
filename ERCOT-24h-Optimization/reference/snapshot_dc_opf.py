"""Texas2k Series24 Case 1 static-CSV snapshot DC-OPF (Pyomo + IPOPT).

Run: python snapshot_dc_opf.py --zip Optimization.zip --solver-path "C:\\path\\to\\ipopt.exe"
Requires: pip install pandas numpy scipy pyomo

DC assumptions: lossless, |V|=1 pu, RATE_A treated as MW active-flow limits,
no reactive power or AC losses, saved online status is fixed.
"""
import argparse
import io
from pathlib import Path
import zipfile
import numpy as np
import pandas as pd
import pyomo.environ as pyo
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def load_static(source):
    """Read static CSVs from the supplied package ZIP or extracted package directory."""
    source = Path(source)
    names = ('buses', 'branches', 'generators', 'loads', 'interfaces')
    if source.is_file() and source.suffix.lower() == '.zip':
        with zipfile.ZipFile(source) as z:
            result = {}
            for name in names:
                matches = [p for p in z.namelist() if p.endswith('/static/' + name + '.csv')]
                if len(matches) != 1:
                    raise ValueError(f'Expected exactly one static/{name}.csv, found {matches}')
                result[name] = pd.read_csv(io.BytesIO(z.read(matches[0])))
            return result
    root = source / 'static' if (source / 'static').is_dir() else source
    return {name: pd.read_csv(root / (name + '.csv')) for name in names}


def solve_snapshot(source, solver_path=None, output_dir='snapshot_results', tee=False,
                   base_mva=100.0):
    data = load_static(source)
    buses, lines, gens = (data[k].copy() for k in ('buses', 'branches', 'generators'))
    buses['bus_number'] = buses.bus_number.astype(int)
    lines = lines.loc[lines.in_service.astype(bool)].copy().reset_index(drop=True)
    online = gens.loc[gens.in_service.astype(bool)].copy().reset_index(drop=True)
    if online.empty:
        raise ValueError('No online generators')
    if (online.cost_cubic.abs() > 1e-10).any():
        raise ValueError('Nonzero cubic coefficients: this script supports quadratic costs only')
    if (online.cost_quadratic < -1e-12).any():
        raise ValueError('Nonconvex quadratic cost detected; IPOPT may find a local optimum')
    if (lines.reactance_pu.abs() < 1e-12).any():
        raise ValueError('In-service branch has zero reactance')
    if (online.minimum_real_power_mw > online.maximum_real_power_mw).any():
        raise ValueError('Online generator with PMIN > PMAX')
    if (lines.continuous_rating_mva <= 0).any():
        raise ValueError('Nonpositive in-service branch RATE_A; inspect before solving')

    bus_ids = buses.bus_number.tolist()
    bmap = {int(bus): i for i, bus in enumerate(bus_ids)}
    nbus, nline, ngen = len(buses), len(lines), len(online)
    f = np.array([bmap[int(x)] for x in lines.from_bus_number], dtype=int)
    t = np.array([bmap[int(x)] for x in lines.to_bus_number], dtype=int)
    gen_bus = np.array([bmap[int(x)] for x in online.bus_number], dtype=int)
    # Original MATPOWER convention: zero tap means unity tap.
    tap = lines.tap_ratio.to_numpy(float)
    tap[np.abs(tap) < 1e-12] = 1.0
    bcoef = base_mva / (lines.reactance_pu.to_numpy(float) * tap)
    shift = np.deg2rad(lines.phase_shift_deg.to_numpy(float))
    rating = lines.continuous_rating_mva.to_numpy(float)
    demand = buses.real_load_mw.to_numpy(float)
    pmin = online.minimum_real_power_mw.to_numpy(float)
    pmax = online.maximum_real_power_mw.to_numpy(float)
    c2 = online.cost_quadratic.to_numpy(float)
    c1 = online.cost_linear.to_numpy(float)
    c0 = online.cost_fixed.to_numpy(float)

    adj = coo_matrix((np.ones(2*nline), (np.r_[f,t], np.r_[t,f])),shape=(nbus,nbus)).tocsr()
    ncomp, labels = connected_components(adj, directed=False)
    refs = []
    for comp in range(ncomp):
        members = np.flatnonzero(labels == comp)
        preferred = [i for i in members if int(buses.iloc[i].bus_type) == 3]
        refs.append(int(preferred[0] if preferred else members[0]))
        supply = pmax[np.isin(gen_bus,members)].sum()
        required = demand[members].sum()
        if supply + 1e-6 < required:
            raise ValueError(f'Island {comp}: max supply {supply:.2f} < load {required:.2f} MW')
    gen_at = [[] for _ in range(nbus)]
    out_at = [[] for _ in range(nbus)]
    in_at = [[] for _ in range(nbus)]
    for g, i in enumerate(gen_bus): gen_at[i].append(g)
    for l, (i,j) in enumerate(zip(f,t)):
        out_at[i].append(l); in_at[j].append(l)

    m = pyo.ConcreteModel('Texas2k_snapshot_DC_OPF')
    m.B = pyo.RangeSet(0,nbus-1)
    m.L = pyo.RangeSet(0,nline-1)
    m.G = pyo.RangeSet(0,ngen-1)
    m.pg = pyo.Var(m.G, bounds=lambda m,g:(float(pmin[g]),float(pmax[g])),
                   initialize=lambda m,g:float(np.clip(online.iloc[g].real_power_output_mw,pmin[g],pmax[g])))
    m.theta = pyo.Var(m.B, initialize=0.0)
    m.flow = pyo.Var(m.L, initialize=0.0)
    m.objective = pyo.Objective(expr=sum(float(c2[g])*m.pg[g]**2 + float(c1[g])*m.pg[g] + float(c0[g]) for g in range(ngen)))
    m.dc_flow = pyo.Constraint(m.L, rule=lambda m,l: m.flow[l] == float(bcoef[l])*(m.theta[int(f[l])]-m.theta[int(t[l])]-float(shift[l])))
    # Uniform nodal-balance orientation: generation - outgoing + incoming - demand == 0.
    m.balance = pyo.Constraint(m.B,rule=lambda m,i:
        sum(m.pg[g] for g in gen_at[i])
        - sum(m.flow[l] for l in out_at[i])
        + sum(m.flow[l] for l in in_at[i])
        - float(demand[i]) == 0)
    m.upper_flow = pyo.Constraint(m.L,rule=lambda m,l: m.flow[l] <= float(rating[l]))
    m.lower_flow = pyo.Constraint(m.L,rule=lambda m,l: -m.flow[l] <= float(rating[l]))
    m.reference = pyo.Constraint(range(len(refs)),rule=lambda m,k: m.theta[refs[k]] == 0)
    m.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)

    if solver_path:
        solver = pyo.SolverFactory('ipopt', executable=solver_path)
    else:
        solver = pyo.SolverFactory('ipopt')
    if not solver.available(exception_flag=False):
        raise RuntimeError('IPOPT not found. Supply --solver-path with the path to ipopt.exe')
    solver.options['tol'] = 1e-8
    solver.options['max_iter'] = 3000
    result = solver.solve(m, tee=tee)
    status = result.solver.termination_condition
    if status not in (pyo.TerminationCondition.optimal,pyo.TerminationCondition.locallyOptimal):
        raise RuntimeError(f'Solver did not converge to an optimum: {status}')

    pg = np.array([pyo.value(m.pg[g]) for g in range(ngen)])
    theta = np.array([pyo.value(m.theta[i]) for i in range(nbus)])
    flows = np.array([pyo.value(m.flow[l]) for l in range(nline)])
    # For the uniform balance orientation above, Pyomo/IPOPT dual is marginal price.
    lmps = np.array([float(m.dual.get(m.balance[i],np.nan)) for i in range(nbus)])
    # Validate primal physics independently from model constraint objects.
    nodal = np.bincount(gen_bus,weights=pg,minlength=nbus) - demand
    np.add.at(nodal,f,-flows)
    np.add.at(nodal,t,flows)
    pf = bcoef*(theta[f]-theta[t]-shift)
    errors = {'max_nodal_balance_mw':float(np.max(np.abs(nodal))),
              'max_dc_flow_error_mw':float(np.max(np.abs(flows-pf))),
              'total_generation_minus_load_mw':float(pg.sum()-demand.sum())}
    if max(abs(v) for v in errors.values()) > 1e-3:
        raise RuntimeError(f'Post-solve validation failed: {errors}')

    dispatch = online[['generator_id','bus_number','unit_number','fuel','generator_type']].copy()
    dispatch['p_mw'] = pg
    dispatch['pmin_mw'] = pmin
    dispatch['pmax_mw'] = pmax
    dispatch['marginal_cost_usd_per_mwh'] = 2*c2*pg+c1
    dispatch['production_cost_usd_per_hour'] = c2*pg**2+c1*pg+c0
    buses_out = buses[['bus_number','bus_name','bus_type','area_id']].copy()
    buses_out['load_mw'] = demand
    buses_out['angle_deg'] = np.rad2deg(theta)
    buses_out['lmp_usd_per_mwh'] = lmps
    branches_out = lines[['branch_id','branch_name','from_bus_number','to_bus_number']].copy()
    branches_out['flow_mw'] = flows
    branches_out['rate_a_mw_approx'] = rating
    branches_out['loading_pct'] = 100*np.abs(flows)/rating
    branches_out['upper_shadow_usd_per_mwh'] = [max(0.0,-float(m.dual.get(m.upper_flow[l],0))) for l in range(nline)]
    branches_out['lower_shadow_usd_per_mwh'] = [max(0.0,-float(m.dual.get(m.lower_flow[l],0))) for l in range(nline)]
    branches_out['binding'] = (rating-np.abs(flows)) < 1e-3
    objective = float(pyo.value(m.objective))
    summary = pd.DataFrame([{'hourly_cost_usd':objective,
                             'five_minute_cost_usd':objective/12,
                             'total_load_mw':demand.sum(),
                             'total_dispatch_mw':pg.sum(),
                             'online_generators':ngen,
                             'in_service_branches':nline,
                             'islands':ncomp,
                             'load_weighted_lmp_usd_per_mwh':float(np.dot(lmps,demand)/demand.sum()),
                             'median_lmp_usd_per_mwh':float(np.median(lmps)),
                             'min_lmp_usd_per_mwh':float(np.min(lmps)),
                             'max_lmp_usd_per_mwh':float(np.max(lmps)),
                             'binding_branches':int(branches_out.binding.sum()),
                             **errors}])
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True,exist_ok=True)
    for filename,frame in [('summary.csv',summary),('dispatch.csv',dispatch),
                           ('bus_lmps.csv',buses_out),('branch_flows.csv',branches_out)]:
        frame.to_csv(output_dir/filename,index=False)
    print('\nTexas2k snapshot DC-OPF results')
    print(summary.to_string(index=False))
    print('\nTop 10 loaded branches:')
    print(branches_out.nlargest(10,'loading_pct').to_string(index=False))
    print(f'\nResults saved to {output_dir.resolve()}')
    return {'summary':summary,'dispatch':dispatch,'buses':buses_out,'branches':branches_out,
            'model':m,'solver_result':result}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Texas2k static-CSV snapshot DC-OPF')
    parser.add_argument('--zip',dest='source',default='Optimization.zip',help='ZIP or extracted package directory')
    parser.add_argument('--solver-path',default=None,help='Full path to ipopt.exe')
    parser.add_argument('--output-dir',default='snapshot_results')
    parser.add_argument('--tee',action='store_true')
    args = parser.parse_args()
    solve_snapshot(args.source,args.solver_path,args.output_dir,args.tee)
