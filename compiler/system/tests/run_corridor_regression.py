"""Retain a real graph-disjoint moving-point failure and corrected case."""
from pathlib import Path
import sys,json,gzip,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from runtime import get_engine,policy
from model.apron_sim.scenario import FLEET_S
from model.apron_sim.independent_validation import validate_run

def main():
    folder=ROOT.parent/'reports/corridor_regression';folder.mkdir(parents=True,exist_ok=True);report=[]
    for enabled in (False,True):
        config=dict(seed=950002,scale='M',layout='tsn',n_flights=48,n_stands=40,
          horizon_seconds=21600,arrival_window_seconds=1800,candidate_vehicle_limit=1,
          hash_each_event=False,fleet={k:2*v for k,v in FLEET_S.items()},tsn_spatial_guard=enabled)
        module=get_engine();engine=module.Simulator(config,policy('CRED_ROBUST'),1,True)
        started=time.perf_counter();result=engine.run();result['runtime_seconds']=time.perf_counter()-started
        audit=validate_run(result,geometry=True)
        label='guarded' if enabled else 'negative_control_graph_edges_only'
        with gzip.open(folder/(label+'.json.gz'),'wt',encoding='utf-8') as file:
            json.dump(dict(result=result,audit=audit,role=label),file,ensure_ascii=False,separators=(',',':'))
        report.append(dict(case=label,spatial_guard=enabled,passed=audit['passed'],issue_counts=audit['issue_counts'],
          complete_flights=result['diagnostics']['completed_flights'],minimum_moving_point_separation=audit['minimum_moving_point_separation_m']))
    if report[0]['passed'] or not report[1]['passed']:raise RuntimeError('Expected regression behavior not observed')
    output=dict(regression_passed=True,cases=report,scope='TSN schematic moving-point corridor correction; generic main experiment and physical-body validity claims unchanged.')
    (ROOT.parent/'reports/corridor_regression.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    print(json.dumps(output,indent=2))

if __name__=='__main__':main()
