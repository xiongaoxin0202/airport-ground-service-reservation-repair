"""Continuous-heading ground motion and exact geometric towing constraints.

The nominal path uses curvature-bounded G2 quintic joins.  The replay contract
is the exported dense linear position/shortest-angle interpolation.  Vehicle
steering is a kinematic research model, not an OEM limit or tire dynamics
certificate.  Default towing ports are declared engineering assumptions and
can be replaced by measured or source-verified attachment coordinates.
"""
from __future__ import annotations

from bisect import bisect_right
from functools import lru_cache
import math
import numpy as np
from numpy.polynomial import Polynomial


class MotionPlanningError(ValueError):
    """A requested route cannot satisfy the declared motion constraints."""


def angle_delta(a, b):
    return math.atan2(math.sin(b-a), math.cos(b-a))


def world_point(pose, local):
    """Y-up, +Z nose; local and returned point use [x,y,z]."""
    x, y, z = map(float, local)
    c, s = math.cos(pose['yaw']), math.sin(pose['yaw'])
    return [pose['x']+c*x+s*z, pose.get('y',0.)+y,
            pose['z']-s*x+c*z]


def _clean(points):
    pp=[]
    for point in points:
        if isinstance(point,dict):q=np.array([point['x'],point.get('z',point.get('y'))],float)
        else:q=np.array([point[0],point[-1]],float)
        if not np.isfinite(q).all():raise MotionPlanningError('Nonfinite path point')
        if not pp or np.linalg.norm(q-pp[-1])>1e-5:pp.append(q)
    # Remove only forward-collinear points. No hidden obstacle-avoiding detour
    # or route simplification is performed by the motion layer.
    changed=True
    while changed and len(pp)>2:
        changed=False;out=[pp[0]]
        for i in range(1,len(pp)-1):
            a,b=pp[i]-out[-1],pp[i+1]-pp[i]
            cross=a[0]*b[1]-a[1]*b[0]
            if abs(cross)<1e-8*np.linalg.norm(a)*np.linalg.norm(b) and a@b>0:
                changed=True;continue
            out.append(pp[i])
        out.append(pp[-1]);pp=out
    return pp


def _bezier_polynomial(control):
    """Convert degree-five Bezier coordinates into power polynomials."""
    t=Polynomial([0.,1.]);one=Polynomial([1.,-1.])
    polys=[]
    for axis in range(2):
        p=Polynomial([0.])
        for k in range(6):p+=float(control[k][axis])*math.comb(5,k)*(t**k)*(one**(5-k))
        polys.append(p)
    return tuple(polys)


def _curvature(polys,t):
    x,z=polys;dx,dz=x.deriv()(t),z.deriv()(t)
    ddx,ddz=x.deriv(2)(t),z.deriv(2)(t)
    speed=np.hypot(dx,dz)
    return (dz*ddx-dx*ddz)/np.maximum(speed,1e-12)**3


def _max_curvature(polys):
    """Find all real stationary candidates of squared curvature numerically.

    k^2=N^2/S^3, so nonzero extrema satisfy 2N'S-3NS'=0.
    Dense samples are an additional guard on polynomial-root conditioning.
    """
    x,z=polys;dx,dz=x.deriv(),z.deriv()
    numerator=dz*dx.deriv()-dx*dz.deriv()
    denominator=dx*dx+dz*dz
    critical=2*numerator.deriv()*denominator-3*numerator*denominator.deriv()
    candidates=[0.,1.]
    for root in critical.roots():
        if abs(root.imag)<1e-7 and 0.<root.real<1.:candidates.append(float(root.real))
    candidates.extend(np.linspace(0,1,1001))
    return float(np.max(np.abs(_curvature(polys,np.asarray(candidates)))))


@lru_cache(maxsize=2048)
def _unit_cut(turn_radians):
    """Required tangent cut for unit minimum turn radius."""
    angle=float(turn_radians);u=np.array([1.,0.]);v=np.array([math.cos(angle),math.sin(angle)])
    c=.30
    control=np.asarray([-u,(-1+c)*u,(-1+2*c)*u,(1-2*c)*v,(1-c)*v,v])
    return _max_curvature(_bezier_polynomial(control))*1.01


def _straight(a,b,step):
    distance=float(np.linalg.norm(b-a))
    if distance<1e-8:return []
    # At least a midpoint allows an actual rest-to-rest triangular profile.
    count=max(2,int(math.ceil(distance/step)))
    yaw=math.atan2(float(b[0]-a[0]),float(b[1]-a[1]))
    return [(a+(b-a)*u,yaw,0.) for u in np.linspace(0,1,count+1)]


def _curve(control,step):
    polys=_bezier_polynomial(control);x,z=polys
    dense_t=np.linspace(0,1,1001);dense=np.column_stack((x(dense_t),z(dense_t)))
    arc=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(dense,axis=0),axis=1))]
    count=max(4,int(math.ceil(arc[-1]/step)))
    tt=np.interp(np.linspace(0,arc[-1],count+1),arc,dense_t)
    yy=np.arctan2(x.deriv()(tt),z.deriv()(tt));kk=_curvature(polys,tt)
    return [(np.array([x(t),z(t)]),float(yaw),float(k)) for t,yaw,k in zip(tt,yy,kk)]


def path_geometry(points,min_turn_radius_m=25.,sample_step_m=1.5):
    """Round a polyline with exact-tangent, zero-end-curvature quintics.

    Returns [{x,z,yaw,travel_curvature_1pm,s_m}]. A tight route is rejected;
    neither a below-limit curve nor a stationary heading pivot is substituted.
    """
    radius=float(min_turn_radius_m);step=float(sample_step_m)
    if not math.isfinite(radius) or radius<=0 or not math.isfinite(step) or step<=0:
        raise MotionPlanningError('Turn radius and sample step must be finite and positive')
    pp=_clean(points)
    if len(pp)<2:raise MotionPlanningError('Motion requires at least two distinct points')
    lengths=[float(np.linalg.norm(b-a)) for a,b in zip(pp,pp[1:])]
    cut=[0.]*len(pp);controls={}
    for i in range(1,len(pp)-1):
        u=(pp[i]-pp[i-1])/lengths[i-1];v=(pp[i+1]-pp[i])/lengths[i]
        angle=math.acos(float(np.clip(u@v,-1.,1.)))
        if angle<1e-5:continue
        if angle>math.radians(165):raise MotionPlanningError(f'Path reverses at corner{i}; provide a finite-radius loop')
        distance=_unit_cut(round(angle,12))*radius
        cut[i]=distance;c=.30
        controls[i]=np.asarray([pp[i]-distance*u,
            pp[i]-(1-c)*distance*u,pp[i]-(1-2*c)*distance*u,
            pp[i]+(1-2*c)*distance*v,pp[i]+(1-c)*distance*v,
            pp[i]+distance*v])
    for i,length in enumerate(lengths):
        if cut[i]+cut[i+1]>=length-1e-4:
            raise MotionPlanningError(f'Turn-radius infeasible edge{i}: needs {cut[i]+cut[i+1]:.3f}m tangent space, has {length:.3f}m')
    raw=[];cursor=pp[0]
    for i in range(1,len(pp)-1):
        if i not in controls:continue
        control=controls[i];raw.extend(_straight(cursor,control[0],step));raw.extend(_curve(control,step));cursor=control[-1]
    raw.extend(_straight(cursor,pp[-1],step))
    out=[];distance=0.
    for point,yaw,curvature in raw:
        if out:
            ds=math.hypot(float(point[0])-out[-1]['x'],float(point[1])-out[-1]['z'])
            if ds<1e-6:
                # Boundary values agree geometrically; keep analytic curvature
                # for the outgoing primitive, which is zero at a G2 join.
                out[-1]['travel_curvature_1pm']=curvature;continue
            distance+=ds
        out.append(dict(x=float(point[0]),z=float(point[1]),yaw=yaw,
            travel_curvature_1pm=curvature,s_m=distance))
    if max(abs(p['travel_curvature_1pm']) for p in out)>1/radius+1e-7:
        raise MotionPlanningError('Rounded path violated its analytic curvature bound')
    return out


def build_motion(points,start_time=0.,speed_mps=5.,min_turn_radius_m=25.,initial_yaw=None,reverse=False,
                 *,wheelbase_m=12.,acceleration_mps2=.6,braking_mps2=.8,
                 max_lateral_acceleration_mps2=.8,max_steering_rate_radps=.20,
                 status='taxi',sample_step_m=1.5,heading_tolerance_deg=1.,
                 body_reference_offset_z_m=0.,start_speed_mps=0.,end_speed_mps=0.):
    """Return numerical kinematic samples with bounded curvature and timing.

    By default input points describe the mesh center; wheelbase steering then
    remains a declared center-path proxy. If body_reference_offset_z_m is set,
    input points describe the rear axle and the returned mesh center is that
    many meters forward of the axle. This explicit mode avoids silently
    confusing mesh-center and rear-axle trajectories.
    """
    speed=float(speed_mps);acc=float(acceleration_mps2);brake=float(braking_mps2)
    if min(speed,acc,brake,float(wheelbase_m),max_lateral_acceleration_mps2,max_steering_rate_radps)<=0:
        raise MotionPlanningError('Kinematic limits must be positive')
    if not all(math.isfinite(float(x)) for x in [speed,acc,brake,start_time,body_reference_offset_z_m]):
        raise MotionPlanningError('Nonfinite kinematic input')
    geometry=path_geometry(points,min_turn_radius_m,sample_step_m)
    sign=-1. if reverse else 1.
    for p in geometry:
        p['yaw']=p['yaw']+(math.pi if reverse else 0.)
        p['curvature_1pm']=sign*p['travel_curvature_1pm']
        p['steering_angle_rad']=math.atan(wheelbase_m*p['curvature_1pm'])
    if initial_yaw is not None and abs(angle_delta(float(initial_yaw),geometry[0]['yaw']))>math.radians(heading_tolerance_deg):
        raise MotionPlanningError('Initial heading differs from route tangent; provide an aligned route instead of a pivot')
    distances=np.diff([p['s_m'] for p in geometry]);kk=np.abs([p['travel_curvature_1pm'] for p in geometry])
    caps=np.minimum(speed,np.sqrt(max_lateral_acceleration_mps2/np.maximum(kk,1e-12)))
    steering=np.array([p['steering_angle_rad'] for p in geometry])
    for i,(ds,delta) in enumerate(zip(distances,np.abs(np.diff(steering)))):
        if delta>1e-10:
            cap=max_steering_rate_radps*ds/delta
            caps[i]=min(caps[i],cap);caps[i+1]=min(caps[i+1],cap)
    caps*=.995;velocity=caps.copy();velocity[0]=min(float(start_speed_mps),caps[0]);velocity[-1]=min(float(end_speed_mps),caps[-1])
    for i,ds in enumerate(distances):velocity[i+1]=min(velocity[i+1],math.sqrt(velocity[i]**2+2*acc*ds))
    for i in range(len(distances)-1,-1,-1):velocity[i]=min(velocity[i],math.sqrt(velocity[i+1]**2+2*brake*distances[i]))
    frames=[];time=float(start_time)
    for i,p in enumerate(geometry):
        if i:
            total=velocity[i-1]+velocity[i]
            if total<=1e-12:raise MotionPlanningError('Zero velocity across a nonzero segment')
            time+=2*distances[i-1]/total
        q=dict(t=time,x=p['x'],y=0.,z=p['z'],yaw=p['yaw'],status=status,
            speed_mps=float(velocity[i]),signed_speed_mps=float(sign*velocity[i]),
            curvature_1pm=p['curvature_1pm'],steering_angle_rad=p['steering_angle_rad'],
            s_m=p['s_m'],reference_speed_mps=float(velocity[i]))
        if body_reference_offset_z_m:
            q['rear_axle_x']=q['x'];q['rear_axle_z']=q['z']
            q['x']+=body_reference_offset_z_m*math.sin(q['yaw'])
            q['z']+=body_reference_offset_z_m*math.cos(q['yaw'])
            q['speed_mps']*=math.sqrt(1+(body_reference_offset_z_m*p['curvature_1pm'])**2)
            q['signed_speed_mps']=sign*q['speed_mps']
        frames.append(q)
    frames[0]['motion_contract']=dict(model='G2 quintic nominal path; dense linear-position and shortest-angle replay',
        min_turn_radius_m=float(min_turn_radius_m),reference='rear_axle' if body_reference_offset_z_m else 'mesh_center_kinematic_proxy',
        body_reference_offset_z_m=float(body_reference_offset_z_m),wheelbase_m=float(wheelbase_m),
        acceleration_mps2=acc,braking_mps2=brake,max_steering_rate_radps=max_steering_rate_radps,
        source='Engineering limits; not manufacturer-certified or tire dynamics')
    return frames


def interpolate_pose(frames,time):
    if not frames:raise MotionPlanningError('Empty trajectory')
    index=max(0,min(len(frames)-1,bisect_right([f['t'] for f in frames],time)-1))
    a=frames[index];b=frames[min(index+1,len(frames)-1)]
    u=max(0.,min(1.,(time-a['t'])/(b['t']-a['t']))) if b['t']>a['t'] else 0.
    return dict(x=a['x']+(b['x']-a['x'])*u,y=a.get('y',0.)+(b.get('y',0.)-a.get('y',0.))*u,
        z=a['z']+(b['z']-a['z'])*u,yaw=a['yaw']+angle_delta(a['yaw'],b['yaw'])*u,
        speed_mps=a.get('speed_mps',0.)+(b.get('speed_mps',0.)-a.get('speed_mps',0.))*u)


def make_towing_relation(aircraft_id,tug_id,aircraft_frames,aircraft_dimensions,tug_dimensions,
                        *,start=None,end=None,phase='pushback',towbar_length_m=None,
                        nose_gear_local=None,tug_hitch_local=None,wheelbase_m=None,
                        clearance_m=1.,max_nose_steering_deg=60.):
    """Create a link whose two attachment transforms remain exactly connected.

    Aircraft frames remain authoritative. The drawbar follows the nose-gear
    velocity direction for forward motion, represented as a steering offset;
    tug heading follows the resulting hitch path. Default towbar length clears
    the conservative projected nose, which can exceed an actual OEM towbar.
    """
    if len(aircraft_frames)<2:raise MotionPlanningError('Towing needs a moving aircraft trajectory')
    length=float(aircraft_dimensions['length']);tug_length=float(tug_dimensions['length'])
    gear=list(nose_gear_local or [0.,.55,.34*length])
    hitch=list(tug_hitch_local or [0.,.55,-tug_length/2])
    bar=float(towbar_length_m if towbar_length_m is not None else max(6.,length/2-gear[2]+clearance_m))
    if bar<=abs(hitch[1]-gear[1]):raise MotionPlanningError('Towbar is too short for attachment height difference')
    wheelbase=float(wheelbase_m or .34*length)
    lo=float(aircraft_frames[0]['t'] if start is None else start)
    hi=float(aircraft_frames[-1]['t'] if end is None else end)
    if not lo<hi:raise MotionPlanningError('Invalid tow relation interval')
    articulation=[];hitch_positions=[]
    for f in aircraft_frames:
        steer=math.atan(wheelbase*float(f.get('curvature_1pm',0.)))
        if abs(steer)>math.radians(max_nose_steering_deg)+1e-8:
            raise MotionPlanningError('Tow path exceeds configured nose steering limit')
        psi=f['yaw']+steer;nose=world_point(f,gear)
        horizontal=math.sqrt(bar*bar-(hitch[1]-gear[1])**2)
        end_point=np.array([nose[0]+horizontal*math.sin(psi),nose[2]+horizontal*math.cos(psi)])
        articulation.append(dict(t=float(f['t']),drawbar_yaw_offset_rad=steer,tug_yaw_offset_rad=0.))
        hitch_positions.append(end_point)
    # Derive rear-hitch tangent, preserving forward-facing tug orientation
    # during reverse push. This is inverse kinematics, not force simulation.
    for i,f in enumerate(aircraft_frames):
        a=max(0,i-1);b=min(len(aircraft_frames)-1,i+1)
        delta=hitch_positions[b]-hitch_positions[a]
        if np.linalg.norm(delta)>1e-7:
            travel=math.atan2(float(delta[0]),float(delta[1]))
            is_reverse=f.get('signed_speed_mps',1.)<0
            if f.get('speed_mps',0.)<1e-8:
                nearby=aircraft_frames[min(i+1,len(aircraft_frames)-2)]
                is_reverse=nearby.get('signed_speed_mps',1.)<0
            body_yaw=travel+(math.pi if is_reverse else 0.)
            articulation[i]['tug_yaw_offset_rad']=angle_delta(f['yaw'],body_yaw)
    relation=dict(id=f'tow:{aircraft_id}:{tug_id}:{lo:.3f}',aircraft_id=aircraft_id,tug_id=tug_id,
        start=lo,end=hi,phase=phase,nose_gear_local=gear,tug_hitch_local=hitch,
        towbar_length_m=bar,articulation_keyframes=articulation,
        aircraft_dimensions=dict(aircraft_dimensions),tug_dimensions=dict(tug_dimensions),
        max_nose_steering_deg=float(max_nose_steering_deg),
        attachment_provenance='Explicit caller ports' if nose_gear_local is not None else 'Engineering nosegear=.34*mesh length; not measured OEM attachment',
        towbar_provenance='Explicit caller length' if towbar_length_m is not None else 'Research length sufficient to clear conservative projected aircraft nose',
        kinematic_scope='Inverse geometric hitch coupling; not force, tire-load, structural or OEM towing certification',
        required_interlocks=['aircraft_brake_set_before_attach','steering_bypass_confirmed','towbar_pin_locked','brake_operator_clearance','stand_equipment_clear','aircraft_brake_set_before_detach'])
    return relation


def _articulation_at(relation,time):
    frames=relation.get('articulation_keyframes',[])
    if not frames:return 0.,0.
    index=max(0,min(len(frames)-1,bisect_right([f['t'] for f in frames],time)-1))
    a=frames[index];b=frames[min(index+1,len(frames)-1)]
    u=max(0.,min(1.,(time-a['t'])/(b['t']-a['t']))) if b['t']>a['t'] else 0.
    return tuple(a.get(key,0.)+angle_delta(a.get(key,0.),b.get(key,0.))*u for key in ['drawbar_yaw_offset_rad','tug_yaw_offset_rad'])


def derive_tug_pose(aircraft_pose,relation,time):
    """Exact transform used by Python and the frontend between keyframes."""
    drawbar,tug_offset=_articulation_at(relation,time)
    psi=aircraft_pose['yaw']+drawbar;yaw=aircraft_pose['yaw']+tug_offset
    gear=relation['nose_gear_local'];local_hitch=relation['tug_hitch_local']
    nose=world_point(aircraft_pose,gear);dy=local_hitch[1]-gear[1]
    bar=relation['towbar_length_m'];horizontal=math.sqrt(max(0.,bar*bar-dy*dy))
    end=[nose[0]+horizontal*math.sin(psi),nose[1]+dy,nose[2]+horizontal*math.cos(psi)]
    rotation=world_point(dict(x=0.,y=0.,z=0.,yaw=yaw),local_hitch)
    pose=dict(x=end[0]-rotation[0],y=end[1]-rotation[1],z=end[2]-rotation[2],yaw=yaw)
    hitch=world_point(pose,local_hitch)
    pose.update(pin_world=nose,hitch_world=hitch,towbar_error_m=abs(math.dist(nose,hitch)-bar),
        drawbar_yaw_offset_rad=drawbar,tug_yaw_offset_rad=tug_offset)
    return pose


def coupled_tug_frames(aircraft_frames,relation,status=None):
    out=[]
    for frame in aircraft_frames:
        p=derive_tug_pose(frame,relation,frame['t'])
        out.append(dict(t=frame['t'],x=p['x'],y=p['y'],z=p['z'],yaw=p['yaw'],
            status=status or relation['phase'],parent_aircraft_id=relation['aircraft_id'],
            towing_relation_id=relation['id']))
    return out


def connector_geometry(aircraft_pose,vehicle_pose,aircraft_port_local,vehicle_port_local,
                       *,kind='hose',max_length_m=20.,samples=12,slack_m=.25):
    """Numerical endpoint-bound service connector, suitable for 3-D replay.

    Port coordinates must be provided by the caller. This function never
    invents an attachment position or claims mechanical certification.
    """
    start=world_point(vehicle_pose,vehicle_port_local);end=world_point(aircraft_pose,aircraft_port_local)
    chord=math.dist(start,end)
    if chord>max_length_m+1e-7:raise MotionPlanningError('Service connector exceeds declared reach')
    if samples<2:raise MotionPlanningError('Connector needs at least two samples')
    points=[]
    for u in np.linspace(0,1,int(samples)):
        q=[a+(b-a)*float(u) for a,b in zip(start,end)]
        if kind in ['hose','cable']:q[1]=max(.08,q[1]-slack_m*math.sin(math.pi*float(u)))
        points.append(q)
    points[0]=start;points[-1]=end
    length=sum(math.dist(a,b) for a,b in zip(points,points[1:]))
    if length>max_length_m+1e-6:raise MotionPlanningError('Slack connector exceeds declared total length')
    return dict(kind=kind,points=points,vehicle_endpoint=start,aircraft_endpoint=end,
        chord_length_m=chord,polyline_length_m=length,max_length_m=float(max_length_m))


def validate_stationary_connection(aircraft_pose,vehicle_pose,aircraft_port_local,vehicle_port_local,*,max_length_m):
    if max(abs(aircraft_pose.get('speed_mps',0.)),abs(vehicle_pose.get('speed_mps',0.)))>1e-5:
        raise MotionPlanningError('Service equipment may connect only while both bodies are stationary')
    a=world_point(aircraft_pose,aircraft_port_local);b=world_point(vehicle_pose,vehicle_port_local)
    if math.dist(a,b)>max_length_m:raise MotionPlanningError('Service connection out of reach')
    return True

