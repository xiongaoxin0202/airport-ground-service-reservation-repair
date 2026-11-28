"""Traceable aircraft taxi geometry and an explicitly synthetic capacity layout.

Mapped stands retain source coordinates or named source parking lead-in lines.
No inferred stop point is described as a surveyed/official stand position.
The capacity laboratory is a different geometry, not extra Tianjin stands.
"""
from __future__ import annotations
from collections import defaultdict,deque
from pathlib import Path
import copy,heapq,json,math
import numpy as np
from scipy.spatial import cKDTree
from body_audit import Polygon,make_valid,unary_union
from shapely.geometry import LineString

ROOT=Path(__file__).resolve().parents[2]

def _read(path):return json.loads(path.read_text(encoding='utf8'))
def _forward(yaw):return math.sin(yaw),math.cos(yaw)
def _distance(a,b):return math.hypot(a[0]-b[0],a[1]-b[1])
def _heading(a,b):return math.atan2(b[0]-a[0],b[1]-a[1])
def _axis_intersection(center,forward,a,b):
    """Intersection of the stand rear ray with a finite taxi segment."""
    v=np.asarray(b,float)-np.asarray(a,float);length=float(np.linalg.norm(v))
    if length<1e-7:return None
    v/=length;matrix=np.column_stack((-np.asarray(forward,float),-v))
    if abs(np.linalg.det(matrix))<1e-6:return None
    distance,along=np.linalg.solve(matrix,np.asarray(a,float)-np.asarray(center,float))
    if 45<distance<350 and -1e-5<=along<=length+1e-5:return (np.asarray(center)-np.asarray(forward)*distance).tolist(),v.tolist()
    return None
def _clean(points,tolerance=.03):
    result=[]
    for p in points:
        p=[float(p[0]),float(p[1])]
        if not result or _distance(p,result[-1])>.01:result.append(p)
    changed=True
    while changed and len(result)>2:
        changed=False;out=[result[0]]
        for i in range(1,len(result)-1):
            a,b,c=out[-1],result[i],result[i+1];ab=_distance(a,b);bc=_distance(b,c)
            cross=abs((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))
            if ab and bc and cross/(ab*bc)<tolerance and (b[0]-a[0])*(c[0]-b[0])+(b[1]-a[1])*(c[1]-b[1])>0:changed=True
            else:out.append(b)
        out.append(result[-1]);result=out
    return result

def _simplify(points,tolerance=3.):
    # Explicitly bounded polyline simplification removes source digitisation
    # micro-corners. Curvature smoothing and wheel/surface audits remain needed.
    return [[float(x),float(z)] for x,z in LineString(points).simplify(tolerance,preserve_topology=False).coords] if len(points)>2 else points

def _split_tail(points,distance=140.):
    remaining=float(distance)
    for i in range(len(points)-2,-1,-1):
        a,b=points[i],points[i+1];length=_distance(a,b)
        if length>=remaining:
            u=(length-remaining)/length;point=[a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u]
            return points[:i+1]+[point],[point]+points[i+1:]
        remaining-=length
    raise ValueError('Taxi route too short to place an inferred140m pre-runway hold')

def _convex_pose(local,x,z,yaw):
    p=np.asarray(local,float);c,s=math.cos(yaw),math.sin(yaw)
    return Polygon(p@np.array([[c,-s],[s,c]])+[x,z])

def _network():return dict(nodes={},edges={},adjacency={},stand_nodes={},depot_node=None)
def _node(graph,p,prefix='T'):
    key=prefix+':'+str(round(p[0],3))+':'+str(round(p[1],3))
    if key not in graph['nodes']:graph['nodes'][key]=dict(x=float(p[0]),y=float(p[1]));graph['adjacency'][key]=[]
    return key
def _edge(graph,a,b,kind,source_id=None):
    if a==b:return
    key='edge:'+'|'.join(sorted([a,b]))
    if key in graph['edges']:return
    p,q=graph['nodes'][a],graph['nodes'][b];length=math.hypot(p['x']-q['x'],p['y']-q['y'])
    graph['edges'][key]=dict(a=a,b=b,length_m=length,capacity=1,source=kind,source_way=source_id,
        source_geometry_m=[[p['x'],p['y']],[q['x'],q['y']]],spatial_conflict_resources=[])
    graph['adjacency'][a].append(b);graph['adjacency'][b].append(a)
def _components(graph):
    seen=set();answer=[]
    for a in graph['nodes']:
        if a in seen:continue
        component={a};seen.add(a);queue=[a]
        while queue:
            p=queue.pop()
            for q in graph['adjacency'][p]:
                if q not in seen:seen.add(q);component.add(q);queue.append(q)
        answer.append(component)
    return sorted(answer,key=lambda x:-len(x))
def _shortest(graph,start,target):
    queue=[(0.,start)];best={start:0.};parent={}
    while queue:
        cost,node=heapq.heappop(queue)
        if cost>best[node]+1e-8:continue
        if node==target:
            path=[node]
            while path[-1] in parent:path.append(parent[path[-1]])
            path.reverse();return [[graph['nodes'][k]['x'],graph['nodes'][k]['y']] for k in path]
        p=graph['nodes'][node]
        for nxt in graph['adjacency'][node]:
            q=graph['nodes'][nxt];new=cost+math.hypot(p['x']-q['x'],p['y']-q['y'])
            if new<best.get(nxt,math.inf):best[nxt]=new;parent[nxt]=node;heapq.heappush(queue,(new,nxt))
    return None

def _mapped_graph(geo):
    graph=_network();members=defaultdict(set)
    for f in geo['features']:
        if f['kind']!='taxiway' or f.get('closed'):continue
        previous=None
        for p in f['points']:
            node=_node(graph,p);members[node].add(f['id'])
            if previous:_edge(graph,previous,node,'OSM_aircraft_taxiway',f['id'])
            previous=node
    graph['depot_node']=next(iter(graph['nodes']),None)
    return graph

def _runways(geo,graph):
    groups=defaultdict(list)
    for f in geo['features']:
        if f['kind']=='runway':groups[f.get('tags',{}).get('ref',f['id'])].append(f)
    nodes=list(graph['nodes']);coords=np.array([[graph['nodes'][n]['x'],graph['nodes'][n]['y']] for n in nodes]);tree=cKDTree(coords)
    result=[]
    for ref,features in sorted(groups.items()):
        points=np.array([p for f in features for p in f['points']],float);center=points.mean(axis=0)
        _,_,vh=np.linalg.svd(points-center);direction=vh[0]
        if direction[1]<0:direction=-direction
        distances=(points-center)@direction;a=points[distances.argmin()];b=points[distances.argmax()]
        length=float(np.linalg.norm(b-a));unit=(b-a)/length
        # Public taxiway nodes nearest the runway join/exit are anchors, not
        # a certified stop bar or a permission to cross an active runway.
        runway_line=Polygon([a+[-2,0],a+[2,0],b+[2,0],b+[-2,0]]) if abs(unit[0])<.1 else None
        projection=(coords-a)@unit;cross=np.abs((coords[:,0]-a[0])*unit[1]-(coords[:,1]-a[1])*unit[0])
        near=np.flatnonzero((cross<8)&(projection>50)&(projection<length-50))
        if len(near):
            exit_index=min(near,key=lambda j:abs(projection[j]-length*.72));lineup_index=min(near,key=lambda j:abs(projection[j]-250.))
        else:
            _,exit_index=tree.query(a+unit*length*.72);_,lineup_index=tree.query(a+unit*250.)
        # The hold position is a public source taxi graph node approximately
        # 90m before the runway join. It remains explicitly inferred.
        join=nodes[int(lineup_index)];poss=[]
        for n in nodes:
            p=np.array([graph['nodes'][n]['x'],graph['nodes'][n]['y']]);distance_to_join=float(np.linalg.norm(p-coords[lineup_index]))
            lateral=abs((p[0]-a[0])*unit[1]-(p[1]-a[1])*unit[0])
            if lateral>60 and distance_to_join<300:poss.append((abs(distance_to_join-110),n))
        hold=min(poss)[1] if poss else join
        tags=features[0].get('tags',{});result.append(dict(id='RWY_'+ref.replace('/','_'),ref=ref,
            start=a.tolist(),end=b.tolist(),points=[a.tolist(),b.tolist()],length_m=length,width_m=float(tags.get('width',45)),yaw=_heading(a,b),
            exit_node=nodes[int(exit_index)],lineup_node=join,hold_node=hold,
            exit_point=coords[int(exit_index)].tolist(),lineup_point=coords[int(lineup_index)].tolist(),hold_point=[graph['nodes'][hold]['x'],graph['nodes'][hold]['y']],
            source_feature_ids=[f['id'] for f in features],hold_provenance='Inferred public taxi-graph holding anchor, not surveyed stop bar'))
    return result

def _design(config,catalogue):
    wanted=config.get('aircraft_types') or ['A319','A320','A321','E195']
    specs=[a for a in catalogue if a['id'] in wanted]
    if not specs:raise ValueError('No supported aircraft type in layout request')
    length=max(a['length_m'] for a in specs);span=max(a['span_m'] for a in specs)
    # Rectangle screens the union of source hulls without assuming identical noses.
    local=[[-span/2,-length/2],[span/2,-length/2],[span/2,length/2],[-span/2,length/2]]
    return length,span,local

def _mapped(config,geo,source,catalogue):
    graph=_mapped_graph(geo);runways=_runways(geo,graph);components=_components(graph);largest=components[0]
    keys=sorted(largest);coords=np.array([[graph['nodes'][n]['x'],graph['nodes'][n]['y']] for n in keys]);tree=cKDTree(coords)
    length,span,local=_design(config,catalogue);margin=float(config.get('stand_clearance_m',3.))
    aprons=[make_valid(Polygon(f['points'])) for f in geo['features'] if f['kind']=='apron' and f['closed']]
    surface=unary_union(aprons)
    buildings=[dict(id=f['id'],polygon=f['points'],kind=f['kind']) for f in geo['features'] if f['closed'] and f['kind'] in ['building','hangar','terminal','tower']]
    solids=unary_union([make_valid(Polygon(b['polygon'])) for b in buildings]);candidates=[]
    for s in source['stands']:
        yaw=s['yaw'];u=_forward(yaw);center=[s['nose_x_m']-u[0]*length/2,s['nose_z_m']-u[1]*length/2]
        candidates.append(dict(id=s['id'],ref=s['ref'],x=center[0],z=center[1],yaw=yaw,nose_x_m=s['nose_x_m'],nose_z_m=s['nose_z_m'],
            provenance='Mapped OSM gate/parking anchor; nose interpretation and heading inferred',source_feature_id=s['source_osm_id'],source_priority=0))
    for f in geo['features']:
        if f['kind']!='parking_position' or len(f['points'])<2 or f['closed']:continue
        points=f['points'];d0=tree.query(points[0])[0];d1=tree.query(points[-1])[0]
        if max(d0,d1)<15:continue
        if d0>d1:points=list(reversed(points))
        nose=points[-1];j=len(points)-2
        while j>0 and _distance(points[j],nose)<8:j-=1
        yaw=_heading(points[j],nose);u=_forward(yaw);center=[nose[0]-u[0]*length/2,nose[1]-u[1]*length/2]
        candidates.append(dict(id='OSM_LEADIN_'+f['id'].split('/')[-1],ref='L'+f['id'].split('/')[-1],x=center[0],z=center[1],yaw=yaw,
            nose_x_m=nose[0],nose_z_m=nose[1],provenance='Mapped unlabelled parking lead-in; stop point and use inferred, not official stand number',source_feature_id=f['id'],source_priority=1,parking_leadin=points))
    selected=[];footprints=[];rejected=defaultdict(int)
    for candidate in sorted(candidates,key=lambda s:(s['source_priority'],s['ref'])):
        polygon=_convex_pose(local,candidate['x'],candidate['z'],candidate['yaw']).buffer(margin,join_style=2)
        if not surface.buffer(.05).covers(polygon):rejected['body_not_on_mapped_apron']+=1;continue
        if polygon.intersects(solids):rejected['building_conflict']+=1;continue
        if any(polygon.intersects(other) for other in footprints):rejected['stand_body_conflict_or_duplicate']+=1;continue
        u=_forward(candidate['yaw']);back=[candidate['x']-u[0]*110,candidate['z']-u[1]*110]
        _,indices=tree.query(back,k=min(30,len(keys)));choices=[]
        for index in np.atleast_1d(indices):
            anchor=coords[int(index)].tolist();line=Polygon([anchor,back,[candidate['x'],candidate['z']]]).convex_hull.buffer(span/2+1.)
            if line.intersects(solids):continue
            choices.append((_distance(anchor,back),keys[int(index)]))
        if not choices:rejected['no_clear_apron_leadin']+=1;continue
        anchor_node=min(choices)[1];candidate['taxi_node']=anchor_node
        candidate['entry_point']=back;candidate['release_point']=back;candidate['design_length_m']=length;candidate['design_span_m']=span
        candidate['body_polygon']=[list(p) for p in _convex_pose(local,candidate['x'],candidate['z'],candidate['yaw']).exterior.coords[:-1]]
        selected.append(candidate);footprints.append(polygon)
    requested=int(config.get('stand_count',config.get('n_stands',32)))
    if config.get('mapped_stand_ids'):
        wanted=list(config['mapped_stand_ids']);byid={s['id']:s for s in selected}
        if any(k not in byid for k in wanted):raise ValueError('Unknown or statically screened-out mapped stand ID')
        selected=[byid[k] for k in wanted]
    if requested>len(selected):raise ValueError(f'Only{len(selected)}screened mapped/inferred source stands for this fleet; requested{requested}. Use capacity_lab for explicitly synthetic100+stand experiments.')
    if requested<1:raise ValueError('stand_count must be positive')
    selected=selected[:requested]
    gse=copy.deepcopy(source['network']);gse_keys=list(gse['nodes']);gse_coords=np.array([[gse['nodes'][n]['x'],gse['nodes'][n]['y']] for n in gse_keys]);gtree=cKDTree(gse_coords)
    for s in selected:
        if s['id'] not in gse['stand_nodes']:s['gse_anchor_provenance']='Nearest mapped service-road anchor; final apron link inferred';gse['stand_nodes'][s['id']]=gse_keys[int(gtree.query([s['x'],s['z']])[1])]
    gse['stand_nodes']={s['id']:gse['stand_nodes'][s['id']] for s in selected}
    return dict(capacity_mode='mapped',name='Tianjin Binhai mapped research apron',stands=selected,taxi_graph=graph,runways=runways,gse_network=gse,network=gse,
        surfaces=[dict(id=f['id'],kind=f['kind'],polygon=f['points'],points=f['points'],closed=True) for f in geo['features'] if f['closed'] and f['kind']=='apron'],
        display_surfaces=[],buildings=buildings,available_mapped_stands=len(selected),screened_candidate_count=len(footprints),
        candidate_rejections=dict(rejected),taxi_centerline_tolerance_m=float(config.get('taxi_centerline_tolerance_m',3.)),source=dict(airport='ZBTJ',coordinate_axes='+X east, +Z south, metres',mapped_taxiways=283,mapped_stand_anchors=len(source['stands']),
            warning='Source coordinates are mapped, not surveyed. Unlabelled lead-ins and all local stop/holding functions are inferred; airport operating certification is not asserted.'))

def _capacity(config,catalogue):
    count=int(config.get('stand_count',config.get('n_stands',120)))
    if not 1<=count<=240:raise ValueError('capacity_lab supports1..240stands')
    length,span,local=_design(config,catalogue);columns=min(30,max(10,int(math.ceil(math.sqrt(count*5)))))
    rows=math.ceil(count/columns);spacing=max(110.,span+44.);row_gap=max(520.,length+400.);right=(columns-1)*spacing+350.
    stands=[];taxi=_network();gse=_network();surfaces=[];buildings=[];paths={}
    for row in range(rows):
        z=row*row_gap
        surfaces.append(dict(id=f'LAB_APRON_{row}',kind='apron',closed=True,polygon=[[-180,z-230],[right,z-230],[right,z+140],[-180,z+140]],points=[[-180,z-230],[right,z-230],[right,z+140],[-180,z+140]]))
        terminal=[[-100,z+145],[right-150,z+145],[right-150,z+180],[-100,z+180]]
        buildings.append(dict(id=f'LAB_TERMINAL_{row}',kind='terminal',polygon=terminal,height_m=16.))
        previous_in=previous_out=previous_gse=None
        for col in range(columns):
            index=row*columns+col
            if index>=count:break
            x=col*spacing;identity=f'LAB_{index+1:03d}'
            incoming=_node(taxi,[x,z-190]);outgoing=_node(taxi,[x,z-125]);service=_node(gse,[x,z+95],'G')
            if previous_in:_edge(taxi,previous_in,incoming,'Synthetic_aircraft_arrival_lane')
            if previous_out:_edge(taxi,previous_out,outgoing,'Synthetic_aircraft_departure_lane')
            if previous_gse:_edge(gse,previous_gse,service,'Synthetic_separate_GSE_lane')
            previous_in=incoming;previous_out=outgoing;previous_gse=service;gse['stand_nodes'][identity]=service
            stand=dict(id=identity,ref=f'R{index+1:03d}',x=x,z=z,yaw=0.,nose_x_m=x,nose_z_m=z+length/2,
                provenance='Synthetic capacity laboratory stand; not an actual Tianjin stand',source_feature_id=None,
                taxi_node=incoming,entry_point=[x,z-190],release_point=[x-90,z-125],design_length_m=length,design_span_m=span,
                body_polygon=[list(p) for p in _convex_pose(local,x,z,0.).exterior.coords[:-1]],row=row,column=col)
            stands.append(stand)
        for lane,node in [(-190,previous_in),(-125,previous_out)]:
            a=_node(taxi,[right,z+lane]);_edge(taxi,node,a,'Synthetic_aircraft_lane')
            b=_node(taxi,[right+200,z+lane]);_edge(taxi,a,b,'Synthetic_aircraft_link')
        a=_node(gse,[right-80,z+95],'G');_edge(gse,previous_gse,a,'Synthetic_separate_GSE_lane')
        if row:
            b=_node(gse,[right-80,(row-1)*row_gap+95],'G');_edge(gse,b,a,'Synthetic_separate_GSE_spine')
    runway_length=max(4200.,rows*row_gap+1900.);north=-1100.;south=north+runway_length
    runways=[]
    for i in range(2):
        x=right+750+i*450
        runways.append(dict(id=f'LAB_RWY_{i+1}',ref=f'LAB{i+1}',start=[x,north],end=[x,south],points=[[x,north],[x,south]],length_m=runway_length,width_m=60.,yaw=0.,
            exit_point=[x,south-550],lineup_point=[x,north+160],hold_point=[x-180,north+160],
            source_feature_ids=[],hold_provenance='Synthetic capacity-laboratory stop line'))
    # A bidirectional research taxi spine connects widely separated turns.
    for row in range(rows-1):
        for lane in [-190,-125]:
            a=_node(taxi,[right+200,row*row_gap+lane]);b=_node(taxi,[right+200,(row+1)*row_gap+lane]);_edge(taxi,a,b,'Synthetic_aircraft_spine')
    taxi['depot_node']=next(iter(taxi['nodes']));gse['depot_node']=next(iter(gse['nodes']))
    surfaces.append(dict(id='LAB_TAXI_SPINE',kind='apron',closed=True,polygon=[[right-10,-450],[right+320,-450],[right+320,rows*row_gap],[right-10,rows*row_gap]],points=[[right-10,-450],[right+320,-450],[right+320,rows*row_gap],[right-10,rows*row_gap]]))
    return dict(capacity_mode='capacity_lab',name='Synthetic airport capacity laboratory',stands=stands,taxi_graph=taxi,runways=runways,
        gse_network=gse,network=gse,surfaces=surfaces,display_surfaces=surfaces,buildings=buildings,available_mapped_stands=0,screened_candidate_count=count,candidate_rejections={},
        row_right_x=right,taxi_spine_x=right+200,
        bounds=[-250,-1250,right+1350,south+250],source=dict(airport='Synthetic_capacity_lab',coordinate_axes='Local metres; +Z north-to-south operations axis',
            warning='Explicit synthetic geometry for100+aircraft stress tests; not a Tianjin surveyed reconstruction or real stand-capacity assertion.'))

def build_layout(config):
    catalogue=_read(ROOT/'configs/aircraft_catalog.json')['aircraft']
    if config.get('capacity_mode','mapped')=='capacity_lab':return _capacity(config,catalogue)
    return _mapped(config,_read(ROOT/'web/geography/zbtj_scene.json'),_read(ROOT/'configs/zbtj_operating_network.json'),catalogue)

def aircraft_routes(layout,stand,runway_index=0):
    """Return unsmoothed center-reference ground phases and permission anchors."""
    if isinstance(stand,str):stand=next(s for s in layout['stands'] if s['id']==stand)
    runway=layout['runways'][runway_index%len(layout['runways'])];center=[stand['x'],stand['z']]
    if layout['capacity_mode']=='capacity_lab':
        x,z=stand['x'],stand['z'];right=layout['row_right_x'];spine=layout['taxi_spine_x']
        # Broad90-degree corners have at least90m tangent room. Incoming and
        # outgoing row lanes are65m apart, keeping aircraft bodies separated.
        exit_start=[runway['exit_point'][0],runway['exit_point'][1]-180.]
        taxi_in=[exit_start,runway['exit_point'],[spine,runway['exit_point'][1]],[spine,z-190],[x,z-190],center]
        pushback=[center,[x,z-125],[x-90,z-125]]
        taxi_out=[[x-90,z-125],[spine,z-125],[spine,runway['hold_point'][1]],runway['hold_point']]
        takeoff_start=[runway['lineup_point'][0],runway['lineup_point'][1]+120.]
        return dict(runway_id=runway['id'],runway=runway,taxi_in=_clean(taxi_in),stand_leadin=[[x,z-190],center],pushback=_clean(pushback),
            taxi_out=_clean(taxi_out),lineup=[runway['hold_point'],runway['lineup_point'],takeoff_start],hold_point=runway['hold_point'],release_point=[x-90,z-125],
            landing_roll=[runway['start'],exit_start],takeoff_start_point=takeoff_start,arrival_taxi_start_point=exit_start)
    graph=layout['taxi_graph'];entry=stand['taxi_node'];runways=sorted(layout['runways'],key=lambda r:_distance(r['exit_point'],center));runway=runways[runway_index%len(runways)]
    incoming=_shortest(graph,runway['exit_node'],entry);outgoing=_shortest(graph,entry,runway['lineup_node'])
    if incoming is None or outgoing is None:raise ValueError('Mapped taxi graph component does not connect stand to runway')
    tolerance=layout.get('taxi_centerline_tolerance_m',3.)
    incoming=_simplify(incoming,tolerance);outgoing=_simplify(outgoing,tolerance)
    outgoing,lineup=_split_tail(outgoing,140.)
    hold_point=outgoing[-1]
    back=stand['entry_point'];u=_forward(stand['yaw']);release=[stand['x']-u[0]*110,stand['z']-u[1]*110]
    arrived=incoming+[back,center];push=[center,release];departed=[release]+outgoing
    for i in range(len(incoming)-2,max(-1,len(incoming)-15),-1):
        crossing=_axis_intersection(center,u,incoming[i],incoming[i+1])
        if crossing is not None:
            turn,_=crossing;arrived=incoming[:i+1]+[turn,center];back=turn;break
    for i in range(min(15,len(outgoing)-1)):
        crossing=_axis_intersection(center,u,outgoing[i],outgoing[i+1])
        if crossing is not None:
            turn,direction=crossing;release=[turn[0]-direction[0]*100.,turn[1]-direction[1]*100.]
            push=[center,turn,release];departed=[release,turn]+outgoing[i+1:];break
    runway_forward=_forward(runway['yaw']);exit_start=[runway['exit_point'][0]-runway_forward[0]*180,runway['exit_point'][1]-runway_forward[1]*180]
    taxi_in=[exit_start]+arrived
    lineup=_simplify(lineup,tolerance)
    takeoff_start=[runway['lineup_point'][0]+runway_forward[0]*120,runway['lineup_point'][1]+runway_forward[1]*120]
    return dict(runway_id=runway['id'],runway=runway,taxi_in=_clean(taxi_in),stand_leadin=[back,center],pushback=_clean(push),
        taxi_out=_clean(departed),lineup=_clean(lineup+[takeoff_start]),hold_point=hold_point,release_point=release,
        landing_roll=[runway['start'],exit_start],takeoff_start_point=takeoff_start,arrival_taxi_start_point=exit_start,
        inferred_apron_links=True,taxi_centerline_simplification_tolerance_m=tolerance)

def aircraft_route(layout,stand,phase='arrival',runway_index=0,**kwargs):
    routes=aircraft_routes(layout,stand,runway_index)
    return routes[{'arrival':'taxi_in','departure':'taxi_out'}.get(phase,phase)]
