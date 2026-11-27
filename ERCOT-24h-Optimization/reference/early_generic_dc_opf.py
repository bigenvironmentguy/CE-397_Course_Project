"""Generic single-snapshot DC-OPF with flowgates, duals, PTDF, and DC-PF verification.

Dependencies: numpy pandas scipy pyomo; solver: IPOPT (or compatible Pyomo solver).
Example notebook:
 from dc_opf import solve, three_node_test
 three_node_test(solver_path=r'C:\\path\\to\\ipopt.exe')
 result = solve('.', base_mva=100, solver_path=r'C:\\path\\to\\ipopt.exe')

For generic networks supply flowgate_members.csv with columns
interface_id,branch_id,direction; interfaces.csv has interface_id,limit_mw.
For the supplied dataset only, the fallback derives interface membership from
bus group identifiers (from_area_id, to_area_id) in the provided files.
"""
from pathlib import Path
import argparse
import warnings
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix, diags, bmat
from scipy.sparse.linalg import splu
import pyomo.environ as pyo
from pyomo.opt import TerminationCondition


def _load(folder, name, required=True):
    matches = sorted(Path(folder).glob(name+'*.csv'))
    if not matches:
        if required: raise FileNotFoundError(f'Missing {name}*.csv in {folder}')
        return None
    if len(matches)>1: raise ValueError(f'Multiple {name}*.csv files: {matches}')
    return pd.read_csv(matches[0])


def _components(n, fr, to):
    parent=list(range(n))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for a,b in zip(fr,to): parent[root(int(a))]=root(int(b))
    groups={}
    for i in range(n): groups.setdefault(root(i),[]).append(i)
    return list(groups.values())


def _flowgates(buses, branches, interfaces, members=None):
    """Return mapping gate_id -> [(branch_id, signed_direction), ...]."""
    if interfaces is None or interfaces.empty: return {}, {}
    limits={int(r.interface_id):float(r.limit_mw) for r in interfaces.itertuples(index=False)}
    if len(limits)!=len(interfaces): raise ValueError('Duplicate interface_id')
    if members is not None:
        needed={'interface_id','branch_id','direction'}
        if not needed.issubset(members.columns): raise ValueError(f'flowgate_members.csv needs {needed}')
        entries={k:[] for k in limits}
        for r in members.itertuples(index=False):
            k=int(r.interface_id); l=int(r.branch_id);d=float(r.direction)
            if k not in entries or l not in branches.index or d not in (-1,1):
                raise ValueError(f'Invalid flowgate membership: {k}, {l}, {d}')
            entries[k].append((l,d))
    else:
        # Dataset-specific fallback: only lines crossing the two specified bus groups.
        # This is NOT a substitute for explicit interface membership in a general case.
        needed={'area_id'}
        if not needed.issubset(buses.columns) or not {'from_area_id','to_area_id'}.issubset(interfaces.columns):
            raise ValueError('Provide flowgate_members.csv with explicit signed member branches')
        group=buses.set_index('bus_number')['area_id'].to_dict()
        entries={}
        for r in interfaces.itertuples(index=False):
            a=int(r.from_area_id);b=int(r.to_area_id);k=int(r.interface_id)
            entries[k]=[]
            for line in branches.itertuples(index=False):
                u=group[int(line.from_bus_number)];v=group[int(line.to_bus_number)]
                if u==a and v==b: entries[k].append((int(line.branch_id),1.0))
                elif u==b and v==a: entries[k].append((int(line.branch_id),-1.0))
    empty=[k for k,ls in entries.items() if not ls]
    if empty:
        warnings.warn(f'Interfaces without crossing member branches omitted: {empty}. '
                      'Supply flowgate_members.csv if membership differs.')
        for k in empty:
            del entries[k]
            del limits[k]
    return entries,limits


def run_model(buses, branches, gens, interfaces=None, members=None, base_mva=100.0,
              solver_name='ipopt', solver_path=None, output_dir=None, tee=False,
              verify=True, expected=None):
    """Solve and return DataFrames, plus diagnostics. Bus/load and generator cost units must be consistent."""
    buses=buses.copy().set_index('bus_number',drop=False)
    branches=branches.loc[branches.in_service.astype(bool)].copy().set_index('branch_id',drop=False)
    gens=gens.loc[gens.in_service.astype(bool)].copy().set_index('generator_id',drop=False)
    if buses.index.has_duplicates or branches.index.has_duplicates or gens.index.has_duplicates:
        raise ValueError('Duplicate bus/branch/generator IDs')
    if not set(branches.from_bus_number).union(branches.to_bus_number).issubset(set(buses.index)):
        raise ValueError('Unknown branch endpoint')
    if not set(gens.bus_number).issubset(set(buses.index)): raise ValueError('Unknown generator bus')
    if (branches.reactance_pu.abs()<1e-12).any() or (branches.rating_mw<=0).any():
        raise ValueError('Invalid reactance or branch rating')
    if (gens.min_output_mw>gens.max_output_mw).any(): raise ValueError('Invalid generator limits')
    if (gens.cost_quadratic < 0).any():
        raise ValueError('Negative quadratic coefficients: nonconvex dispatch not supported by validation')
    if base_mva<=0: raise ValueError('base_mva must be positive')
    B=list(buses.index);L=list(branches.index);G=list(gens.index)
    bi={b:i for i,b in enumerate(B)};li={l:i for i,l in enumerate(L)}
    fr=np.array([bi[int(branches.at[l,'from_bus_number'])] for l in L]);to=np.array([bi[int(branches.at[l,'to_bus_number'])] for l in L])
    tap=np.array([float(branches.at[l,'tap_ratio']) if float(branches.at[l,'tap_ratio'])>0 else 1.0 for l in L])
    beta=base_mva/(branches.loc[L,'reactance_pu'].to_numpy(dtype=float)*tap)
    components=_components(len(B),fr,to)
    slacks=[int(x) for x in buses.loc[buses.is_slack.astype(bool),'bus_number']]
    refs=[]
    for comp in components:
        choices=[bi[s] for s in slacks if bi[s] in comp]
        refs.append(choices[0] if choices else comp[0])
    reference=refs[0]
    # Sparse oriented incidence: rows = branches, columns = buses.
    inc=coo_matrix((np.r_[np.ones(len(L)),-np.ones(len(L))],
                    (np.r_[np.arange(len(L)),np.arange(len(L))],np.r_[fr,to])),shape=(len(L),len(B))).tocsr()
    gate_members,gate_limits=_flowgates(buses,branches,interfaces,members)
    # Prepare independent DC-PF system and PTDF matrix (for each connected component).
    lap=(inc.T@diags(beta)@inc).tocsc()
    nonref=np.array([i for i in range(len(B)) if i not in refs],dtype=int)
    lu=splu(lap[nonref,:][:,nonref].tocsc()) if len(nonref) else None
    def pf(injection):
        injection=np.asarray(injection,dtype=float)
        for comp in components:
            if abs(injection[comp].sum())>1e-4:
                raise ValueError(f'Unbalanced component: {injection[comp].sum():.6f} MW')
        angle=np.zeros(len(B))
        if lu is not None: angle[nonref]=lu.solve(injection[nonref])
        return angle,beta*(inc@angle)
    m=pyo.ConcreteModel();m.B=pyo.Set(initialize=B);m.L=pyo.Set(initialize=L);m.G=pyo.Set(initialize=G)
    m.K=pyo.Set(initialize=list(gate_members))
    m.pg=pyo.Var(m.G,bounds=lambda m,g:(float(gens.at[g,'min_output_mw']),float(gens.at[g,'max_output_mw'])))
    m.theta=pyo.Var(m.B,initialize=0.0);m.flow=pyo.Var(m.L,initialize=0.0)
    m.obj=pyo.Objective(expr=sum(float(gens.at[g,'cost_quadratic'])*m.pg[g]**2+
             float(gens.at[g,'cost_linear'])*m.pg[g]+float(gens.at[g,'cost_fixed']) for g in G))
    m.ref=pyo.ConstraintList()
    for r in refs: m.ref.add(m.theta[B[r]]==0)
    gen_at={b:[] for b in B}; out_at={b:[] for b in B};in_at={b:[] for b in B}
    for g in G: gen_at[int(gens.at[g,'bus_number'])].append(g)
    for l in L:
        out_at[int(branches.at[l,'from_bus_number'])].append(l)
        in_at[int(branches.at[l,'to_bus_number'])].append(l)
    m.balance=pyo.Constraint(m.B,rule=lambda m,b:
        sum(m.pg[g] for g in gen_at[b])-float(buses.at[b,'load_snapshot_mw'])==
        sum(m.flow[l] for l in out_at[b])-sum(m.flow[l] for l in in_at[b]))
    m.dc_flow=pyo.Constraint(m.L,rule=lambda m,l:
        m.flow[l]==float(beta[li[l]])*(m.theta[B[fr[li[l]]]]-m.theta[B[to[li[l]]]]))
    # Two one-sided inequalities give interpretable nonnegative scarcity magnitudes.
    m.line_upper=pyo.Constraint(m.L,rule=lambda m,l:m.flow[l]<=float(branches.at[l,'rating_mw']))
    m.line_lower=pyo.Constraint(m.L,rule=lambda m,l:-m.flow[l]<=float(branches.at[l,'rating_mw']))
    m.gate_upper=pyo.Constraint(m.K,rule=lambda m,k:
        sum(d*m.flow[l] for l,d in gate_members[k])<=gate_limits[k])
    m.gate_lower=pyo.Constraint(m.K,rule=lambda m,k:
        -sum(d*m.flow[l] for l,d in gate_members[k])<=gate_limits[k])
    m.dual=pyo.Suffix(direction=pyo.Suffix.IMPORT)
    kw={'executable':str(solver_path)} if solver_path else {}
    solver=pyo.SolverFactory(solver_name,**kw)
    if not solver.available(exception_flag=False): raise RuntimeError('Solver not available; provide solver_path')
    result=solver.solve(m,tee=tee)
    if result.solver.termination_condition not in (TerminationCondition.optimal,TerminationCondition.locallyOptimal):
        raise RuntimeError(f'Optimization failed: {result.solver.termination_condition}')
    value=pyo.value
    dispatch=gens[['bus_number','fuel']].copy() if 'fuel' in gens else gens[['bus_number']].copy()
    dispatch['dispatch_mw']=[value(m.pg[g]) for g in G]
    dispatch['min_mw']=gens.min_output_mw;dispatch['max_mw']=gens.max_output_mw
    lines=branches[['from_bus_number','to_bus_number','rating_mw']].copy()
    lines['flow_mw']=[value(m.flow[l]) for l in L]
    lines['loading_pct']=100*lines.flow_mw.abs()/lines.rating_mw
    # For g(x)<=0 in a minimization problem, Pyomo/IPOPT duals are <=0.
    # Thus scarcity magnitude = -dual, and relaxing a binding limit by 1 MW saves this amount.
    lines['upper_shadow_usd_per_mwh']=[max(0.,-float(m.dual.get(m.line_upper[l],0.))) for l in L]
    lines['lower_shadow_usd_per_mwh']=[max(0.,-float(m.dual.get(m.line_lower[l],0.))) for l in L]
    lines['net_shadow_usd_per_mwh']=lines.upper_shadow_usd_per_mwh-lines.lower_shadow_usd_per_mwh
    angles=pd.DataFrame({'bus_number':B,'angle_rad':[value(m.theta[b]) for b in B],
                         'balance_dual':[float(m.dual.get(m.balance[b],np.nan)) for b in B]})
    angles['lmp_usd_per_mwh']=-angles.balance_dual
    # Each disconnected component has its own energy price reference.
    ref_for={B[i]:B[r] for comp,r in zip(components,refs) for i in comp}
    angles['reference_bus']=angles.bus_number.map(ref_for)
    price_map=angles.set_index('bus_number').lmp_usd_per_mwh
    angles['energy_usd_per_mwh']=angles.reference_bus.map(price_map)
    angles['congestion_usd_per_mwh']=angles.lmp_usd_per_mwh-angles.energy_usd_per_mwh
    gate_rows=[]
    for k in gate_members:
        flow=sum(d*value(m.flow[l]) for l,d in gate_members[k])
        upper=max(0.,-float(m.dual.get(m.gate_upper[k],0.)))
        lower=max(0.,-float(m.dual.get(m.gate_lower[k],0.)))
        gate_rows.append(dict(interface_id=k,limit_mw=gate_limits[k],flow_mw=flow,
                              upper_shadow_usd_per_mwh=upper,lower_shadow_usd_per_mwh=lower,
                              net_shadow_usd_per_mwh=upper-lower,member_count=len(gate_members[k])))
    gates=pd.DataFrame(gate_rows,columns=['interface_id','limit_mw','flow_mw','upper_shadow_usd_per_mwh',
                                          'lower_shadow_usd_per_mwh','net_shadow_usd_per_mwh','member_count'])
    # PTDF-based price reconstruction, using one unit injection at bus i and withdrawal at its reference.
    # For each constrained element, contribution = - signed_shadow * PTDF(element, i).
    # Build sparse right-hand sides for all buses in batches to bound memory use.
    shadow=lines.net_shadow_usd_per_mwh.to_numpy()
    gate_shadow={int(r.interface_id):r.net_shadow_usd_per_mwh for r in gates.itertuples(index=False)}
    effective=shadow.copy()
    for k,entries in gate_members.items():
        for l,d in entries: effective[li[l]]+=gate_shadow[k]*d
    price_ptdf=np.zeros(len(B))
    if lu is not None:
        # Compute weighted PTDF via one adjoint solve, rather than a dense all-pairs matrix.
        rhs=np.asarray(inc.T@(beta*effective)).ravel()
        adj=np.zeros(len(B));adj[nonref]=lu.solve(rhs[nonref],trans='T')
        for comp,r in zip(components,refs):
            price_ptdf[comp]=float(price_map[B[r]])-(adj[comp]-adj[r])
    angles['lmp_ptdf_check_usd_per_mwh']=price_ptdf
    angles['lmp_ptdf_error_usd_per_mwh']=angles.lmp_usd_per_mwh-price_ptdf
    # Independently solve fixed-dispatch DC power flow.
    injection=-buses.loc[B,'load_snapshot_mw'].to_numpy(dtype=float)
    for g in G: injection[bi[int(gens.at[g,'bus_number'])]]+=value(m.pg[g])
    pf_angles,pf_flows=pf(injection)
    lines['independent_pf_flow_mw']=pf_flows
    lines['pf_error_mw']=lines.flow_mw-lines.independent_pf_flow_mw
    angles['independent_pf_angle_rad']=pf_angles
    max_pf=float(np.max(np.abs(lines.pf_error_mw))) if len(lines) else 0.
    max_lmp=float(np.max(np.abs(angles.lmp_ptdf_error_usd_per_mwh)))
    if verify and (max_pf>1e-3 or max_lmp>1e-2):
        raise AssertionError(f'Validation failed: max PF mismatch={max_pf:.4g} MW, '
                             f'max LMP/PTDF mismatch={max_lmp:.4g} $/MWh')
    cost=float(value(m.obj))
    if expected:
        for g,number in expected.get('dispatch',{}).items():
            assert abs(dispatch.at[g,'dispatch_mw']-number)<1e-3,(g,dispatch.at[g,'dispatch_mw'],number)
        for l,number in expected.get('flows',{}).items():
            assert abs(lines.at[l,'flow_mw']-number)<1e-3,(l,lines.at[l,'flow_mw'],number)
        for b,number in expected.get('prices',{}).items():
            assert abs(float(price_map[b])-number)<1e-2,(b,float(price_map[b]),number)
        assert abs(cost-expected['cost'])<1e-2,(cost,expected['cost'])
        assert abs(abs(lines.at[expected['shadow_line'],'net_shadow_usd_per_mwh'])-expected['shadow_abs'])<1e-2
    if output_dir:
        output_dir=Path(output_dir);output_dir.mkdir(parents=True,exist_ok=True)
        dispatch.to_csv(output_dir/'dcopf_dispatch.csv')
        lines.to_csv(output_dir/'dcopf_flows.csv')
        angles.to_csv(output_dir/'dcopf_buses.csv',index=False)
        gates.to_csv(output_dir/'dcopf_flowgates.csv',index=False)
        pd.DataFrame([{'objective_usd_per_hour':cost,'total_generation_mw':dispatch.dispatch_mw.sum(),
                       'max_pf_flow_error_mw':max_pf,'max_lmp_ptdf_error_usd_per_mwh':max_lmp,
                       'connected_components':len(components)}]).to_csv(output_dir/'dcopf_summary.csv',index=False)
    print(f'Optimal cost: ${cost:,.2f}/h (assuming hourly cost coefficients)')
    print(f'Generation: {dispatch.dispatch_mw.sum():,.3f} MW; components: {len(components)}')
    print(f'Independent PF max flow error: {max_pf:.3g} MW')
    print(f'PTDF price max error: {max_lmp:.3g} $/MWh')
    return {'dispatch':dispatch,'flows':lines,'buses':angles,'flowgates':gates,
            'objective':cost,'model':m,'max_pf_error_mw':max_pf,'max_lmp_error':max_lmp}


def solve(data_dir='.',base_mva=100,solver_name='ipopt',solver_path=None,tee=False,verify=True):
    folder=Path(data_dir)
    buses=_load(folder,'buses');branches=_load(folder,'branches');gens=_load(folder,'generators')
    interfaces=_load(folder,'interfaces',required=False)
    members=_load(folder,'flowgate_members',required=False)
    return run_model(buses,branches,gens,interfaces,members,base_mva,solver_name,
                     solver_path,folder,tee,verify)


def three_node_test(solver_name='ipopt',solver_path=None):
    buses=pd.DataFrame({'bus_number':[1,2,3],'is_slack':[True,False,False],
                        'load_snapshot_mw':[0.,0.,150.]})
    branches=pd.DataFrame({'branch_id':[13,12,23],'from_bus_number':[1,1,2],
        'to_bus_number':[3,2,3],'reactance_pu':[.1,.1,.1],
        'tap_ratio':[1.,1.,1.],'rating_mw':[80.,1e6,1e6],'in_service':[True]*3})
    gens=pd.DataFrame({'generator_id':[1,2],'bus_number':[1,2],'fuel':['test','test'],
        'in_service':[True,True],'min_output_mw':[0.,0.],'max_output_mw':[200.,200.],
        'cost_quadratic':[0.,0.],'cost_linear':[10.,30.],'cost_fixed':[0.,0.]})
    expected={'dispatch':{1:90,2:60},'flows':{13:80,12:10,23:70},
              'prices':{1:10,2:30,3:50},'cost':2700,'shadow_line':13,'shadow_abs':60}
    result=run_model(buses,branches,gens,base_mva=100,solver_name=solver_name,
                     solver_path=solver_path,expected=expected)
    print('PASS: three-node dispatch, flows, prices, shadow price, cost and independent PF')
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--data-dir',default='.')
    ap.add_argument('--base-mva',type=float,default=100.)
    ap.add_argument('--solver',default='ipopt')
    ap.add_argument('--solver-path')
    ap.add_argument('--test',action='store_true')
    ap.add_argument('--tee',action='store_true')
    args=ap.parse_args()
    if args.test:three_node_test(args.solver,args.solver_path)
    else:solve(args.data_dir,args.base_mva,args.solver,args.solver_path,args.tee)
