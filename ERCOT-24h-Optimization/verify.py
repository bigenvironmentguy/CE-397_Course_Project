"""Re-run both 24-hour cases and compare peak-hour benchmarks and daily costs."""
import argparse
import numpy as np
from optimizer import solve_24h

def verify(solver_path=None):
 for name,kwargs,expected in [('normal',{},[1188611.860,18.443,18.420,8.206,21.696,24185170]),('n1',{'generator_outages':[379]},[1202586.131,18.618,18.610,15.217,19.698,24486200])]:
  r=solve_24h(solver_path=solver_path,scenario=name,output_dir='verify_'+name,**kwargs)
  h=r['hourly'].query('hour==17').iloc[0]; b=r['buses'].query('hour==17').lmp_usd_per_mwh
  actual=[h.production_cost_usd,h.load_weighted_lmp_usd_per_mwh,b.median(),b.min(),b.max(),r['summary'].daily_cost_usd.iloc[0]]
  for label,x,y,tol in zip(['peak hourly cost','weighted LMP','median LMP','min LMP','max LMP','daily cost'],actual,expected,[.01,.001,.001,.001,.001,20]):
   print(name,label,x,y,'PASS' if abs(x-y)<=tol else 'FAIL'); assert abs(x-y)<=tol,(name,label,x,y)
  g=r['dispatch'].query('generator_id==379'); assert np.allclose(g.p_mw,0 if name=='n1' else 1354.3,atol=.001)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--solver-path');verify(p.parse_args().solver_path)
