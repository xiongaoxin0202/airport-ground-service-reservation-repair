"""Real ZBTJ OSM anchors with explicitly inferred service access and A320 fleet.

This is a metric georeferenced research model, not a surveyed digital twin.
No aircraft taxiway is used as a service road. Frozen M7 experiments are separate.
"""
from __future__ import annotations
import copy,json,math
from functools import lru_cache
from pathlib import Path
from apron_sim.scenario import make_scenario as base_scenario,TASK_SPECS
from apron_sim.geometry import RoadNetwork

ROOT=Path(__file__).resolve().parents[1]

@lru_cache(maxsize=1)
def _source():
    return json.loads((ROOT/'configs/zbtj_operating_network.json').read_text(encoding='utf8'))

def operating_stands(n_stands):
    stands=_source()['stands']
    if type(n_stands)is not int or not 1<=n_stands<=len(stands):
        raise ValueError(f'ZBTJ georeferenced case supports1..{len(stands)} mapped research stand anchors')
    return copy.deepcopy(stands[:n_stands])

def build_geo_network(n_stands,clearance=8.):
    if clearance!=8.:raise ValueError('ZBTJ frozen spatial corridor graph requires node_clearance_m=8')
    data=copy.deepcopy(_source()['network'])
    selected={s['id'] for s in operating_stands(n_stands)}
    data['stand_nodes']={k:v for k,v in data['stand_nodes'].items() if k in selected}
    return RoadNetwork(**data)

def make_scenario(config):
    if config.get('layout')!='zbtj_geo':return base_scenario(config)
    result=base_scenario(dict(config,layout='linear'))
    selected=operating_stands(result['config']['n_stands'])
    mapping={f'ST{i:03d}':s['id'] for i,s in enumerate(selected)}
    specs={s[0]:s for s in TASK_SPECS}
    for f in result['flights']:
        f.update(stand_id=mapping[f['stand_id']],aircraft_class='narrow',aircraft_type='A320',passenger_count=150)
    for t in result['tasks']:
        t['stand_id']=mapping[t['stand_id']];name=t['task_type']
        nominal=math.ceil(specs[name][2]*result['config']['service_duration_scale'])
        if name in ['board','deboard']:
            rate=result['config']['boarding_passengers_per_minute' if name=='board' else 'deboarding_passengers_per_minute']
            nominal=math.ceil(150*60/rate*result['config']['service_duration_scale'])
        nominal=max(20,nominal);bound=math.ceil(nominal*result['config']['service_bound_multiplier'])
        fraction=t['base_duration']/t['predicted_duration'];actual=max(20,min(bound,math.ceil(nominal*fraction)))
        t.update(predicted_duration=nominal,base_duration=actual,duration=actual+t['repair_seconds'],reservation_duration=bound+(600 if result['config']['failure_rate']>0 else 0))
    tasks={t['id']:t for t in result['tasks']};children={tid:[] for tid in tasks}
    for t in tasks.values():
        for p in t['predecessors']:children[p].append(t['id'])
    memo={}
    def critical(tid):
        if tid not in memo:memo[tid]=tasks[tid]['predicted_duration']+max([critical(c) for c in children[tid]] or [0])
        return memo[tid]
    for t in tasks.values():t['critical_remaining']=critical(t['id'])
    result['network']=build_geo_network(result['config']['n_stands'],result['config']['node_clearance_m'])
    result['config'].update(layout='zbtj_geo',geo_stands={s['id']:s for s in selected},
        geometry_provenance='OSM WGS84 mapped ZBTJ gate/parking anchors and service-road centreline geometry; added service-bay connectors and adopted depot are explicit engineering assumptions; no surveyed-airport validation.',
        geo_projection=_source()['metadata']['projection_origin'],geo_model_metadata=_source()['metadata'],
        geo_aircraft_scope='Reference A320/150-passenger fleet. Gate anchor interpreted as nose; heading estimated from nearest parking-position line and terminal. Not surveyed stop-line or aircraft-footprint validation.',
        geo_corridor_guard='Pairwise exact segment-distance resources for graph-disjoint service corridors under8m separation.')
    return result
