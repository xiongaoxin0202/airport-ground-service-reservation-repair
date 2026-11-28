"""Diagnostic development runs only, never a heldout superiority experiment."""
from pathlib import Path
import argparse
import copy
import gzip
import hashlib
import json
import math
import time

from adaptive_engine import BASE_SYSTEM, CompletionRepairSimulator
from safe_apron.engine import Simulator
from body_audit import validate_result

HERE = Path(__file__).resolve().parent


def resource_audit(result):
    issues=[]
    for field in ('vehicle_id','crew_id'):
        owners={a[field] for a in result['assignments']}
        for owner in owners:
            trips=sorted((a for a in result['assignments'] if a[field]==owner),
                         key=lambda a:a['dispatch_time'])
            for a,b in zip(trips,trips[1:]):
                if b['dispatch_time'] < a['completion_time']-1e-7:
                    issues.append(dict(kind=field,owner=owner,a=a['id'],b=b['id']))
    for t in result['tasks']:
        state=result['final_state']['tasks'][t['id']]
        if state['status'] not in ('assigned','completed'):
            continue
        a=next(a for a in result['assignments'] if a['task_id']==t['id'])
        for predecessor in t['predecessors']:
            p=result['final_state']['tasks'][predecessor]
            if p['status']!='completed' or p['completion']>a['dispatch_time']+1e-7:
                issues.append(dict(kind='precedence',task=t['id'],predecessor=predecessor))
    return dict(passed=not issues,issues=issues)


def distance(result):
    total=0.;h=result['config']['horizon_seconds']
    for record in result['physical_trajectories']:
        if record['kind']!='vehicle':continue
        for a,b in zip(record['keyframes'],record['keyframes'][1:]):
            if b['t']<=a['t'] or a['t']>=h:continue
            fraction=max(0.,min(1.,(h-a['t'])/(b['t']-a['t'])))
            total+=math.hypot(b['x']-a['x'],b['z']-a['z'])*fraction
    return total


def run(seed=1700001, cells=1):
    out=HERE/'development'/f'seed_{seed}'
    if out.exists():
        raise RuntimeError('Keep existing diagnostic outputs; choose a new seed')
    out.mkdir(parents=True)
    files=[BASE_SYSTEM/'model/safe_apron/engine.py',BASE_SYSTEM/'model/safe_apron/planner.py',
           BASE_SYSTEM/'model/safe_apron/geometry.py',BASE_SYSTEM/'model/body_audit.py']
    before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    adaptive_hash=hashlib.sha256((HERE/'adaptive_engine.py').read_bytes()).hexdigest()
    (out/'adaptive_engine_snapshot.py').write_bytes((HERE/'adaptive_engine.py').read_bytes())
    base=dict(seed=seed,layout='zbtj_geo',scale='S',n_flights=8,n_stands=4,
        arrival_window_seconds=900,horizon_seconds=21600,visibility_speed_factor=1.,
        service_duration_scale=1.,physical_fleet_per_category=1,body_clearance_m=.75,
        candidate_vehicle_limit=2,aircraft_types=['A319','A320','A321','E195'],
        operating_region='remote',policy_physical_forecast=False,policy_spatial_cell_m=20.,
        hash_each_event=False)
    rows=[];pairs=[]
    for fleet,condition in [(1,'nominal'),(2,'nominal'),(1,'stress'),(2,'stress')][:cells]:
        config=dict(base,physical_fleet_per_category=fleet,
                    arrival_window_seconds=900 if condition=='nominal' else 450,
                    visibility_speed_factor=1. if condition=='nominal' else .65)
        cases={}
        for method,cls in [('FIXED_FIFO',Simulator),('REPAIR_FIFO',CompletionRepairSimulator)]:
            start=time.perf_counter()
            result=cls(copy.deepcopy(config),'FIFO',1).run()
            result['development_code_provenance']=dict(
                adaptive_sha256=adaptive_hash,frozen_source_hashes=before)
            result['physical_audit']=validate_result(result)
            result['resource_reconstruction']=resource_audit(result)
            name=f'{fleet}_{condition}_{method}.json.gz'
            with gzip.open(out/name,'wt',encoding='utf8') as stream:
                json.dump(result,stream,ensure_ascii=False,separators=(',',':'))
            row=dict(method=method,seed=seed,fleet=fleet,condition=condition,
                delay_min=result['diagnostics']['objective_delay_min'],
                completed=result['diagnostics']['completed_flights'],
                tasks=result['diagnostics']['completed_tasks'],
                physical_audit=result['physical_audit']['passed'],
                resource_audit=result['resource_reconstruction']['passed'],
                engine_seconds=result['runtime_seconds'],
                elapsed_seconds=time.perf_counter()-start,distance_m=distance(result),
                repairs=result.get('adaptive_reservation_audit',{}).get('accepted_repairs',0),
                reclaimed_vehicle_seconds=result.get('adaptive_reservation_audit',{}).get('reclaimed_vehicle_seconds',0),
                raw=name,sha256=hashlib.sha256((out/name).read_bytes()).hexdigest())
            cases[method]=result;rows.append(row);print(json.dumps(row),flush=True)
            if not row['physical_audit'] or not row['resource_audit']:
                raise AssertionError('Unsafe result retained; stop development')
        exogenous=['flights','tasks','vehicles','crews','network','physical_obstacles']
        same=all(cases['FIXED_FIFO'][k]==cases['REPAIR_FIFO'][k] for k in exogenous)
        pairs.append(dict(seed=seed,fleet=fleet,condition=condition,
                          identical_exogenous_entities=same))
        if not same:raise AssertionError('Exogenous input mismatch')
    report=dict(scope='Development diagnostic only; all results retained; not a heldout claim',
                rows=rows,pairs=pairs,
                unchanged_frozen_sources=all(hashlib.sha256(p.read_bytes()).hexdigest()==before[p.name] for p in files),
                source_hashes=before)
    report['adaptive_sha256']=adaptive_hash
    (out/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=int,default=1700001)
    parser.add_argument('--cells',type=int,choices=range(1,5),default=1)
    args=parser.parse_args()
    run(args.seed,args.cells)
