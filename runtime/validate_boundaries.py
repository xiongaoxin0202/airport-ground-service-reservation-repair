"""Safety boundaries: blocked gaps, fallback and no-slack semantic identity."""
from pathlib import Path
import copy
import hashlib
import json

from adaptive_engine import CompletionRepairSimulator
from safe_apron.engine import Simulator
from safe_apron.planner import BodyPlanner
from safe_apron.geometry import SpatialIndex
from body_audit import validate_result
from run_development import resource_audit

HERE=Path(__file__).resolve().parent


def fixture(block_end=50.,old_start=100.):
    engine=CompletionRepairSimulator.__new__(CompletionRepairSimulator)
    hold=dict(start=0.,end=old_start,a=(0.,0.),b=(0.,0.),yaw0=0.,yaw1=0.,
              status='serving_or_reserved_hold',motion='hold',
              polygon=[(-1.,-1.),(1.,-1.),(1.,1.),(-1.,1.)])
    suffix=dict(start=old_start,end=old_start+10.,a=(0.,0.),b=(0.,20.),yaw0=0.,yaw1=0.,
                status='retreat',motion='linear',
                polygon=[(-1.,-1.),(1.,-1.),(1.,21.),(-1.,21.)])
    engine.now=10.;engine.assignments=[];engine.repair_attempts=0;engine.repair_records=[]
    engine.events=[];engine.counter=1
    resource=dict(resource_id='stand:S:zone',start=0.,end=old_start+10.)
    assignment=dict(id='A',task_id='T',vehicle_id='V',crew_id='C',
        completion_time=old_start+10.,planned_service_end=old_start,
        reservation_duration=old_start,service_start=0.,reservations=[resource],
        route_segments=[dict(start=old_start,end=old_start+10.,x0=0.,y0=0.,x1=0.,y1=20.,status='retreat',yaw=0.)])
    engine.assignments=[assignment]
    engine._accepted_templates={'A':({'primitives':[hold,suffix]},0.)}
    engine.planner=BodyPlanner.__new__(BodyPlanner);engine.planner.dynamic=SpatialIndex()
    for p in (hold,suffix):
        engine.planner.dynamic.add(dict(polygon=p['polygon'],start=p['start'],
                                       end=p['end'],owner='V',assignment_id='A'))
    engine.planner.dynamic.add(dict(polygon=[(-1.,9.),(1.,9.),(1.,11.),(-1.,11.)],
                                   start=10.,end=block_end,owner='BLOCK',assignment_id='B'))
    engine.trajectories={'V':[dict(t=t,x=0.,z=z,yaw=0.,status=s,assignment_id='A')
                            for t,z,s in [(0.,0.,'serving_or_reserved_hold'),
                              (10.,0.,'reserved_dock_hold'),(old_start,0.,'retreat'),
                              (old_start+10.,20.,'parked')]]}
    engine.queue=[(old_start+10.,1,'A',1,'returned')]
    engine.vehicle_free={'V':old_start+10.};engine.crew_free={'C':old_start+10.}
    engine.reservations=[dict(resource,assignment_id='A')]
    engine.zones={('S','zone'):[resource]}
    return engine


def synthetic_audit(engine,block_end):
    result=dict(config={'horizon_seconds':200.,'strict_apron_surface':False},
        physical_obstacles=[],physical_trajectories=[
          dict(entity_id='V',kind='vehicle',vehicle_type='test_fixture',
               dimensions=dict(length=2.,width=2.,height=1.),
               keyframes=engine.trajectories['V']),
          dict(entity_id='BLOCK',kind='aircraft',aircraft_type='test_fixture',
               dimensions=dict(length=2.,width=2.,height=1.),active_from=10.,
               active_until=block_end,keyframes=[dict(t=0.,x=0.,z=10.,yaw=0.,status='fixture')])])
    return validate_result(result)


def main():
    path=HERE/'boundary_validation.json'
    if path.exists():raise RuntimeError('Keep existing report; review before replacing')
    checks={}
    delayed=fixture()
    delayed._repair_suffix('A')
    record=delayed.repair_records[0]
    checks['waits past a conflicting accepted body interval']=record['repaired_suffix_start']==51.
    checks['repaired return and resources are synchronized']=delayed.assignments[0]['completion_time']==61. and delayed.vehicle_free['V']==61. and delayed.crew_free['C']==61. and delayed.reservations[0]['end']==61. and delayed.zones[('S','zone')][0]['end']==61.
    checks['only replacement return event remains']=len(delayed.queue)==1 and delayed.queue[0][0]==61.
    delayed_audit=synthetic_audit(delayed,50.)
    checks['independent continuous body audit accepts delayed repair']=delayed_audit['passed']
    unchanged=fixture(block_end=100.,old_start=101.)
    old=copy.deepcopy((unchanged.assignments,unchanged.trajectories,unchanged.queue,unchanged.planner.dynamic.items))
    unchanged._repair_suffix('A')
    checks['no earlier feasible gap preserves original commitment']=not unchanged.repair_records and old==(unchanged.assignments,unchanged.trajectories,unchanged.queue,unchanged.planner.dynamic.items)

    config=dict(seed=1700003,layout='zbtj_geo',n_flights=4,n_stands=4,
        arrival_window_seconds=900,horizon_seconds=21600,visibility_speed_factor=1.,
        service_duration_scale=1.,physical_fleet_per_category=1,body_clearance_m=.75,
        candidate_vehicle_limit=2,aircraft_types=['A319','A320','A321','E195'],
        operating_region='remote',policy_physical_forecast=False)
    base=Simulator(copy.deepcopy(config),'FIFO',1)
    adaptive=CompletionRepairSimulator(copy.deepcopy(config),'FIFO',1)
    for sim in (base,adaptive):
        for t in sim.tasks.values():
            # A declared test intervention makes every service use its complete
            # public bound, so there is no reclaimable post-service hold.
            t['duration']=t['reservation_duration'];t['base_duration']=t['duration']
    a,b=base.run(),adaptive.run()
    checks['zero-slack durations produce zero repairs']=not b['adaptive_reservation_audit']['records']
    for key in ('events','assignments','final_state','physical_trajectories','reservations'):
        checks['zero-slack full identity '+key]=a[key]==b[key]
    audits={'fixed':validate_result(a),'repair':validate_result(b)}
    checks['zero-slack independent physical audits pass']=all(v['passed'] for v in audits.values())
    checks['zero-slack independent resource reconstructions pass']=resource_audit(a)['passed'] and resource_audit(b)['passed']
    report=dict(passed=all(checks.values()),checks=checks,
        scope='Two explicitly synthetic calendar boundary fixtures and a four-flight no-slack airport intervention; not additional algorithm-effect replicates',
        algorithm_sha256=hashlib.sha256((HERE/'adaptive_engine.py').read_bytes()).hexdigest(),
        delayed_fixture_record=record,delayed_fixture_audit=delayed_audit,
        no_slack_seed=1700003,no_slack_audits=audits)
    path.write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({'passed':report['passed'],'checks':checks}),flush=True)


if __name__=='__main__':main()
