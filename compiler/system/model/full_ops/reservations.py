"""Conservative continuous body reservations, with source-height aircraft layers."""
from __future__ import annotations
from collections import defaultdict
import math
import numpy as np
from body_audit import Polygon,unary_union,make_valid
from shapely.geometry import LineString,Point,MultiPoint
from shapely.affinity import affine_transform
from shapely.strtree import STRtree
from .assets import low_aircraft_shape

def pose_shape(shape,pose):
    c,s=math.cos(pose['yaw']),math.sin(pose['yaw'])
    return affine_transform(shape,[c,s,-s,c,pose['x'],pose['z']])

def rectangle(length,width):return Polygon([[-width/2,-length/2],[width/2,-length/2],[width/2,length/2],[-width/2,length/2]])
def delta(a,b):return math.atan2(math.sin(b-a),math.cos(b-a))
def local_shape(actor,other=None,margin=0.):
    if actor['kind']=='aircraft' and other and other['kind']=='vehicle':
        shape=low_aircraft_shape(actor['aircraft_type'],round(other['dimensions']['height']+.15,3))
    else:shape=actor['_shape']
    return shape.buffer(margin,join_style=2) if margin else shape

def sweep(part,other=None,margin=0.):
    key=(None if other is None else round(other['dimensions']['height'],4),margin)
    cache=part.setdefault('_geometry_cache',{})
    if key in cache:return cache[key]
    actor=part['actor'];a,b=part['a'],part['b'];shape=local_shape(actor,other,margin)
    first=pose_shape(shape,a)
    if math.hypot(a['x']-b['x'],a['z']-b['z'])<1e-8 and abs(delta(a['yaw'],b['yaw']))<1e-9:cache[key]=first;return first
    last=pose_shape(shape,b);radius=actor['_radius']+margin;angle=abs(delta(a['yaw'],b['yaw']))
    # Linear-interpolation remainder bound from the rotation's second derivative.
    value=unary_union([first,last]).convex_hull.buffer(radius*angle*angle/8+1e-5);cache[key]=value;return value

def intervals(actor,frames,max_distance=25.):
    out=[];i=0
    while i<len(frames)-1:
        a=frames[i];j=i+1
        while j<len(frames)-1:
            b,c=frames[j],frames[j+1]
            if a.get('status')!=b.get('status') or b.get('status')!=c.get('status'):break
            if abs(delta(a['yaw'],b['yaw']))>1e-8 or abs(delta(b['yaw'],c['yaw']))>1e-8:break
            if math.hypot(c['x']-a['x'],c['z']-a['z'])>max_distance:break
            # Only merge collinear positions; occupancy remains conservative in time.
            v=(b['x']-a['x'],b['z']-a['z']);w=(c['x']-a['x'],c['z']-a['z'])
            if abs(v[0]*w[1]-v[1]*w[0])>1e-5:break
            if abs(c.get('y',0.)-a.get('y',0.))>1e-6:break
            j+=1
        b=frames[j]
        if b['t']>a['t']+1e-8:
            part=dict(actor=actor,a=a,b=b,start=a['t'],end=b['t'],owner=actor['id'])
            part['shape']=sweep(part);part['bounds']=part['shape'].bounds
            part['low_y']=min(a.get('y',0.),b.get('y',0.));part['high_y']=max(a.get('y',0.),b.get('y',0.))+actor['dimensions']['height']
            out.append(part)
        i=j
    return out

class ReservationError(ValueError):pass

class BodyCalendar:
    def __init__(self,clearance=.35,cell_m=80.):
        self.clearance=clearance;self.cell=cell_m;self.cells=defaultdict(list);self.items=[];self.tests=0;self.shifts=0
    def keys(self,bounds):
        a,b,c,d=bounds
        for x in range(math.floor(a/self.cell),math.floor(c/self.cell)+1):
            for z in range(math.floor(b/self.cell),math.floor(d/self.cell)+1):yield x,z
    def query(self,part):
        ids=set()
        a,b,c,d=part['bounds'];padding=self.clearance
        for key in self.keys((a-padding,b-padding,c+padding,d+padding)):ids.update(self.cells.get(key,()))
        return (self.items[i] for i in ids)
    def collide(self,a,b):
        if a['high_y']<=b['low_y'] or b['high_y']<=a['low_y']:return False
        if not a['shape'].bounds or not b['shape'].bounds:return False
        self.tests+=1
        if a['actor']['kind']=='aircraft' and b['actor']['kind']=='vehicle':sa=sweep(a,b['actor']);sb=b['shape']
        elif b['actor']['kind']=='aircraft' and a['actor']['kind']=='vehicle':sa=a['shape'];sb=sweep(b,a['actor'])
        else:sa,sb=a['shape'],b['shape']
        return sa.distance(sb)<self.clearance-1e-7
    def earliest(self,parts,requested=0.,ignore=()):
        shift=float(requested);ignored=set(ignore)
        for _ in range(10000):
            next_shift=shift
            for part in parts:
                for old in self.query(part):
                    if old['owner']==part['owner'] or old['owner'] in ignored:continue
                    if part['end']+shift<=old['start']+1e-7 or old['end']<=part['start']+shift+1e-7:continue
                    if self.collide(part,old):next_shift=max(next_shift,old['end']-part['start']+.25)
            if next_shift==shift:return shift
            shift=next_shift;self.shifts+=1
        raise ReservationError('Temporal body admission failed to converge; no unsafe fallback')
    def commit(self,parts,shift=0.):
        for p in parts:
            q=dict(p,start=p['start']+shift,end=p['end']+shift)
            index=len(self.items);self.items.append(q)
            for key in self.keys(q['bounds']):self.cells[key].append(index)

class StaticWorld:
    def __init__(self,layout,stand_aircraft,clearance=.75):
        self.layout=layout;self.records=[];self.clearance=float(clearance)
        for b in layout['buildings']:
            self.records.append(dict(owner='building:'+b['id'],shape=make_valid(Polygon(b['polygon'])),kind='building',height=b.get('height_m',15.)))
        for actor in stand_aircraft:
            self.records.append(dict(owner='stand:'+actor['stand_id'],shape=pose_shape(actor['_shape'],actor['pose']),kind='aircraft',actor=actor))
        self.tree=STRtree([r['shape'] for r in self.records]);self.parking=[];self.parking_tree=None;self.parking_tree_count=-1
        surfaces=[];extra_paved=[]
        for s in layout['surfaces']:
            points=s.get('polygon',s.get('points',[]))
            if len(points)>2 and s.get('kind')=='apron':surfaces.append(make_valid(Polygon(points)))
            elif len(points)>2 and s.get('kind') in ['taxiway','runway']:extra_paved.append(make_valid(Polygon(points)))
        self.apron=unary_union(surfaces)
        paved=list(surfaces)+extra_paved
        for graph,halfwidth in [(layout['taxi_graph'],13.)]:
            for e in graph['edges'].values():
                a,b=[graph['nodes'][e[k]] for k in ['a','b']]
                paved.append(LineString([(a['x'],a['y']),(b['x'],b['y'])]).buffer(halfwidth))
        for r in layout['runways']:paved.append(LineString(r['points']).buffer(r['width_m']/2))
        self.paved=unary_union(paved)
    def park(self,actor,pose):self.parking.append(dict(owner=actor['id'],shape=pose_shape(actor['_shape'],pose)))
    def clear(self,actor,frames,ignore_stand=None,parking=True,require_surface=True):
        for part in intervals(actor,frames):
            shape=part['shape']
            guard=shape.buffer(self.clearance)
            for index in self.tree.query(guard):
                old=self.records[int(index)]
                if old['owner']=='stand:'+str(ignore_stand):continue
                if old['kind']=='building':
                    if part['low_y']>=old['height']:continue
                    if shape.distance(old['shape'])<self.clearance-1e-7:return False,'building:'+old['owner']
                else:
                    if actor['kind']=='vehicle':
                        other=old['actor'];mask=pose_shape(low_aircraft_shape(other['aircraft_type'],actor['dimensions']['height']+.15),other['pose'])
                    else:mask=old['shape']
                    if shape.distance(mask)<self.clearance-1e-7:return False,'parked_aircraft:'+old['owner']
            if actor['kind']=='vehicle' and ignore_stand:
                parent=next((r['actor'] for r in self.records if r['owner']=='stand:'+str(ignore_stand)),None)
                if parent and not actor.get('_ignore_parent',False):
                    mask=pose_shape(low_aircraft_shape(parent['aircraft_type'],actor['dimensions']['height']+.15),parent['pose'])
                    if shape.distance(mask)<self.clearance-1e-7:return False,'parent_source_body'
            if parking:
                if len(self.parking)!=self.parking_tree_count:
                    self.parking_tree=STRtree([r['shape'] for r in self.parking]);self.parking_tree_count=len(self.parking)
                for index in self.parking_tree.query(guard):
                    old=self.parking[int(index)]
                    if old['owner']!=actor['id'] and shape.distance(old['shape'])<self.clearance-1e-7:return False,'parking:'+old['owner']
            if require_surface and actor['kind']=='vehicle' and not self.apron.buffer(.03).covers(shape):return False,'vehicle_outside_apron'
            if require_surface and actor['kind']=='aircraft' and max(part['a'].get('y',0.),part['b'].get('y',0.))<.05:
                # Center-track containment is explicit; actual wheel ports are audited separately.
                track=LineString([(part['a']['x'],part['a']['z']),(part['b']['x'],part['b']['z'])])
                if not self.paved.buffer(.3).covers(track):
                    samples=[track.interpolate(u,normalized=True) for u in np.linspace(0,1,5)]
                    outside=max(self.paved.distance(q) for q in samples)
                    return False,f'aircraft_center_track_outside_pavement:max_distance={outside:.3f}m near{part["a"]["x"]:.1f},{part["a"]["z"]:.1f}'
        return True,None
