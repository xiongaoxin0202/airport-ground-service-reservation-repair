"""Full-body spatial routing and conservative swept-region time reservations.

Vehicle bodies are oriented rectangles enclosing rendered mesh bounds. Road
travel uses mapped service centrelines; local stand links and parking functions
are explicit engineering assumptions. In-place rotation requires the entire
circumscribed disc to be free. This is intentionally conservative.
"""
from __future__ import annotations
import heapq,math,hashlib,json
from .geometry import *

def pose(x,z,yaw):return dict(x=float(x),z=float(z),yaw=float(yaw))
def moving(a,b):return math.atan2(b[0]-a[0],b[1]-a[1])

class BodyPlanner:
    _geometry_cache={}
    def __init__(self,network,obstacles,vehicles,config,navigation_areas=None):
        self.network=network;self.config=config;self.static=SpatialIndex();self.dynamic=SpatialIndex()
        self.nodes=network.nodes;self.adjacency=network.adjacency
        self.cache={};self.edge_cache={};self.turn_cache={};self.homes={};self.search_rejections=[];self.extra_cache={};self.graph_cache={};self.navigation_areas=navigation_areas or []
        self.apron_bounds=[bounds(p) for p in self.navigation_areas]
        self.margin=float(config.get('body_clearance_m',.75));self.angular=math.radians(config.get('turn_degrees_per_second',8.))
        self.max_radius=max(self.radius(v) for v in vehicles)
        self.max_halfwidth=max(v['dimensions']['width']/2+self.margin for v in vehicles)
        self.parking_access=SpatialIndex()
        fingerprint=dict(network=network.as_dict(),obstacles=obstacles,vehicles=[dict(id=v['id'],dimensions=v['dimensions']) for v in vehicles],clearance=self.margin,areas=self.navigation_areas,strict_apron_surface=True)
        self.geometry_key=hashlib.sha256(json.dumps(fingerprint,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        cached=self._geometry_cache.get(self.geometry_key)
        self.geometry_cache_hit=cached is not None
        if cached is not None:
            for name in ('static','parking_access','cache','edge_cache','turn_cache','extra_cache','graph_cache','homes','parking_reference'):setattr(self,name,cached[name])
            for v in vehicles:
                home=self.homes[v['id']];v['initial_pose']=pose(home['x'],home['z'],home['yaw']);v['parking_anchor']=home['anchor']
            return
        for item in obstacles:self.static.add(item)
        aircraft_bounds=[bounds(item['polygon']) for item in obstacles if item.get('kind')=='aircraft_envelope']
        self.parking_reference=(sum((b[0]+b[2])/2 for b in aircraft_bounds)/len(aircraft_bounds),sum((b[1]+b[3])/2 for b in aircraft_bounds)/len(aircraft_bounds)) if aircraft_bounds else (self.nodes[self.network.depot_node]['x'],self.nodes[self.network.depot_node]['y'])
        self.nodes=network.nodes;self.adjacency=network.adjacency
        # All idle parking bodies are permanent routing obstacles, even while
        # their own vehicle is away. This safe over-approximation is disclosed.
        for vehicle in sorted(vehicles,key=lambda v:(-v['dimensions']['length'],v['id'])):self._park(vehicle)
        if len(self._geometry_cache)>=8:self._geometry_cache.pop(next(iter(self._geometry_cache)))
        self._geometry_cache[self.geometry_key]={name:getattr(self,name) for name in ('static','parking_access','cache','edge_cache','turn_cache','extra_cache','graph_cache','homes','parking_reference')}

    def local(self,v):return rectangle(v['dimensions']['length'],v['dimensions']['width'],self.margin)
    def radius(self,v):return math.hypot(v['dimensions']['length']/2+self.margin,v['dimensions']['width']/2+self.margin)
    def _park(self,v):
        radius=self.radius(v);ref=self.parking_reference
        valid={n for n,p in self.nodes.items() if self.clear_turn(v,(p['x'],p['y']))}
        seen=set();components=[]
        for start in sorted(valid):
            if start in seen:continue
            group={start};seen.add(start);stack=[start]
            while stack:
                a=stack.pop();p=self.nodes[a]
                for b in self.adjacency[a]:
                    if b in seen or b not in valid:continue
                    q=self.nodes[b];aa=(p['x'],p['y']);bb=(q['x'],q['y'])
                    if not self.clear_sweep(v,aa,bb,moving(aa,bb)):continue
                    seen.add(b);group.add(b);stack.append(b)
            components.append(group)
        main=max(components,key=len) if components else set()
        ordered=sorted(self.nodes,key=lambda n:(math.hypot(self.nodes[n]['x']-ref[0],self.nodes[n]['y']-ref[1]),n))
        for node in ordered:
            if node not in main:continue
            p=self.nodes[node]
            for other in sorted(self.adjacency[node]):
                q=self.nodes[other];dx,dz=q['x']-p['x'],q['y']-p['y'];length=math.hypot(dx,dz)
                if length<3:continue
                for side in [1,-1]:
                    offset=radius+self.max_radius+3.;x=p['x']-side*dz/length*offset;z=p['y']+side*dx/length*offset
                    yaw=moving((x,z),(p['x'],p['y']));body=circle(x,z,radius+.30)
                    if not self.on_apron(body):continue
                    # Reserve a rotation disc as parking obstacle. Thus every
                    # parked mesh, and every turn into/out of it, has clearance.
                    if self.static.blocked(body):continue
                    if self.parking_access.blocked(body):continue
                    if any(math.hypot(n['x']-x,n['y']-z)<radius+self.max_radius+.5 for n in self.nodes.values()):continue
                    blocked_road=False
                    for edge in self.network.edges.values():
                        aa,bb=[self.nodes[k] for k in (edge['a'],edge['b'])];ex,ez=bb['x']-aa['x'],bb['y']-aa['y'];den=ex*ex+ez*ez
                        fraction=max(0.,min(1.,((x-aa['x'])*ex+(z-aa['y'])*ez)/den)) if den else 0.
                        distance=math.hypot(x-aa['x']-fraction*ex,z-aa['y']-fraction*ez)
                        if distance<radius+self.max_halfwidth+.5:blocked_road=True;break
                    if blocked_road:continue
                    anchor_turn=circle(p['x'],p['y'],radius)
                    if self.static.blocked(anchor_turn):continue
                    connector=swept(self.local(v),(x,z),(p['x'],p['y']),yaw)
                    if not self.on_apron(connector):continue
                    if self.static.blocked(connector):continue
                    self.homes[v['id']]=dict(x=x,z=z,yaw=yaw,anchor=node)
                    self.static.add(dict(owner=v['id'],kind='permanent_parking_disc',polygon=body))
                    self.parking_access.add(dict(owner='access:'+v['id'],polygon=connector))
                    self.parking_access.add(dict(owner='turn:'+v['id'],polygon=anchor_turn))
                    v['initial_pose']=pose(x,z,yaw);v['parking_anchor']=node
                    return
        raise ValueError('No full-body parking access for '+v['id']+'; reduce fleet or provide verified parking geometry')

    def clear_sweep(self,v,a,b,yaw):
        poly=swept(self.local(v),a,b,yaw)
        return self.on_apron(poly) and not self.static.blocked(poly,v['id'])
    def clear_turn(self,v,p):
        poly=circle(p[0],p[1],self.radius(v))
        return self.on_apron(poly) and not self.static.blocked(poly,v['id'])
    def edge_clear(self,v,a,b):
        key=(v['id'],a,b)
        if key not in self.edge_cache:
            p,q=self.nodes[a],self.nodes[b];aa=(p['x'],p['y']);bb=(q['x'],q['y'])
            self.edge_cache[key]=self.clear_sweep(v,aa,bb,moving(aa,bb))
        return self.edge_cache[key]
    def turn_clear(self,v,node):
        key=(v['id'],node)
        if key not in self.turn_cache:
            p=self.nodes[node];self.turn_cache[key]=self.clear_turn(v,(p['x'],p['y']))
        return self.turn_cache[key]

    def on_apron(self,poly):
        box=bounds(poly)
        for apron,apron_box in zip(self.navigation_areas,self.apron_bounds):
            if not boxes_touch(box,apron_box):continue
            if not all(inside(p,apron) for p in poly):continue
            if any(segment_intersects(a,b,c,d) for a,b in zip(poly,poly[1:]+poly[:1]) for c,d in zip(apron,apron[1:]+apron[:1])):continue
            return True
        return False

    def detours(self,v,node):
        key=(v['id'],node)
        if key in self.extra_cache:return self.extra_cache[key]
        p=self.nodes[node];a=(p['x'],p['y']);answer=[]
        nearby=sorted((n for n in self.nodes if n!=node and n not in self.adjacency[node]),key=lambda n:(self.nodes[n]['x']-p['x'])**2+(self.nodes[n]['y']-p['y'])**2)
        for n in nearby:
            q=self.nodes[n];b=(q['x'],q['y']);distance=math.dist(a,b)
            if distance>100:break
            if distance<2:continue
            poly=swept(self.local(v),a,b,moving(a,b))
            if self.on_apron(poly) and not self.static.blocked(poly,v['id']):answer.append(n)
            if len(answer)>=10:break
        self.extra_cache[key]=answer;return answer

    def graph_path(self,v,start,target,start_yaw):
        cache_key=(v['id'],start,round(start_yaw,10))
        if cache_key in self.graph_cache:return self.graph_cache[cache_key].get(target)
        queue=[(0.,(start,),None,start,start_yaw)];best={};iterations=0
        answers={}
        while queue:
            cost,path,previous,node,yaw=heapq.heappop(queue);key=(previous,node)
            if cost>best.get(key,math.inf)+1e-8:continue
            if node not in answers:answers[node]=list(path)
            iterations+=1
            for nxt in sorted(set(self.adjacency[node]+self.detours(v,node))):
                if nxt in path:continue
                if not self.edge_clear(v,node,nxt):continue
                p,q=self.nodes[node],self.nodes[nxt];newyaw=moving((p['x'],p['y']),(q['x'],q['y']))
                turn=abs(angle_difference(yaw,newyaw))
                if turn>.02 and not self.turn_clear(v,node):continue
                proposed=cost+math.hypot(q['x']-p['x'],q['y']-p['y'])+turn*4
                nk=(node,nxt)
                if proposed<best.get(nk,math.inf)-1e-8:
                    best[nk]=proposed;heapq.heappush(queue,(proposed,tuple(path)+(nxt,),node,nxt,newyaw))
        self.graph_cache[cache_key]=answers
        return answers.get(target)

    def dock_options(self,v,aircraft,category):
        d=aircraft['dimensions'];L,S=d['length'],d['width'];center=aircraft['pose'];yaw=center['yaw']
        # Positions lie outside the conservative aircraft plan-view hull. A
        # virtual hose/towbar can bridge the declared gap; under-wing driving
        # and actual tug/aircraft coupling are outside this 2-D model.
        preferred={'safety':(-1,.40),'bus':(-1,.25),'belt':(1,.18),'fuel':(1,-.03),
                   'catering':(1,.34),'cleaning':(-1,.31),'water':(1,-.32),'tug':(-1,.44)}
        side,fraction=preferred[category]
        for sign in [1,-1]:
            for zfrac in [fraction,fraction+.10,fraction-.10]:
                for off in [6.,9.,13.,18.,S/2+v['dimensions']['width']/2+2.,S/2+10.]:
                    lx=side*off;lz=L*zfrac;dock=transform([(lx,lz)],center['x'],center['z'],yaw)[0]
                    # Back into the service position from a cleared marshal pad.
                    dock_yaw=yaw if sign==1 else yaw+math.pi
                    for approach in [18.,28.,40.]:
                        pad=(dock[0]+math.sin(dock_yaw)*approach,dock[1]+math.cos(dock_yaw)*approach)
                        if not self.clear_sweep(v,pad,dock,dock_yaw) or not self.clear_turn(v,pad):continue
                        yield dock,pad,dock_yaw

    def route(self,v,aircraft,category):
        key=(v['id'],aircraft['id'],category)
        if key in self.cache:return self.cache[key]
        home=self.homes[v['id']];source=home['anchor'];local=self.local(v);solutions=[]
        for option_index,(dock,pad,dock_yaw) in enumerate(self.dock_options(v,aircraft,category)):
            nearest=sorted(self.nodes,key=lambda n:(self.nodes[n]['x']-pad[0])**2+(self.nodes[n]['y']-pad[1])**2)[:32]
            for target in nearest:
                q=self.nodes[target];qq=(q['x'],q['y']);yaw=moving(qq,pad)
                if not self.clear_sweep(v,qq,pad,yaw) or not self.turn_clear(v,target):continue
                path=self.graph_path(v,source,target,home['yaw'])
                if not path:continue
                points=[(home['x'],home['z'])]+[(self.nodes[n]['x'],self.nodes[n]['y']) for n in path]+[pad]
                points=[p for i,p in enumerate(points) if i==0 or math.dist(p,points[i-1])>.01]
                # Every corner, including the last pad, was geometrically
                # cleared before admitting the complete outgoing/return trip.
                distance=sum(math.dist(a,b) for a,b in zip(points,points[1:]))+math.dist(pad,dock)
                solutions.append(dict(points=points,dock=dock,pad=pad,dock_yaw=dock_yaw,distance=distance))
                break
            if solutions and option_index>=3:break
            if option_index>50:break
        answer=min(solutions,key=lambda s:s['distance']) if solutions else None
        self.cache[key]=answer
        if answer is None:self.search_rejections.append(dict(vehicle_id=v['id'],aircraft_id=aircraft['id'],reason='No route with whole-body static and turning clearance'))
        return answer

    def template(self,v,route,service_bound):
        primitives=[];cursor=0.;yaw=self.homes[v['id']]['yaw'];local=self.local(v);radius=self.radius(v)
        speed=v['speed_mps']*self.config.get('visibility_speed_factor',1.)
        def turn(p,new,status):
            nonlocal cursor,yaw
            delta=angle_difference(yaw,new)
            if abs(delta)>.01:
                seconds=max(1,math.ceil(abs(delta)/self.angular));end=cursor+seconds
                primitives.append(dict(start=cursor,end=end,a=p,b=p,yaw0=yaw,yaw1=yaw+delta,status=status,polygon=circle(*p,radius),motion='turn'))
                cursor=end;yaw+=delta
        def move(a,b,newyaw,limit,status):
            nonlocal cursor,yaw
            turn(a,newyaw,'turning');distance=math.dist(a,b)
            if distance<.01:return
            # Rest-to-rest travel envelope for each straight primitive.
            vmax=min(speed,limit);acc=self.config.get('acceleration_mps2',.65);brake=self.config.get('braking_mps2',.85)
            ramp=.5*vmax*vmax*(1/acc+1/brake)
            seconds=(vmax/acc+vmax/brake+(distance-ramp)/vmax if distance>=ramp else math.sqrt(2*distance/(1/acc+1/brake))*(1/acc+1/brake))
            end=cursor+max(1,math.ceil(seconds));primitives.append(dict(start=cursor,end=end,a=a,b=b,yaw0=yaw,yaw1=yaw,status=status,polygon=swept(local,a,b,yaw),motion='linear'))
            cursor=end
        def hold(p,seconds,status):
            nonlocal cursor
            primitives.append(dict(start=cursor,end=cursor+seconds,a=p,b=p,yaw0=yaw,yaw1=yaw,status=status,polygon=transform(local,*p,yaw),motion='hold'))
            cursor+=seconds
        points=route['points']
        for a,b in zip(points,points[1:]):move(a,b,moving(a,b),speed,'outbound')
        pad,dock=route['pad'],route['dock'];dyaw=route['dock_yaw'];turn(pad,dyaw,'aligning')
        d=math.dist(pad,dock);unit=((pad[0]-dock[0])/d,(pad[1]-dock[1])/d)
        check1=(dock[0]+unit[0]*d*.60,dock[1]+unit[1]*d*.60);check2=(dock[0]+unit[0]*2.,dock[1]+unit[1]*2.)
        move(pad,check1,dyaw,1.,'docking_reverse');hold(check1,2.,'brake_check_1')
        move(check1,check2,dyaw,.8,'docking_reverse');hold(check2,2.,'brake_check_2')
        move(check2,dock,dyaw,.2,'final_docking_reverse')
        service_start=cursor;cursor+=service_bound
        primitives.append(dict(start=service_start,end=cursor,a=dock,b=dock,yaw0=yaw,yaw1=yaw,status='serving_or_reserved_hold',polygon=transform(local,*dock,yaw),motion='hold'))
        move(dock,pad,dyaw,.8,'retreat')
        for a,b in zip(list(reversed(points)),list(reversed(points))[1:]):move(a,b,moving(a,b),speed,'returning')
        turn(points[0],self.homes[v['id']]['yaw'],'parking_alignment')
        for p in primitives:
            # Export exact, conservative geometry used by admission.
            p['vehicle_id']=v['id']
        return dict(primitives=primitives,service_start=service_start,service_bound=service_bound,duration=cursor,distance_m=route['distance']*2)

    def earliest(self,template,now,owner):
        forbidden=[]
        for p in template['primitives']:
            for old in self.dynamic.query(p['polygon']):
                if old['owner']==owner or old['end']<=now:continue
                if overlap(p['polygon'],old['polygon']):forbidden.append((old['start']-p['end']-.01,old['end']-p['start']+.01))
        departure=float(now)
        for lo,hi in sorted(forbidden):
            if hi<=departure:continue
            if lo<departure<hi:departure=math.ceil(hi)
            elif lo>=departure:break
        return departure

    def commit(self,template,departure,owner,assignment):
        for p in template['primitives']:
            self.dynamic.add(dict(polygon=p['polygon'],start=departure+p['start'],end=departure+p['end'],owner=owner,assignment_id=assignment))

    def pair_translation(self,a,b):
        # Public fixed plans only; no realized service duration is read.
        forbidden=[]
        for p in a.get('physical_segments',[]):
            for q in b.get('physical_segments',[]):
                if overlap(p['polygon'],q['polygon']):forbidden.append((p['start']-q['end'],p['end']-q['start']))
        delta=0.
        for lo,hi in sorted(forbidden):
            if hi<=delta:continue
            if lo<delta<hi:delta=math.ceil(hi+.01)
            elif lo>=delta:break
        return delta
