"""Scenario runner using the previously validated sequential IPOPT formulation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import numpy as np
import pandas as pd
from engine import _read, DEFAULT_PROFILE, solve_24h_ipopt

# Each change is a dictionary: kind, id (where applicable), value, optional hours (1-based).
FIELDS = {'generator_status':('generators','generator_id','in_service'),
          'branch_status':('branches','branch_id','in_service'),
          'pmin':('generators','generator_id','minimum_real_power_mw'),
          'pmax':('generators','generator_id','maximum_real_power_mw'),
          'rating':('branches','branch_id','continuous_rating_mva'),
          'bus_load':('buses','bus_number','real_load_mw'),
          'c2':('generators','generator_id','cost_quadratic'),
          'c1':('generators','generator_id','cost_linear'),
          'c0':('generators','generator_id','cost_fixed')}

def solve_24h(source='Optimization.zip', output_dir='results_normal', scenario='normal',
              profile=None, demand_multiplier=1., generator_outages=(), branch_outages=(),
              changes=(), wind_availability=None, solar_availability=None,
              solver_path=None, renewable_zero_min=True, verbose=False, **solver_options):
    profile=np.asarray(DEFAULT_PROFILE if profile is None else profile,float)
    if profile.shape!=(24,) or not np.isfinite(profile).all() or (profile<=0).any():
        raise ValueError('Expected 24 positive finite load multipliers')
    if not np.isfinite(demand_multiplier) or demand_multiplier<=0: raise ValueError('Invalid demand multiplier')
    def availability(v):
        a=np.ones(24) if v is None else np.asarray(v,float)
        if a.shape!=(24,) or not np.isfinite(a).all() or (a<0).any() or (a>1).any(): raise ValueError('Availability must be 24 values in [0,1]')
        return a
    wind,solar=availability(wind_availability),availability(solar_availability)
    original={k:_read(source,k) for k in ('buses','branches','generators')}
    edits=[dict(kind='generator_status',id=i,value=False) for i in generator_outages]+[dict(kind='branch_status',id=i,value=False) for i in branch_outages]+list(changes)
    for e in edits:
        table,key,col=FIELDS[e['kind']]
        if original[table][key].eq(e['id']).sum()!=1: raise ValueError(f'Unknown or duplicate ID: {e}')
        if not set(e.get('hours',range(1,25))).issubset(range(1,25)): raise ValueError(f'Invalid hours: {e}')
        if col=='in_service':
            if not isinstance(e['value'],(bool,np.bool_)): raise ValueError('Status must be True or False')
        elif not np.isfinite(float(e['value'])): raise ValueError('Nonfinite edit')
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
    if (out/'summary.csv').exists(): raise FileExistsError('Use a fresh output directory to avoid stale results')
    tables={k:[] for k in ('hourly','dispatch','buses','branches')}; summaries=[]
    previous=None
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        for t in range(24):
            data={k:v.copy() for k,v in original.items()}
            g=data['generators']; b=data['buses']; l=data['branches']
            if renewable_zero_min: g.loc[g.fuel.str.lower().isin(['wind','solar']),'minimum_real_power_mw']=0.
            b['real_load_mw']*=profile[t]*demand_multiplier
            for e in edits:
                if t+1 not in e.get('hours',range(1,25)): continue
                table,key,col=FIELDS[e['kind']]; df=data[table]; df.loc[df[key].eq(e['id']),col]=e['value']
            if previous is not None: g['real_power_output_mw']=g.generator_id.map(previous).fillna(0.)
            for k,v in data.items(): v.to_csv(root/f'{k}.csv',index=False)
            try:
                r=solve_24h_ipopt(source=root,output_dir=root/'hour',profile=[1.],wind_availability=[wind[t]],solar_availability=[solar[t]],solver_path=solver_path,renewable_zero_min=False,verbose=verbose,**solver_options)
            except Exception as exc:
                raise RuntimeError(f'Scenario {scenario}, hour {t+1}: {exc}') from exc
            previous=r['dispatch'].set_index('generator_id').p_mw
            # Keep all original IDs, including offline units and lines, for clean comparisons.
            d=g[['generator_id','bus_number','fuel','in_service']].merge(r['dispatch'].drop(columns=['bus_number','fuel','hour']),on='generator_id',how='left',validate='one_to_one')
            d=d.fillna(0); d['online']=d.in_service.astype(int); d['hour']=t+1
            f=l[['branch_id','from_bus_number','to_bus_number','in_service','continuous_rating_mva']].merge(r['branches'].drop(columns=['hour','from_bus_number','to_bus_number','rate_a_mw_approx']),on='branch_id',how='left',validate='one_to_one')
            f['flow_mw']=f.flow_mw.fillna(0); f['rate_a_mw_approx']=f.continuous_rating_mva; f['hour']=t+1
            r['dispatch']=d; r['branches']=f
            for k in tables:
                frame=r[k].copy(); frame['hour']=t+1; tables[k].append(frame)
            summaries.append(r['summary'].iloc[0]); print(f'Completed scenario hour {t+1:02d}',flush=True)
    result={k:pd.concat(v,ignore_index=True) for k,v in tables.items()}; h=result['hourly']; ss=pd.DataFrame(summaries)
    h['load_multiplier']=profile*demand_multiplier
    summary=dict(scenario=scenario,daily_cost_usd=h.production_cost_usd.sum(),average_hourly_cost_usd=h.production_cost_usd.mean(),daily_energy_mwh=h.total_load_mw.sum(),peak_load_mw=h.total_load_mw.max(),min_online=int(h.online_generators.min()),max_online=int(h.online_generators.max()),hours_solved=24,ipopt_status='optimal')
    for k in ['max_nodal_balance_error_mw','max_branch_overload_mw','max_generator_limit_violation_mw']: summary[k]=ss[k].max()
    result['summary']=pd.DataFrame([summary])
    for k,name in {'hourly':'hourly_summary','dispatch':'dispatch_24h','buses':'bus_lmps_24h','branches':'branch_flows_24h','summary':'summary'}.items(): result[k].to_csv(out/f'{name}.csv',index=False)
    (out/'scenario.json').write_text(json.dumps(dict(scenario=scenario,profile=profile.tolist(),demand_multiplier=demand_multiplier,changes=edits,wind_availability=wind.tolist(),solar_availability=solar.tolist(),renewable_zero_min=renewable_zero_min),indent=2))
    return result
