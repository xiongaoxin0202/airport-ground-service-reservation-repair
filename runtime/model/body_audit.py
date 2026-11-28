"""Independent export-only continuous convex-body trajectory audit.

Imports no production planner or geometric predicate. Constant-heading linear
translations use continuous separating-axis time intervals. Rotations use a
circumscribed envelope of the entire mesh bound, conservatively. Waiting,
service, return and idle intervals are included, rather than moving points only.
"""
from __future__ import annotations
import heapq,math,sys,os,tempfile,shutil,json
from pathlib import Path
_vendor=Path(__file__).resolve().parents[1]/'vendor_py'
# Windows' native DLL loader can reject an otherwise valid long workspace path.
# Copy the packaged dependency to a private short cache; source artifacts stay
# untouched. The system has no network or package installation at startup.
if os.name=='nt' and len(str(_vendor))>170:
    _short=Path(tempfile.gettempdir())/'apron_m9_geos_212'
    _short.mkdir(parents=True,exist_ok=True)
    for _name in ('shapely','shapely.libs'):
        if (_vendor/_name).exists():shutil.copytree(_vendor/_name,_short/_name,dirs_exist_ok=True)
    _vendor=_short
sys.path.insert(0,str(_vendor))
_dll_handle=os.add_dll_directory(str(_vendor/'shapely.libs')) if os.name=='nt' and (_vendor/'shapely.libs').exists() else None
import numpy as np
from scipy.spatial import ConvexHull
from shapely.geometry import Polygon
from shapely import make_valid
from shapely.ops import unary_union

TOL=1e-7
def convex(points):
    p=np.unique(np.asarray(points,dtype=float),axis=0)
    if len(p)<3:raise ValueError('A body needs at least three distinct vertices')
    return p[ConvexHull(p).vertices]

def axes(poly):
    edges=np.roll(poly,-1,axis=0)-poly;norm=np.linalg.norm(edges,axis=1);edges=edges[norm>TOL];norm=norm[norm>TOL]
    return np.stack((-edges[:,1],edges[:,0]),axis=1)/norm[:,None]

def local_polygon(record):
    if record.get('footprint_local'):return convex(record['footprint_local'])
    d=record['dimensions'];length,width=d['length'],d['width']
    return np.array([[-width/2,-length/2],[width/2,-length/2],[width/2,length/2],[-width/2,length/2]],float)

def positioned(local,x,z,yaw):
    c,s=math.cos(yaw),math.sin(yaw);matrix=np.array([[c,s],[-s,c]])
    return local@matrix.T+np.array([x,z])

def bounds(poly):return np.array([*poly.min(axis=0),*poly.max(axis=0)])
def boxes_overlap(a,b):return a[0]<b[2]+TOL and b[0]<a[2]+TOL and a[1]<b[3]+TOL and b[1]<a[3]+TOL

def collision_time(a,b):
    lo=max(a['start'],b['start']);hi=min(a['end'],b['end'])
    if hi<=lo+TOL or not boxes_overlap(a['bounds'],b['bounds']):return None
    aa=a['poly']+a['velocity']*(lo-a['start']);bb=b['poly']+b['velocity']*(lo-b['start'])
    normals=np.concatenate((axes(aa),axes(bb)));pa=aa@normals.T;pb=bb@normals.T
    amin,amax=pa.min(axis=0),pa.max(axis=0);bmin,bmax=pb.min(axis=0),pb.max(axis=0)
    velocity=normals@(a['velocity']-b['velocity']);left=np.zeros(len(normals));right=np.full(len(normals),hi-lo)
    for i,v in enumerate(velocity):
        if abs(v)<1e-12:
            if amax[i]<=bmin[i]+TOL or bmax[i]<=amin[i]+TOL:return None
        else:
            first=(bmin[i]-amax[i]+TOL)/v;last=(bmax[i]-amin[i]-TOL)/v
            left[i]=max(0.,min(first,last));right[i]=min(hi-lo,max(first,last))
    lower,upper=max(left),min(right)
    return lo+lower if upper>lower+TOL else None

def intervals(record,horizon):
    frames=record.get('keyframes',[])
    if not frames:return []
    if record.get('kind')=='aircraft' and record.get('active_from') is None:return []
    start=max(0.,record.get('active_from') or 0.);end=min(horizon,record.get('active_until') or horizon)
    if end<=start:return []
    local=local_polygon(record);out=[]
    frames=[dict(f) for f in frames]
    if frames[-1]['t']<end:frames.append(dict(frames[-1],t=end))
    for f,g in zip(frames,frames[1:]):
        t0,t1=float(f['t']),float(g['t'])
        if t1<=t0+TOL:continue
        lo,hi=max(start,t0),min(end,t1)
        if hi<=lo+TOL:continue
        p=np.array([f['x'],f['z']],float);q=np.array([g['x'],g['z']],float);v=(q-p)/(t1-t0)
        yaw0,yaw1=f.get('yaw',0.),g.get('yaw',0.);delta=math.atan2(math.sin(yaw1-yaw0),math.cos(yaw1-yaw0))
        turning=abs(delta)>1e-6
        if turning:
            radius=float(np.linalg.norm(local,axis=1).max());angles=np.arange(48)*2*math.pi/48
            poly=np.column_stack((np.cos(angles),np.sin(angles)))*(radius/math.cos(math.pi/48))+p
        else:poly=positioned(local,*p,yaw0)
        poly=poly+v*(lo-t0);swept=np.concatenate((poly,poly+v*(hi-lo)))
        out.append(dict(owner=record['entity_id'],kind=record['kind'],start=lo,end=hi,poly=poly,velocity=v,bounds=bounds(swept),turning_envelope=turning,status=f.get('status','')))
    return out

def validate_result(result,issue_limit=30):
    horizon=float(result['config']['horizon_seconds']);issues=[];segments=[];continuity=[];coverage=[];surface_issues=[]
    root=Path(__file__).resolve().parents[1]
    catalogue_path=root/'configs/aircraft_catalog.json';models_path=root/'web/assets/models/manifest.json'
    catalogue={a['id']:a for a in json.loads(catalogue_path.read_text(encoding='utf8'))['aircraft']} if catalogue_path.exists() else {}
    models=json.loads(models_path.read_text(encoding='utf8'))['models'] if models_path.exists() else {}
    surface=None
    if result['config'].get('strict_apron_surface'):
        source=json.loads((root/'web/geography/zbtj_scene.json').read_text(encoding='utf8'))
        surface=unary_union([make_valid(Polygon(f['points'])) for f in source['features'] if f['kind']=='apron' and f['closed']])
    for record in result['physical_trajectories']:
        frames=record['keyframes']
        expected=None
        if record.get('aircraft_type') in catalogue:expected=catalogue[record['aircraft_type']]['footprint_local']
        elif record.get('vehicle_type') in models:
            d=models[record['vehicle_type']]['dimensions_m'];w,l=d['width']/2,d['length']/2
            expected=[[-w,-l],[w,-l],[w,l],[-w,l]]
        if expected is not None and not Polygon(local_polygon(record)).buffer(1e-4).covers(Polygon(expected)):
            coverage.append(dict(entity_id=record['entity_id'],reason='Displayed source mesh is not contained in exported body envelope'))
        if any(not math.isfinite(float(f[k])) for f in frames for k in ['t','x','z','yaw']):continuity.append(record['entity_id']+': nonfinite')
        if any(b['t']<a['t'] for a,b in zip(frames,frames[1:])):continuity.append(record['entity_id']+': time reversal')
        if any(abs(b['t']-a['t'])<TOL and math.hypot(a['x']-b['x'],a['z']-b['z'])>1e-5 for a,b in zip(frames,frames[1:])):continuity.append(record['entity_id']+': instantaneous position jump')
        segments.extend(intervals(record,horizon))
    buildings=[]
    for item in result.get('physical_obstacles',[]):
        if item['kind']!='building':continue
        polygon=Polygon(item['polygon']);polygon=make_valid(polygon) if not polygon.is_valid else polygon
        xmin,zmin,xmax,zmax=polygon.bounds
        buildings.append(dict(owner=item['id'],shape=polygon,bounds=np.array([xmin,zmin,xmax,zmax])))
    bb=np.array([b['bounds'] for b in buildings]);static_tests=0;dynamic_tests=0;collisions=0
    for segment in segments:
        if not buildings:break
        b=segment['bounds'];mask=(bb[:,0]<b[2]+TOL)&(bb[:,2]>b[0]-TOL)&(bb[:,1]<b[3]+TOL)&(bb[:,3]>b[1]-TOL)
        region=Polygon(convex(np.concatenate((segment['poly'],segment['poly']+segment['velocity']*(segment['end']-segment['start'])))))
        if surface is not None and segment['kind']=='vehicle':
            outside=region.difference(surface).area
            if outside>1e-6 and len(surface_issues)<issue_limit:surface_issues.append(dict(entity_id=segment['owner'],interval=[segment['start'],segment['end']],outside_apron_area_m2=outside))
        for index in np.flatnonzero(mask):
            static_tests+=1;intrusion=region.intersection(buildings[int(index)]['shape']).area
            if intrusion>1e-8:
                collisions+=1
                if len(issues)<issue_limit:issues.append(dict(kind='body_building',a=segment['owner'],b=buildings[int(index)]['owner'],interval=[segment['start'],segment['end']],intersection_area=intrusion))
    active={};endings=[];serial=0
    for segment in sorted(segments,key=lambda s:(s['start'],s['owner'])):
        while endings and endings[0][0]<=segment['start']+TOL:
            _,key=heapq.heappop(endings);active.pop(key,None)
        for other in active.values():
            if segment['owner']==other['owner'] or not boxes_overlap(segment['bounds'],other['bounds']):continue
            dynamic_tests+=1;time=collision_time(segment,other)
            if time is not None:
                collisions+=1
                if len(issues)<issue_limit:issues.append(dict(kind='body_body',a=segment['owner'],b=other['owner'],time=time,statuses=[segment['status'],other['status']]))
        active[serial]=segment;heapq.heappush(endings,(segment['end'],serial));serial+=1
    return dict(passed=not collisions and not continuity and not coverage and not surface_issues,collision_count=collisions,issues=issues,continuity_issues=continuity,mesh_coverage_issues=coverage,drivable_surface_issues=surface_issues,
        checked_trajectory_intervals=len(segments),static_narrow_tests=static_tests,dynamic_narrow_tests=dynamic_tests,
        stationary_or_service_intervals=int(sum(np.linalg.norm(s['velocity'])<1e-8 for s in segments)),
        scope='Independent exported 2-D convex body trajectories, including parked/service/return; continuous translation and conservative circumscribed rotation envelopes. Static concave building intersections use independent GEOS/Shapely. No 3-D articulated or wheel-steering validation.')
