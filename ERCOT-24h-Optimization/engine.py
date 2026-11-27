"""Sparse-matrix 24-hour Texas2k DC-OPF using IPOPT with wind and solar curtailment.

Reads only static CSVs in Optimization.zip. Fixed online commitment, lossless DC,
RATE_A approximated as MW, synthetic summer load multipliers. This is not a DYR
transient simulation. Independent hours; coupled ramps are not supported.
"""
from pathlib import Path
import io
import zipfile
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.csgraph import connected_components
import pyomo.environ as pyo

DEFAULT_PROFILE = np.array([.73,.70,.68,.67,.68,.71,.76,.81,.85,.88,.90,.92,
                            .94,.96,.98,.99,1.,.99,.97,.94,.89,.84,.79,.75])


def _read(source, name):
    source = Path(source)
    if source.is_file() and source.suffix.lower() == '.zip':
        with zipfile.ZipFile(source) as z:
            found = [p for p in z.namelist() if p.endswith('/static/' + name + '.csv')]
            if len(found) != 1:
                raise ValueError(f'Expected one static/{name}.csv, got {found}')
            return pd.read_csv(io.BytesIO(z.read(found[0])))
    root = source / 'static' if (source / 'static').is_dir() else source
    return pd.read_csv(root / (name + '.csv'))


def solve_24h_ipopt(source='Optimization.zip', output_dir='results_24h_n1',
                     profile=None, enforce_agc_ramps=False, base_mva=100.,
                     eps_abs=1e-7, eps_rel=1e-6, max_iter=200000,
                     verbose=False, wind_availability=None, solar_availability=None, solver_path=None, contingency=False, renewable_zero_min=True):
    """Return summary/hourly/dispatch/buses/branches; save CSVs on success.

    Default disables ramping to isolate feasibility of each hourly network.
    Coupled ramps are not supported. Previous hourly primal values initialize the next solve.
    """
    buses = _read(source,'buses')
    lines = _read(source,'branches')
    gens = _read(source,'generators')
    lines = lines.loc[lines.in_service.astype(bool)].reset_index(drop=True)
    if contingency:
        target = gens.generator_id.eq(379)
        if target.sum() != 1:
            raise ValueError('Expected exactly one generator ID 379')
        row = gens.loc[target].iloc[0]
        if int(row.bus_number) != 7099 or str(row.fuel).lower() != 'nuclear' or not bool(row.in_service) or not np.isclose(row.maximum_real_power_mw,1354.3):
            raise ValueError('Contingency generator identity/status mismatch')
        gens.loc[target, 'in_service'] = False
        gens.loc[target, 'real_power_output_mw'] = 0.0
        print('N-1: generator 379, bus 7099, offline for all 24 hours')
    gens = gens.loc[gens.in_service.astype(bool)].reset_index(drop=True)
    profile = DEFAULT_PROFILE.copy() if profile is None else np.asarray(profile,dtype=float)
    if profile.ndim != 1 or len(profile)==0 or not np.isfinite(profile).all() or (profile<=0).any():
        raise ValueError('profile must be positive finite hourly multipliers')
    if (gens.cost_cubic.abs()>1e-10).any() or (gens.cost_quadratic<-1e-12).any():
        raise ValueError('Expected convex quadratic costs with zero cubic terms')
    if lines.empty or gens.empty: raise ValueError("No active branches or generators; unsupported topology")
    n, nl, ng, nt = len(buses),len(lines),len(gens),len(profile)
    ids = buses.bus_number.astype(int).to_numpy()
    bmap = {int(b):i for i,b in enumerate(ids)}
    fr = np.array([bmap[int(v)] for v in lines.from_bus_number])
    to = np.array([bmap[int(v)] for v in lines.to_bus_number])
    gb = np.array([bmap[int(v)] for v in gens.bus_number])
    x = lines.reactance_pu.to_numpy(float)
    tap = lines.tap_ratio.to_numpy(float).copy()
    tap[np.abs(tap)<1e-12]=1.
    rating = lines.continuous_rating_mva.to_numpy(float)
    if np.any(np.abs(x)<1e-12) or np.any(rating<=0):
        raise ValueError('Invalid in-service branch reactance or rating')
    b = base_mva/(x*tap)
    shift = np.deg2rad(lines.phase_shift_deg.to_numpy(float))
    offset = -b*shift
    demand = buses.real_load_mw.to_numpy(float)
    pmin = gens.minimum_real_power_mw.to_numpy(float).copy()
    pmax = gens.maximum_real_power_mw.to_numpy(float)
    c2 = gens.cost_quadratic.to_numpy(float)
    c1 = gens.cost_linear.to_numpy(float)
    c0 = gens.cost_fixed.to_numpy(float)
    if np.any(pmin>pmax): raise ValueError('Generator PMIN exceeds PMAX')

    # Wind units can curtail down to zero. Preserve their original PMAX as
    # a constant availability assumption unless an explicit 24-hour profile is supplied.
    is_wind = gens.fuel.fillna('').astype(str).str.strip().str.lower().eq('wind').to_numpy()
    is_solar = gens.fuel.fillna('').astype(str).str.strip().str.lower().eq('solar').to_numpy()
    is_renewable = is_wind | is_solar
    if renewable_zero_min: pmin[is_renewable] = 0.0
    wind_count = int(is_wind.sum())
    if wind_availability is None:
        wind_mult = np.ones(nt)
        wind_source = 'constant_original_pmax_assumption'
    else:
        wind_mult = np.asarray(wind_availability, dtype=float)
        if wind_mult.shape != (nt,) or not np.isfinite(wind_mult).all() or (wind_mult < 0).any() or (wind_mult > 1).any():
            raise ValueError('wind_availability must contain hourly finite multipliers between 0 and 1')
        wind_source = 'user_supplied_24h_multiplier'
    solar_mult = np.ones(nt) if solar_availability is None else np.asarray(solar_availability, dtype=float)
    if solar_mult.shape != (nt,) or not np.isfinite(solar_mult).all() or (solar_mult < 0).any() or (solar_mult > 1).any():
        raise ValueError('solar_availability must contain hourly finite multipliers between 0 and 1')
    solar_source = 'constant_original_pmax_assumption' if solar_availability is None else 'user_supplied_24h_multiplier'
    hourly_pmax = np.tile(pmax, (nt, 1))
    hourly_pmax[:, is_solar] *= solar_mult[:, None]
    hourly_pmax[:, is_wind] *= wind_mult[:, None]
    if np.any(hourly_pmax < pmin[None, :] - 1e-9):
        raise ValueError('Renewable availability and generator minimum limits are inconsistent')

    # Branch incidence A: +1 at from bus, -1 at to bus. Flow = D*theta + offset.
    A = sparse.coo_matrix((np.r_[np.ones(nl),-np.ones(nl)],
                          (np.r_[np.arange(nl),np.arange(nl)],np.r_[fr,to])),
                          shape=(nl,n)).tocsc()
    D = sparse.diags(b,format='csc') @ A
    C = sparse.coo_matrix((np.ones(ng),(gb,np.arange(ng))),shape=(n,ng)).tocsc()
    B = (A.T @ D).tocsc()
    ncomp, labels = connected_components((abs(A).T@abs(A)).tocsr(),directed=False)
    refs=[]
    for k in range(ncomp):
        members=np.flatnonzero(labels==k)
        preferred=[i for i in members if int(buses.iloc[i].bus_type)==3]
        refs.append(preferred[0] if preferred else int(members[0]))
        if np.any(hourly_pmax[:, np.isin(gb,members)].sum(axis=1)+1e-5 < demand[members].sum()*profile):
            raise ValueError(f'Island {k} has insufficient maximum generation')

    # Single-hour optimization in MW, matching the validated snapshot.
    if enforce_agc_ramps:
        raise ValueError('Sequential independent hours do not support coupled ramps')
    nramp=0
    nv=ng+n
    pg=np.empty((nt,ng)); theta=np.empty((nt,n)); lmp=np.empty((nt,n))
    gen_at=[np.flatnonzero(gb==i).tolist() for i in range(n)]
    out_at=[np.flatnonzero(fr==i).tolist() for i in range(n)]
    in_at=[np.flatnonzero(to==i).tolist() for i in range(n)]
    solver=pyo.SolverFactory('ipopt',**({'executable':solver_path} if solver_path else {}))
    if not solver.available(exception_flag=False): raise RuntimeError('IPOPT executable unavailable; supply solver_path')
    solver.options.update({'tol':min(eps_rel,1e-8),'constr_viol_tol':eps_abs,'max_iter':max_iter,'bound_relax_factor':0.0,'acceptable_iter':0})
    statuses=[]
    for t in range(nt):
        # Rebuild using the validated snapshot's MW formulation.
        d=demand*profile[t]
        init=pg[t-1] if t else gens.real_power_output_mw.to_numpy(float)
        init=np.clip(init,pmin,hourly_pmax[t])
        m=pyo.ConcreteModel()
        m.G=pyo.RangeSet(0,ng-1); m.N=pyo.RangeSet(0,n-1); m.L=pyo.RangeSet(0,nl-1)
        m.pg=pyo.Var(m.G,bounds=lambda m,g:(float(pmin[g]),float(hourly_pmax[t,g])),initialize=lambda m,g:float(init[g]))
        m.theta=pyo.Var(m.N,initialize=lambda m,i:float(theta[t-1,i]) if t else 0.)
        m.flow=pyo.Var(m.L,initialize=0.)
        m.dc_flow=pyo.Constraint(m.L,rule=lambda m,l:m.flow[l]==float(b[l])*(m.theta[int(fr[l])]-m.theta[int(to[l])]-float(shift[l])))
        m.balance=pyo.Constraint(m.N,rule=lambda m,i:sum(m.pg[g] for g in gen_at[i])-sum(m.flow[l] for l in out_at[i])+sum(m.flow[l] for l in in_at[i])-float(d[i])==0)
        m.upper_flow=pyo.Constraint(m.L,rule=lambda m,l:m.flow[l]<=float(rating[l]))
        m.lower_flow=pyo.Constraint(m.L,rule=lambda m,l:-m.flow[l]<=float(rating[l]))
        m.reference=pyo.Constraint(range(len(refs)),rule=lambda m,k:m.theta[refs[k]]==0)
        m.obj=pyo.Objective(expr=sum(float(c2[g])*m.pg[g]**2+float(c1[g])*m.pg[g]+float(c0[g]) for g in range(ng)))
        m.dual=pyo.Suffix(direction=pyo.Suffix.IMPORT)
        result=solver.solve(m,tee=verbose)
        status=result.solver.termination_condition
        if status not in (pyo.TerminationCondition.optimal,pyo.TerminationCondition.locallyOptimal):
            raise RuntimeError(f'Hour {t+1}: IPOPT {status}; feasibility not established')
        pg[t]=[pyo.value(m.pg[g]) for g in range(ng)]
        theta[t]=[pyo.value(m.theta[i]) for i in range(n)]
        lmp[t]=[m.dual.get(m.balance[i],np.nan) for i in range(n)]
        f=np.array([pyo.value(m.flow[l]) for l in range(nl)])
        nodal=np.asarray(C@pg[t]-A.T@f-d).ravel()
        errors=[np.max(np.abs(nodal)),np.max(np.maximum(np.abs(f)-rating,0)),max(np.max(np.maximum(pmin-pg[t],0)),np.max(np.maximum(pg[t]-hourly_pmax[t],0))),np.max(np.abs(f-(D@theta[t]+offset)))]
        if max(errors)>0.1 or not np.isfinite(errors).all():
            i=int(np.argmax(np.abs(nodal)))
            raise RuntimeError(f'Hour {t+1}: validation failed (balance, branch, generator, DC flow MW): {errors}; worst bus {ids[i]}, total generation minus demand {pg[t].sum()-d.sum():.6g} MW')
        if not np.isfinite(lmp[t]).all(): raise RuntimeError(f'Hour {t+1}: nonfinite LMP')
        statuses.append(str(status))
        print(f'Hour {t+1:02d}: {status}, max violation={max(errors):.6g} MW',flush=True)
    flows=(D@theta.T).T+offset
    max_balance=float(np.max(np.abs((C@pg.T).T-(A.T@flows.T).T-profile[:,None]*demand)))
    max_overflow=float(np.max(np.maximum(np.abs(flows)-rating,0)))
    max_gen_bound=float(max(np.max(np.maximum(pmin-pg,0)),np.max(np.maximum(pg-hourly_pmax,0))))
    cost=np.sum(c2[None,:]*pg**2+c1[None,:]*pg+c0[None,:],axis=1)
    hourly=pd.DataFrame({'hour':np.arange(1,nt+1),'load_multiplier':profile,
        'total_load_mw':demand.sum()*profile,'total_generation_mw':pg.sum(axis=1),
        'production_cost_usd':cost,
        'solar_available_mw':hourly_pmax[:,is_solar].sum(axis=1),
        'solar_dispatched_mw':pg[:,is_solar].sum(axis=1),
        'solar_curtailed_mw':(hourly_pmax[:,is_solar]-pg[:,is_solar]).sum(axis=1),
        'wind_available_mw':hourly_pmax[:,is_wind].sum(axis=1),
        'wind_dispatched_mw':pg[:,is_wind].sum(axis=1),
        'wind_curtailed_mw':(hourly_pmax[:,is_wind]-pg[:,is_wind]).sum(axis=1),
        'load_weighted_lmp_usd_per_mwh':
        (lmp@demand)/demand.sum(),
        'online_generators':ng, 'binding_branches':np.sum(np.abs(np.abs(flows)-rating)<1e-2,axis=1)})
    dispatch=pd.DataFrame({'hour':np.repeat(np.arange(1,nt+1),ng),
        'generator_id':np.tile(gens.generator_id.to_numpy(),nt),
        'bus_number':np.tile(gens.bus_number.to_numpy(),nt),'p_mw':pg.ravel(),
        'fuel':np.tile(gens.fuel.to_numpy(),nt),
        'available_max_mw':hourly_pmax.ravel(),
        'solar_curtailment_mw':np.where(np.tile(is_solar,nt), (hourly_pmax-pg).ravel(), 0.0),
        'minimum_mw':np.tile(pmin,nt),
        'wind_curtailment_mw':np.where(np.tile(is_wind,nt), (hourly_pmax-pg).ravel(), 0.0)})
    bus_prices=pd.DataFrame({'hour':np.repeat(np.arange(1,nt+1),n),
        'bus_number':np.tile(ids,nt),'load_mw':(profile[:,None]*demand).ravel(),
        'lmp_usd_per_mwh':lmp.ravel(),'angle_deg':np.rad2deg(theta).ravel()})
    branch_flows=pd.DataFrame({'hour':np.repeat(np.arange(1,nt+1),nl),
        'branch_id':np.tile(lines.branch_id.to_numpy(),nt),
        'from_bus_number':np.tile(lines.from_bus_number.to_numpy(),nt), 'to_bus_number':np.tile(lines.to_bus_number.to_numpy(),nt), 'flow_mw':flows.ravel(),'rate_a_mw_approx':np.tile(rating,nt),
        'loading_pct':(100*np.abs(flows)/rating).ravel()})
    summary=pd.DataFrame([{'daily_cost_usd':cost.sum(),
        'average_hourly_cost_usd':cost.mean(),'peak_load_mw':demand.sum()*profile.max(),
        'daily_energy_mwh':(demand.sum()*profile).sum(),
        'scenario':'n_minus_1' if contingency else 'normal',
        'tripped_generator_id':379 if contingency else None,
        'online_generators':ng,'wind_generators':wind_count,
        'wind_availability_source':wind_source,
        'solar_generators':int(is_solar.sum()),'solar_availability_source':solar_source,
        'ramp_constrained_generators':nramp,
        'max_nodal_balance_error_mw':max_balance,
        'max_branch_overload_mw':max_overflow,
        'max_generator_limit_violation_mw':max_gen_bound,
        'ipopt_status':'; '.join(sorted(set(statuses))),
        'profile_type':'illustrative_summer_day_not_historical'}])
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    for name,df in [('summary.csv',summary),('hourly_summary.csv',hourly),
                    ('dispatch_24h.csv',dispatch),('bus_lmps_24h.csv',bus_prices),
                    ('branch_flows_24h.csv',branch_flows)]:df.to_csv(out/name,index=False)
    print(summary.to_string(index=False))
    print('Results saved to:',out.resolve())
    return {'summary':summary,'hourly':hourly,'dispatch':dispatch,
            'buses':bus_prices,'branches':branch_flows,'hourly_solver_status':statuses}




