"""Run one example at a time: python examples.py normal --solver-path PATH"""
import argparse
import numpy as np
from optimizer import solve_24h
SCENARIOS={
 'normal':{},
 'n1':dict(generator_outages=[379]),
 'high_demand':dict(demand_multiplier=1.10),
 'line_outage':dict(branch_outages=[611]),
 'combined':dict(generator_outages=[379],branch_outages=[611],demand_multiplier=1.05),
 'temporary_outage':dict(changes=[dict(kind='generator_status',id=379,value=False,hours=list(range(12,19)))]),
 'line_upgrade':dict(changes=[dict(kind='rating',id=611,value=250)]),
 'low_wind':dict(wind_availability=np.full(24,.8)),
 'local_load':dict(changes=[dict(kind='bus_load',id=7099,value=100,hours=[17])]),
 'capacity':dict(changes=[dict(kind='pmax',id=379,value=1354.3)]),
}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('scenario',choices=SCENARIOS);p.add_argument('--solver-path');p.add_argument('--source',default='Optimization.zip');p.add_argument('--output-dir');a=p.parse_args()
 solve_24h(source=a.source,scenario=a.scenario,output_dir=a.output_dir or 'results_'+a.scenario,solver_path=a.solver_path,**SCENARIOS[a.scenario])
