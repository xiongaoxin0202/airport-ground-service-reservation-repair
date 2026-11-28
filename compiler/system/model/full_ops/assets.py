"""Source-triangle collision layers and explicit inferred service contacts.

All node transforms in the actual displayed GLB are applied before geometric
queries. A contact lies on a source triangle; its operational meaning remains
an engineering inference, never an OEM attachment identification. Low layers
retain unions of clipped triangle projections rather than filling a whole
aircraft convex hull and erasing all underwing free space.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math
import numpy as np
from body_audit import Polygon,make_valid,unary_union
import trimesh

ROOT=Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def _catalog():
    return {x['id']:x for x in json.loads((ROOT/'configs/aircraft_catalog.json').read_text(encoding='utf8'))['aircraft']}


@lru_cache(maxsize=1)
def _manifest():
    return json.loads((ROOT/'web/assets/aircraft/manifest.json').read_text(encoding='utf8'))['aircraft']


def aircraft_spec(type_id):
    if type_id not in _catalog():raise ValueError('Unknown aircraft source type: '+str(type_id))
    return copy.deepcopy(_catalog()[type_id])


@lru_cache(maxsize=64)
def source_mesh(type_id):
    """A read-only cached world-normalized mesh with every GLB node transform."""
    meta=_manifest()[type_id];path=ROOT/'web/assets/aircraft'/meta['file']
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    if meta.get('sha256') and digest!=meta['sha256']:raise ValueError('Aircraft source mesh SHA mismatch: '+type_id)
    loaded=trimesh.load(path,force='scene',process=False,skip_materials=True)
    meshes=[]
    if isinstance(loaded,trimesh.Trimesh):meshes=[loaded]
    else:
        for node in loaded.graph.nodes_geometry:
            transform,name=loaded.graph[node];geometry=loaded.geometry[name]
            if not isinstance(geometry,trimesh.Trimesh):continue
            mesh=geometry.copy();mesh.apply_transform(transform);meshes.append(mesh)
    if not meshes:raise ValueError('No source triangles for '+type_id)
    mesh=trimesh.util.concatenate(meshes)
    if not np.isfinite(mesh.vertices).all():raise ValueError('Nonfinite source coordinates')
    return mesh


def source_metadata(type_id):
    mesh=source_mesh(type_id);meta=_manifest()[type_id]
    return dict(type_id=type_id,glb_file=meta['file'],glb_sha256=meta.get('sha256'),
        vertices=len(mesh.vertices),triangles=len(mesh.faces),bounds_m=mesh.bounds.tolist(),
        transform_scope='Every GLB node-to-world transform applied before queries',
        coordinate_scope='Meters; Y up; +Z nose; local mesh bounds centered horizontally')


def _clip_below(triangle,height):
    result=[]
    for a,b in zip(triangle,np.roll(triangle,-1,axis=0)):
        ina,inb=a[1]<=height+1e-10,b[1]<=height+1e-10
        if ina:result.append(a)
        if ina!=inb:
            fraction=(height-a[1])/(b[1]-a[1]);result.append(a+(b-a)*fraction)
    return result


@lru_cache(maxsize=256)
def low_aircraft_shape(type_id,height_m):
    """Union of horizontal projections of source faces at or below height_m.

    The caller adds its chosen GSE clearance to height_m. This is a source
    surface layer; non-watertight community meshes are not certified solids.
    Returned Shapely geometry is immutable and can be safely reused.
    """
    height=float(height_m)
    if not math.isfinite(height) or height<0:raise ValueError('Layer height must be finite and nonnegative')
    mesh=source_mesh(type_id);polygons=[]
    for triangle in mesh.triangles:
        if triangle[:,1].min()>height+1e-9:continue
        clipped=_clip_below(triangle,height)
        if len(clipped)<3:continue
        points=np.array(clipped)[:,[0,2]];poly=Polygon(points)
        if not poly.is_valid:poly=make_valid(poly)
        if poly.area>1e-10:polygons.append(poly)
    if not polygons:return Polygon()
    return unary_union(polygons)


def _x_ray_intersections(triangles,y,z):
    """Intersect all nonparallel source triangles with the infinite X ray."""
    aa=triangles[:,0];u=triangles[:,1]-aa;v=triangles[:,2]-aa
    determinant=u[:,1]*v[:,2]-u[:,2]*v[:,1]
    valid=np.abs(determinant)>1e-11;index=np.flatnonzero(valid)
    if not len(index):return []
    uv=u[index];vv=v[index];a=aa[index];den=determinant[index]
    b1=((y-a[:,1])*vv[:,2]-(z-a[:,2])*vv[:,1])/den
    b2=(uv[:,1]*(z-a[:,2])-uv[:,2]*(y-a[:,1]))/den
    keep=(b1>=-1e-8)&(b2>=-1e-8)&(b1+b2<=1+1e-8)
    out=[]
    for k in np.flatnonzero(keep):
        face=int(index[k]);x=float(a[k,0]+b1[k]*uv[k,0]+b2[k]*vv[k,0])
        out.append((x,face,[float(1-b1[k]-b2[k]),float(b1[k]),float(b2[k])]))
    return out


def _surface_port(type_id,name,side,z_fraction,y_fraction):
    mesh=source_mesh(type_id);spec=_catalog()[type_id];length=spec['length_m'];height=spec['height_m']
    requested_y=y_fraction*height;requested_z=z_fraction*length
    candidates=[]
    for dz in [0.,.015,-.015,.03,-.03,.06,-.06]:
        for dy in [0.,.025,-.025,.05,-.05,.10,-.10,.16,-.16]:
            y=max(.10,requested_y+dy*height);z=requested_z+dz*length
            hits=_x_ray_intersections(mesh.triangles,y,z)
            if not hits:continue
            # The outermost hit on the specified side, not a point somewhere
            # in the empty volume of the triangle bounding box.
            x,face,bary=(max(hits,key=lambda q:q[0]) if side>0 else min(hits,key=lambda q:q[0]))
            if side*x<0:continue
            score=abs(dz)*2+abs(dy)
            candidates.append((score,abs(x),x,y,z,face,bary))
            if score==0:break
        if candidates and candidates[0][0]==0:break
    if not candidates:raise ValueError(f'Cannot infer source surface section for {type_id}:{name}')
    _,_,x,y,z,face,bary=min(candidates,key=lambda q:(q[0],-q[1]))
    normal=mesh.face_normals[face].copy()
    if normal[0]*side<0:normal=-normal
    return dict(x=x,y=float(y),z=float(z),source_triangle=face,barycentric=bary,
        normal=[float(q) for q in normal],role=name,provenance='inferred_not_OEM',
        geometric_evidence='Outermost source-triangle intersection along '+('positive' if side>0 else 'negative')+' X',
        requested_section=dict(y=requested_y,z=requested_z),
        semantic_limit='Role and section are engineering inference; actual manufacturer port is not identified')


def _nose_gear(type_id):
    mesh=source_mesh(type_id);length=_catalog()[type_id]['length_m'];height=_catalog()[type_id]['height_m']
    triangles=mesh.triangles
    # A lower-forward source mesh region is selected, avoiding the fuselage
    # bounding box. This locates a visible gear surface, not a certified pin.
    cutoff=min(1.8,.19*height)
    selected=np.flatnonzero((triangles[:,:,1].min(axis=1)<=cutoff)&(triangles[:,:,2].mean(axis=1)>.12*length))
    if not len(selected):selected=np.flatnonzero(triangles[:,:,1].min(axis=1)<=cutoff)
    if not len(selected):raise ValueError('No low source surface for inferred nose gear')
    target=np.array([[0.,min(.65,cutoff*.6),.34*length]])
    subset=trimesh.Trimesh(vertices=mesh.vertices,faces=mesh.faces[selected],process=False)
    points,distance,faces=trimesh.proximity.closest_point_naive(subset,target)
    point=points[0];source_face=int(selected[int(faces[0])]);tri=triangles[source_face]
    bary=trimesh.triangles.points_to_barycentric(tri[None,:,:],point[None,:])[0]
    return dict(x=float(point[0]),y=float(point[1]),z=float(point[2]),source_triangle=source_face,
        barycentric=[float(v) for v in bary],normal=[float(v) for v in mesh.face_normals[source_face]],
        role='nose_gear',provenance='inferred_not_OEM',
        geometric_evidence='Closest point on actual lower-forward source triangle',
        semantic_limit='Visible lower-forward gear surface inference; not an identified manufacturer tow fitting')


@lru_cache(maxsize=64)
def _ports(type_id):
    ports={
        'door_left':_surface_port(type_id,'door_left',-1,.28,.28),
        'cargo_right':_surface_port(type_id,'cargo_right',1,.22,.18),
        'catering_right':_surface_port(type_id,'catering_right',1,.29,.28),
        'fuel_right':_wing_port(type_id),
        'water_right':_surface_port(type_id,'water_right',1,-.27,.18),
        'nose_gear':_nose_gear(type_id)}
    return ports

def _wing_port(type_id):
    mesh=source_mesh(type_id);spec=_catalog()[type_id];tri=mesh.triangles;center=tri.mean(axis=1)
    span=spec['span_m'];length=spec['length_m'];height=spec['height_m']
    mask=(center[:,0]>.13*span)&(center[:,0]<.46*span)&(center[:,2]>-.30*length)&(center[:,2]<.08*length)&(center[:,1]>1.)&(center[:,1]<.48*height)&(mesh.face_normals[:,1]<-.15)
    selected=np.flatnonzero(mask)
    if not len(selected):raise ValueError('No lower-right wing source section for inferred fuel contact: '+type_id)
    target=np.array([[.27*span,.24*height,-.08*length]])
    subset=trimesh.Trimesh(vertices=mesh.vertices,faces=mesh.faces[selected],process=False)
    points,_,faces=trimesh.proximity.closest_point_naive(subset,target);point=points[0];face=int(selected[int(faces[0])])
    bary=trimesh.triangles.points_to_barycentric(tri[face][None,:,:],point[None,:])[0]
    return dict(x=float(point[0]),y=float(point[1]),z=float(point[2]),source_triangle=face,barycentric=[float(x) for x in bary],normal=[float(x) for x in mesh.face_normals[face]],role='fuel_right',provenance='inferred_not_OEM',geometric_evidence='Closest point on actual lower right-wing source triangles',semantic_limit='Wing-side research connection; actual manufacturer fuel receptacle not identified')


def aircraft_ports(type_id):
    return copy.deepcopy(_ports(type_id))


def surface_distance(type_id,point):
    """Independent source proximity measurement for tests and inspection."""
    mesh=source_mesh(type_id);_,distance,_=trimesh.proximity.closest_point_naive(mesh,np.asarray([point],float))
    return float(distance[0])

