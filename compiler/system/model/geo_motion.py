"""Geo-only route timing and exact conservative moving-segment conflicts.

OSM shape vertices do not imply a stop. Timing propagates feasible scalar
speeds forward and backward, with explicit turn-speed assumptions. Exported
positions still interpolate linearly at each edge's average speed; this is a
mesoscopic travel-time envelope rather than a full rigid-body vehicle model.
"""
from __future__ import annotations
import math
from apron_sim.geometry import edge_id

def _point_segment(p,a,b):
    dx,dz=b[0]-a[0],b[1]-a[1];den=dx*dx+dz*dz
    t=max(0.,min(1.,((p[0]-a[0])*dx+(p[1]-a[1])*dz)/den)) if den else 0.
    return math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dz)

def segment_distance(a,b,c,d):
    def cross(p,q,r):return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    if cross(a,b,c)*cross(a,b,d)<=0 and cross(c,d,a)*cross(c,d,b)<=0:
        if max(min(a[0],b[0]),min(c[0],d[0]))<=min(max(a[0],b[0]),max(c[0],d[0]))+1e-9 and max(min(a[1],b[1]),min(c[1],d[1]))<=min(max(a[1],b[1]),max(c[1],d[1]))+1e-9:return 0.
    return min(_point_segment(a,c,d),_point_segment(b,c,d),_point_segment(c,a,b),_point_segment(d,a,b))

def prepare_network(network,config):
    """Mutex every close pair, including edges with a shared endpoint.

    If any two exported moving points can be less than the clearance apart,
    their carrier segments have distance below that clearance and share this
    resource. Hence they cannot move concurrently on those two segments.
    Idle bodies and non-road service parking remain outside this guarantee.
    """
    entries=sorted(network.edges.items());clearance=config['node_clearance_m'];pairs=0
    for _,edge in entries:edge['geo_close_resources']=[]
    for i,(ka,a) in enumerate(entries):
        pa,pb=[(network.nodes[n]['x'],network.nodes[n]['y']) for n in (a['a'],a['b'])]
        for kb,b in entries[i+1:]:
            pc,pd=[(network.nodes[n]['x'],network.nodes[n]['y']) for n in (b['a'],b['b'])]
            if max(min(pa[0],pb[0])-max(pc[0],pd[0]),min(pc[0],pd[0])-max(pa[0],pb[0]),0.)>=clearance:continue
            if max(min(pa[1],pb[1])-max(pc[1],pd[1]),min(pc[1],pd[1])-max(pa[1],pb[1]),0.)>=clearance:continue
            if segment_distance(pa,pb,pc,pd)<clearance-1e-8:
                rid='geo_near:'+ka+'::'+kb;a['geo_close_resources'].append(rid);b['geo_close_resources'].append(rid);pairs+=1
    config['geo_motion_model']='Forward-backward scalar route speed envelope; no stop at every OSM shape vertex; linear mean-speed exported positions.'
    config['geo_turn_assumptions']={'above_20_degrees_mps':2.5,'above_5_degrees_mps':4.,'measured':False}
    config['geo_close_edge_pairs']=pairs
    config['geo_spatial_guarantee']='Mutual exclusion over every pair of straight route edges closer than moving-point clearance, including shared endpoints; idle bodies excluded.'

def travel_profile(nodes,path,speed,acceleration,braking):
    coords=[(nodes[n]['x'],nodes[n]['y']) for n in path]
    lengths=[math.dist(a,b) for a,b in zip(coords,coords[1:])]
    if not lengths:return []
    caps=[speed]*len(coords);caps[0]=caps[-1]=0.
    for i in range(1,len(coords)-1):
        a,b,c=coords[i-1:i+2];u=(b[0]-a[0],b[1]-a[1]);v=(c[0]-b[0],c[1]-b[1]);den=math.hypot(*u)*math.hypot(*v)
        angle=math.degrees(math.acos(max(-1.,min(1.,(u[0]*v[0]+u[1]*v[1])/den)))) if den else 180.
        if angle>20:caps[i]=min(speed,2.5)
        elif angle>5:caps[i]=min(speed,4.)
    for i,length in enumerate(lengths):caps[i+1]=min(caps[i+1],math.sqrt(caps[i]**2+2*acceleration*length))
    for i in range(len(lengths)-1,-1,-1):caps[i]=min(caps[i],math.sqrt(caps[i+1]**2+2*braking*lengths[i]))
    profiles=[]
    for i,length in enumerate(lengths):
        v0,v1=caps[i:i+2]
        peak=min(speed,math.sqrt(max(0.,(2*length+v0*v0/acceleration+v1*v1/braking)/(1/acceleration+1/braking))))
        accel_time=max(0.,(peak-v0)/acceleration);brake_time=max(0.,(peak-v1)/braking)
        ramps=max(0.,(peak*peak-v0*v0)/(2*acceleration))+max(0.,(peak*peak-v1*v1)/(2*braking))
        cruise_time=max(0.,length-ramps)/max(peak,1e-9)
        exact=accel_time+cruise_time+brake_time
        profiles.append(dict(seconds=max(1,math.ceil(exact-1e-10)),continuous_seconds=exact,start_speed_mps=v0,end_speed_mps=v1,peak_speed_mps=peak))
    return profiles

def route_template(network,path,vehicle,config):
    speed=vehicle['speed_mps']*config['visibility_speed_factor'];headway=int(config['road_headway_seconds'])
    profiles=travel_profile(network.nodes,path,speed,config['acceleration_mps2'],config['braking_mps2'])
    segments=[];reservations=[];cursor=0
    for (a,b),profile in zip(zip(path,path[1:]),profiles):
        p,q=network.nodes[a],network.nodes[b];rid=edge_id(a,b);end=cursor+profile['seconds']
        segments.append(dict(start=cursor,end=end,x0=p['x'],y0=p['y'],x1=q['x'],y1=q['y'],distance_m=math.hypot(p['x']-q['x'],p['y']-q['y']),source_node=a,target_node=b,resource_id=rid,kinematic_envelope=profile))
        reservations.extend([(rid,cursor,end+headway),('node:'+a,cursor,cursor+1),('node:'+b,end,end+1)])
        for resource in network.edges[rid].get('geo_close_resources',[]):reservations.append((resource,cursor,end+headway))
        cursor=end
    return segments,reservations,cursor+int(config.get('docking_seconds',20))
