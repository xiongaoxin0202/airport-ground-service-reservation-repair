"""Small matched TSN candidate-thread experiment; descriptive timing only."""
from pathlib import Path
import sys,json,gzip,hashlib,time,platform
import numpy as np
import traceback
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from runtime import run
from model.apron_sim.scenario import FLEET_S

def sig(r):
    x={k:r[k] for k in ['events','assignments','initial_state','final_state','reservations','tasks','flights','vehicles','crews','network']}
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def main():
    folder=ROOT.parent/'reports/parallel_timing';folder.mkdir(parents=True,exist_ok=True)
    protocol=dict(version=1,scope='Descriptive paired TSN timing after the main scientific test; not a confirmatory policy-quality contrast.',
      policy='CRED_ROBUST',seeds=[950001,950002,950003],cases={'S':{'flights':24,'stands':20,'fleet_multiple':1},'M':{'flights':48,'stands':40,'fleet_multiple':2}},
      workers=[1,2,4],repeats=2,ordering='Rotate worker order by case and repeat; one untimed small warmup.',
      timing='Engine run loop and live-hook adapter; separate wall time includes independent audit. Same trace settings and workload.',
      inference='Three independent seed bundles, two scales each; report descriptive medians/ranges, no timing confidence claim.',
      geometry='Reference A320 TSN schematic screened stands, engineering service roads.')
    proto_path=folder/'protocol.json'
    if proto_path.exists():
        if json.loads(proto_path.read_text())!=protocol:raise ValueError('Protocol changed')
    else:proto_path.write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    run(dict(seed=950000,scale='S',layout='tsn',n_flights=4,n_stands=6,horizon_seconds=12000,hash_each_event=False),workers=1)
    records=[];case_index=0
    for scale,c in protocol['cases'].items():
      for seed in protocol['seeds']:
       reference=None
       for repeat in range(2):
        order=protocol['workers'][((case_index+repeat)%3):]+protocol['workers'][:((case_index+repeat)%3)]
        for workers in order:
            config=dict(seed=seed,scale=scale,layout='tsn',n_flights=c['flights'],n_stands=c['stands'],
               horizon_seconds=21600,arrival_window_seconds=1200 if scale=='S' else 1800,
               candidate_vehicle_limit=1,hash_each_event=False,fleet={k:c['fleet_multiple']*v for k,v in FLEET_S.items()})
            t=time.perf_counter()
            try:result=run(config,workers=workers)
            except Exception as error:
                (folder/'failure.json').write_text(json.dumps(dict(config=config,workers=workers,
                    error=str(error),traceback=traceback.format_exc(),completed_records=records),indent=2),encoding='utf-8')
                raise
            wall=time.perf_counter()-t
            identity=sig(result)
            if reference is None:reference=identity
            if identity!=reference:raise RuntimeError('Parallel semantic mismatch')
            name=f'{scale}_{seed}_r{repeat}_w{workers}.json.gz'
            with gzip.open(folder/name,'wt',encoding='utf-8',compresslevel=3) as f:json.dump(result,f,ensure_ascii=False,separators=(',',':'))
            records.append(dict(scale=scale,seed=seed,repeat=repeat,workers=workers,engine_seconds=result['runtime_seconds'],wall_seconds=wall,
               audit_passed=result['independent_audit']['passed'],control_audit_passed=result['control_audit']['passed'],
               semantic_sha256=identity,completed=result['diagnostics']['completed_flights'],trace=name))
            print('TSN parallel',len(records),'/36',scale,seed,'w',workers,flush=True)
       case_index+=1
    summary=[]
    for workers in [1,2,4]:
        ratios=[];times=[]
        for scale in protocol['cases']:
          for seed in protocol['seeds']:
            rr=[r for r in records if r['scale']==scale and r['seed']==seed]
            a=np.mean([r['engine_seconds'] for r in rr if r['workers']==1])
            b=np.mean([r['engine_seconds'] for r in rr if r['workers']==workers]);times.append(b);ratios.append(a/b)
        summary.append(dict(workers=workers,median_engine_seconds=float(np.median(times)),
            median_paired_speedup=float(np.median(ratios)),speedup_range=[min(ratios),max(ratios)],six_cases=6))
    report=dict(passed=True,protocol=protocol,actual_runs=len(records),semantic_cases=6,repeats=2,
       all_audits_passed=all(r['audit_passed'] and r['control_audit_passed'] for r in records),summary=summary,records=records,
       host=platform.platform(),python=platform.python_version())
    (ROOT.parent/'reports/parallel_timing.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('records','protocol')},indent=2))

if __name__=='__main__':main()
