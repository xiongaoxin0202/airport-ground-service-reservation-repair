"""User-source TSN stand geometry plus an explicitly engineered service graph.

Coordinates are schematic model metres, not surveyed airport GIS. All routes
are axis-aligned and intersections are split into graph junctions.
"""
from __future__ import annotations
import json,math
from pathlib import Path
from apron_sim.scenario import make_scenario as base_scenario,TASK_SPECS
from apron_sim.geometry import RoadNetwork,edge_id

ROOT=Path(__file__).resolve().parents[1]
EXCLUDED_SOURCE_INDICES={0,1,7,8,21,24,25,28}

def operating_stands(n_stands):
    source=json.loads((ROOT/'configs'/'tsn_stands.json').read_text(encoding='utf-8'))['stands']
    usable=[s for s in source if s['source_index'] not in EXCLUDED_SOURCE_INDICES]
    if not 1<=n_stands<=len(usable):raise ValueError('TSN study supports1..47 screened schematic stands')
    return usable[:n_stands]

def build_tsn_network(n_stands,clearance=8.,spatial_guard=True):
    stands=operating_stands(n_stands)
    segments=[]; bays={}
    def line(x0,z0,x1,z1):
        if (x0,z0)!=(x1,z1):segments.append(((float(x0),float(z0)),(float(x1),float(z1))))
    # Exterior service links follow the source model's perimeter-road concept.
    line(400,-620,2000,-620);line(2000,-620,2000,1040)
    line(400,1040,2000,1040);line(400,-620,400,1040)
    line(400,-350,2000,-350);line(400,620,2000,620)
    for s in stands:
        x,z=s['nose_x_m']+20.,s['z_m']+14.
        bays[s['id']]=(x,z)
        zone=s['zone']
        if zone in ('T2main','T1main','WEST','cargo','remote','airbus'):
            rx={'T2main':1290,'T1main':805,'WEST':505,'cargo':1240,'remote':1890,'airbus':640}[zone]
            line(x,z,rx,z)
            if zone=='cargo':line(rx,620,rx,1040)
            elif zone=='remote':line(rx,-520,rx,520);line(rx,-520,2000,-520)
            elif zone=='airbus':line(rx,550,rx,780);line(rx,620,400,620)
            elif zone=='WEST':line(rx,-100,rx,620);line(rx,620,400,620)
            else:line(rx,-350,rx,350);line(rx,-350,2000,-350)
        else:
            rz=-310 if zone.endswith('N') else 310
            line(x,z,x,rz);line(x,rz,2000,rz)
            line(2000,rz,2000,-350)
    points=set(p for seg in segments for p in seg)
    # Planarize crossings. Collinear endpoints are included when each segment
    # is split, so overlapping service links cannot conceal road intersections.
    for a,b in segments:
        for c,d in segments:
            if a[0]==b[0] and c[1]==d[1]:
                p=(a[0],c[1])
                if min(a[1],b[1])<=p[1]<=max(a[1],b[1]) and min(c[0],d[0])<=p[0]<=max(c[0],d[0]):points.add(p)
    names={p:f'tsn_n{i:04d}' for i,p in enumerate(sorted(points))}
    names[(2000.,-620.)]='depot'
    for sid,p in bays.items():names[p]='bay_'+sid
    nodes={name:dict(x=p[0],y=p[1]) for p,name in names.items()};adj={k:[] for k in nodes};edges={}
    for a,b in segments:
        aligned=sorted(p for p in points if (a[0]==b[0]==p[0] and min(a[1],b[1])<=p[1]<=max(a[1],b[1]))
                       or (a[1]==b[1]==p[1] and min(a[0],b[0])<=p[0]<=max(a[0],b[0])))
        for p,q in zip(aligned,aligned[1:]):
            u,v=names[p],names[q];key=edge_id(u,v)
            if key not in edges:
                edges[key]=dict(a=u,b=v,length_m=math.dist(p,q),capacity=1)
                adj[u].append(v);adj[v].append(u)
    # Graph-disjoint corridors can nevertheless be closer than the modeled
    # point clearance. Pairwise corridor resources prevent simultaneous use;
    # this is separate from the ordinary shared-edge/junction reservations.
    for edge in edges.values():edge['spatial_conflict_resources']=[]
    if spatial_guard:
        items=sorted(edges.items())
        for i,(ka,a) in enumerate(items):
            for kb,b in items[i+1:]:
                if {a['a'],a['b']} & {b['a'],b['b']}:continue
                aa=[nodes[a['a']],nodes[a['b']]];bb=[nodes[b['a']],nodes[b['b']]]
                dx=max(min(p['x'] for p in aa)-max(p['x'] for p in bb),min(p['x'] for p in bb)-max(p['x'] for p in aa),0.)
                dz=max(min(p['y'] for p in aa)-max(p['y'] for p in bb),min(p['y'] for p in bb)-max(p['y'] for p in aa),0.)
                if math.hypot(dx,dz)<clearance-1e-9:
                    resource='corridor:'+ka+'::'+kb
                    a['spatial_conflict_resources'].append(resource);b['spatial_conflict_resources'].append(resource)
    return RoadNetwork(nodes,edges,adj,{sid:names[p] for sid,p in bays.items()})

def make_scenario(config):
    if config.get('layout')!='tsn':return base_scenario(config)
    c=dict(config,layout='linear')
    result=base_scenario(c)
    selected=operating_stands(result['config']['n_stands'])
    mapping={f'ST{i:03d}':s['id'] for i,s in enumerate(selected)}
    spec={t[0]:t for t in TASK_SPECS}
    # The TSN visual case is a reference A320 fleet. Keep the same hidden
    # service multiplier but recalibrate nominal workload to150passengers,
    # avoiding an unmodeled wide-body placement at a narrow source stand.
    for flight in result['flights']:
        flight['stand_id']=mapping[flight['stand_id']]
        flight['aircraft_class']='narrow';flight['aircraft_type']='A320';flight['passenger_count']=150
    for task in result['tasks']:
        task['stand_id']=mapping[task['stand_id']]
        name=task['task_type'];nominal=math.ceil(spec[name][2]*result['config']['service_duration_scale'])
        if name in ('deboard','board'):
            rate=result['config']['deboarding_passengers_per_minute' if name=='deboard' else 'boarding_passengers_per_minute']
            nominal=math.ceil(150*60/rate*result['config']['service_duration_scale'])
        nominal=max(20,nominal);bound=math.ceil(nominal*result['config']['service_bound_multiplier'])
        fraction=task['base_duration']/task['predicted_duration']
        actual=max(20,min(bound,math.ceil(nominal*fraction)))
        task.update(predicted_duration=nominal,base_duration=actual,duration=actual+task['repair_seconds'],
                    reservation_duration=bound+(600 if result['config']['failure_rate']>0 else 0))
    tasks={t['id']:t for t in result['tasks']};children={tid:[] for tid in tasks}
    for task in tasks.values():
        for predecessor in task['predecessors']:children[predecessor].append(task['id'])
    cache={}
    def critical(tid):
        if tid not in cache:cache[tid]=tasks[tid]['predicted_duration']+max([critical(c) for c in children[tid]] or [0])
        return cache[tid]
    for task in tasks.values():task['critical_remaining']=critical(task['id'])
    result['network']=build_tsn_network(result['config']['n_stands'],result['config']['node_clearance_m'],config.get('tsn_spatial_guard',True))
    result['config']['layout']='tsn'
    result['config']['geometry_provenance']='User TSN schematic stand coordinates; engineered, planarized service roads; no surveyed-airport validation.'
    result['config']['tsn_aircraft_scope']='Reference A320 fleet;150passengers;47screened source stands maximum. This case is separate from frozen multi-class numerical experiments.'
    result['config']['excluded_source_stands']=[f'ST{i:03d}' for i in sorted(EXCLUDED_SOURCE_INDICES)]
    result['config']['source_screening_scope']='Exclude obvious terminal-pier conflicts for reference narrow-body placement; not complete swept-body or airport safety validation.'
    result['config']['tsn_corridor_guard']='Pairwise occupancy resources for graph-disjoint road segments closer than the moving-point clearance; shared edges/nodes use normal reservations.'
    return result
