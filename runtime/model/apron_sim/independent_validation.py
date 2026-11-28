"""Independent, export-only verification for synthetic apron execution traces.

This module deliberately imports neither the engine, router, nor its auditor.
It checks a stronger contract than hash equality: registered resources, physical
route endpoints and graph links, task/flight causality, exported event replay,
capacities, nonpreemptive outage admission, and continuous moving-point distance.
It does not validate real airports, stationary-body clearance, or swept bodies.
"""
from __future__ import annotations

from collections import defaultdict
import math

TOL = 1e-7


def _close(a, b):
    return math.isfinite(float(a)) and math.isfinite(float(b)) and abs(a-b) <= TOL


def _overlap(a, b):
    return max(a['start'], b['start']) < min(a['end'], b['end'])-TOL


def _distance(a, b):
    lo, hi = max(a['start'], b['start']), min(a['end'], b['end'])
    if hi <= lo+TOL:
        return None
    velocities = []
    for s in (a, b):
        dt = s['end']-s['start']
        vx, vy = (s['x1']-s['x0'])/dt, (s['y1']-s['y0'])/dt
        velocities.append((s['x0']+vx*(lo-s['start']), s['y0']+vy*(lo-s['start']), vx, vy))
    ax, ay, avx, avy = velocities[0]
    bx, by, bvx, bvy = velocities[1]
    rx, ry, vx, vy = ax-bx, ay-by, avx-bvx, avy-bvy
    vv = vx*vx+vy*vy
    dt = min(hi-lo, max(0., -(rx*vx+ry*vy)/vv)) if vv else 0.
    return math.hypot(rx+vx*dt, ry+vy*dt), lo+dt


def validate_run(result: dict, *, expect_safe: bool = True, geometry: bool = True,
                 issue_limit: int = 100) -> dict:
    """Verify semantic exports without executing any production transition.

    Complete traces are required. Assignments extending beyond the observation
    horizon are permitted; replay compares only events actually committed.
    The geometry oracle covers moving point centres, never parked equipment.
    """
    issues, counts, failure_categories = [], defaultdict(int), set()

    def issue(code, category='integrity', **context):
        counts[code] += 1
        failure_categories.add(category)
        if len(issues) < issue_limit:
            issues.append(dict(code=code, category=category, **context))

    def inventory(name, items):
        values = {str(x['id']): x for x in items}
        if len(values) != len(items):
            issue('duplicate_'+name+'_id')
        return values

    tasks = inventory('task', result.get('tasks', []))
    flights = inventory('flight', result.get('flights', []))
    vehicles = inventory('vehicle', result.get('vehicles', []))
    crews = inventory('crew', result.get('crews', []))
    assignments = inventory('assignment', result.get('assignments', []))
    network = result.get('network', {})
    nodes, edges, stand_nodes = (network.get(k, {}) for k in ('nodes', 'edges', 'stand_nodes'))
    links = {frozenset((e.get('a'), e.get('b'))): rid for rid, e in edges.items()}
    booked_by_assignment = defaultdict(list)
    for interval in result.get('reservations', []):
        booked_by_assignment[str(interval.get('assignment_id'))].append(interval)
    config = result.get('config', {})
    horizon = config.get('horizon_seconds', math.inf)
    bytask, byvehicle, bycrew, motion = {}, defaultdict(list), defaultdict(list), []
    all_stand, staging = [], []
    for aid, a in assignments.items():
        tid, vid, cid = str(a['task_id']), str(a['vehicle_id']), str(a['crew_id'])
        if tid not in tasks:
            issue('unknown_assignment_task', assignment_id=aid)
            continue
        task = tasks[tid]
        if tid in bytask:
            issue('task_assigned_twice', task_id=tid)
        bytask[tid] = a
        if vid not in vehicles:
            issue('unknown_vehicle', assignment_id=aid, vehicle_id=vid)
        elif vehicles[vid].get('vehicle_type') != task.get('vehicle_type'):
            issue('registered_vehicle_type', 'safety', assignment_id=aid)
        if cid not in crews:
            issue('unknown_crew', assignment_id=aid, crew_id=cid)
        elif crews[cid].get('crew_type') != task.get('vehicle_type'):
            issue('registered_crew_type', 'safety', assignment_id=aid)
        if a.get('vehicle_type') != task.get('vehicle_type'):
            issue('assignment_vehicle_type', 'safety', assignment_id=aid)
        fid = str(task['flight_id'])
        if fid not in flights or a.get('flight_id') != task.get('flight_id'):
            issue('assignment_flight_identity', assignment_id=aid)
        if a.get('stand_id') != task.get('stand_id'):
            issue('assignment_stand_identity', assignment_id=aid)
        dispatch, start, end, completion = (a[k] for k in ('dispatch_time', 'service_start', 'service_end', 'completion_time'))
        if not all(math.isfinite(x) for x in (dispatch, start, end, completion)):
            issue('nonfinite_assignment_time', assignment_id=aid)
            continue
        if not 0 <= dispatch <= start < end <= completion:
            issue('assignment_time_order', assignment_id=aid)
        if dispatch < task.get('release', 0)-TOL:
            issue('dispatch_before_release', 'safety', assignment_id=aid)
        if not _close(end-start, task['duration']):
            issue('service_duration', assignment_id=aid)
        if 'reservation_duration' in task and task['duration'] > task['reservation_duration']+TOL:
            issue('service_exceeds_declared_bound', 'safety', assignment_id=aid)
        if a.get('planned_service_end', end) < end-TOL:
            issue('completion_exceeds_plan', 'safety', assignment_id=aid)
        for window in vehicles.get(vid, {}).get('outage_windows', []):
            lo, hi = (window['start'], window['end']) if isinstance(window, dict) else window
            if lo <= dispatch < hi:
                issue('dispatch_during_outage', 'safety', assignment_id=aid, window=[lo, hi])
        byvehicle[vid].append(a)
        bycrew[cid].append(a)
        source = a.get('source_node')
        target = a.get('target_node', stand_nodes.get(task.get('stand_id')))
        if target != stand_nodes.get(task.get('stand_id')):
            issue('wrong_task_destination', assignment_id=aid)
        route = a.get('route_segments', [])
        previous = None
        distance_sum = 0.
        for index, segment in enumerate(route):
            s = dict(segment, assignment_id=aid, vehicle_id=vid)
            duration = s['end']-s['start']
            if duration <= 0:
                issue('nonpositive_motion_time', assignment_id=aid, segment=index)
                continue
            if s['start'] < a.get('departure_time', dispatch)-TOL or s['end'] > start+TOL:
                issue('motion_outside_trip_window', assignment_id=aid, segment=index)
            origin, destination = s.get('source_node'), s.get('target_node')
            if origin not in nodes or destination not in nodes:
                issue('unknown_route_node', assignment_id=aid, segment=index)
            else:
                for node, suffix in ((origin, '0'), (destination, '1')):
                    if not (_close(s['x'+suffix], nodes[node]['x']) and _close(s['y'+suffix], nodes[node]['y'])):
                        issue('route_coordinate_node_mismatch', assignment_id=aid, segment=index, node=node)
                if config.get('fidelity', 'full') == 'full':
                    expected_edge = links.get(frozenset((origin, destination)))
                    if expected_edge is None:
                        issue('route_uses_missing_edge', assignment_id=aid, segment=index)
                    elif s.get('resource_id') != expected_edge:
                        issue('route_edge_resource_identity', assignment_id=aid, segment=index)
                    if expected_edge is not None and not any(x['resource_id'] == expected_edge and x['start'] <= s['start']+TOL and x['end'] >= s['end']-TOL for x in booked_by_assignment[aid]):
                        issue('unreserved_road_motion', 'safety', assignment_id=aid, segment=index)
            distance = math.hypot(s['x1']-s['x0'], s['y1']-s['y0'])
            distance_sum += distance
            if not _close(distance, s['distance_m']):
                issue('route_distance', assignment_id=aid, segment=index)
            speed = vehicles.get(vid, {}).get('speed_mps', math.inf)*config.get('visibility_speed_factor', 1.)
            if distance/duration > speed+TOL:
                issue('speed_limit', 'safety', assignment_id=aid, segment=index)
            if previous is not None:
                if not _close(s['start'], previous['end']):
                    issue('route_time_discontinuity', assignment_id=aid, segment=index)
                if not (_close(s['x0'], previous['x1']) and _close(s['y0'], previous['y1'])):
                    issue('route_spatial_discontinuity', assignment_id=aid, segment=index)
            previous = s
            motion.append(s)
        if route:
            if source is not None and route[0].get('source_node') != source:
                issue('route_source_disagrees', assignment_id=aid)
            if route[-1].get('target_node') != target:
                issue('route_target_disagrees', assignment_id=aid)
        elif source is not None and source != target:
            issue('missing_required_route', assignment_id=aid)
        if not _close(distance_sum, a.get('distance_m', distance_sum)):
            issue('assignment_distance', assignment_id=aid)
        for interval in a.get('stand_reservations', []):
            all_stand.append(dict(interval, assignment_id=aid))
        for zone in task.get('zones', []):
            resource = f"stand:{task['stand_id']}:{zone}"
            if not any(x['resource_id'] == resource and x['start'] <= start+TOL and x['end'] >= end-TOL for x in a.get('stand_reservations', [])):
                issue('unreserved_service_zone', 'safety', assignment_id=aid, resource_id=resource)
        for interval in a.get('staging_reservations', []):
            staging.append(dict(interval, assignment_id=aid))
            rid = str(interval['resource_id'])
            try:
                prefix, slot_text = rid.rsplit(':', 1)
                origin = prefix.removeprefix('staging:')
                slot = int(slot_text)
                capacity = config.get('depot_staging_slots', len(vehicles)) if origin == network.get('depot_node', 'depot') else config.get('staging_slots_per_origin', 1)
                if not rid.startswith('staging:') or slot < 0 or slot >= capacity:
                    issue('staging_slot_out_of_range', 'safety', assignment_id=aid, resource_id=rid)
                if source is not None and origin != source:
                    issue('staging_origin_mismatch', assignment_id=aid)
            except (ValueError, TypeError):
                issue('invalid_staging_slot_identity', assignment_id=aid)
            if not (_close(interval['start'], dispatch) and _close(interval['end'], a.get('departure_time', dispatch))):
                issue('staging_interval_mismatch', assignment_id=aid)
        if 'staging_reservations' in a and a.get('departure_time', dispatch) > dispatch+TOL and not a['staging_reservations']:
            issue('unreserved_dispatch_staging', 'safety', assignment_id=aid)
    for tid, a in bytask.items():
        for parent in tasks[tid].get('predecessors', []):
            if parent not in bytask:
                issue('missing_predecessor_assignment', 'safety', task_id=tid, predecessor=parent)
            elif a['dispatch_time'] < bytask[parent]['service_end']-TOL:
                issue('dispatch_before_predecessor_completion', 'safety', task_id=tid, predecessor=parent)
    for kind, grouped in (('vehicle', byvehicle), ('crew', bycrew)):
        for rid, items in grouped.items():
            previous = None
            for a in sorted(items, key=lambda a: (a['dispatch_time'], a['id'])):
                if previous is not None and a['dispatch_time'] < previous['completion_time']-TOL:
                    issue(kind+'_double_booked', 'safety', resource_id=rid)
                if kind == 'vehicle':
                    expected = (previous.get('completion_node', previous.get('target_node', stand_nodes.get(previous['stand_id'])))
                                if previous is not None else vehicles.get(rid, {}).get('node'))
                    route = a.get('route_segments', [])
                    actual_source = a.get('source_node', route[0].get('source_node') if route else stand_nodes.get(a['stand_id']))
                    if expected is not None and actual_source != expected:
                        issue('vehicle_origin_teleport', assignment_id=a['id'], expected=expected, actual=actual_source)
                previous = a

    def calendar(intervals, kind, capacity=1):
        grouped = defaultdict(list)
        for interval in intervals:
            if interval['end'] < interval['start']:
                issue(kind+'_negative_interval')
            if interval['end'] > interval['start']:
                grouped[interval['resource_id']].append(interval)
        for rid, items in grouped.items():
            events = sorted([(x['start'], 1, x.get('assignment_id')) for x in items]+
                            [(x['end'], -1, x.get('assignment_id')) for x in items], key=lambda x: (x[0], x[1]))
            # Merge overlapping intervals belonging to the same assignment:
            # a route can reserve an incident node twice without using two units.
            active = defaultdict(int)
            limit = capacity(rid) if callable(capacity) else capacity
            exceeded = False
            for time, sign, aid in events:
                active[aid] += sign
                occupancy = sum(v > 0 for v in active.values())
                if occupancy > limit and not exceeded:
                    issue(kind+'_capacity', 'safety', resource_id=rid, time=time, occupancy=occupancy, capacity=limit)
                    exceeded = True
    calendar(all_stand, 'stand_zone')
    calendar([x for x in result.get('reservations', []) if not str(x.get('resource_id', '')).startswith('staging:')], 'reservation')
    # Each staging resource is an explicit physical slot, not the whole origin.
    calendar(staging, 'staging', 1)

    # Independently replay actual event exports; no supplied state hash is trusted.
    event_assignments, task_replay = {}, {tid: dict(status='pending') for tid in tasks}
    flight_replay = {fid: dict(status='scheduled', on_block=None, departure=None) for fid in flights}
    stand_owners, waiting = {}, defaultdict(list)
    seen, previous_key = set(), None
    for event in result.get('events', []):
        now = event.get('time_tick', event.get('time'))
        key = (now, event.get('priority', 0), event.get('entity_id', ''), event.get('event_id', ''))
        if previous_key is not None and key <= previous_key:
            issue('event_total_order')
        previous_key = key
        identity = event.get('event_id')
        if identity in seen:
            issue('duplicate_event_id')
        seen.add(identity)
        kind, payload = event.get('type', event.get('event_type')), event.get('payload', {})
        a = payload.get('assignment')
        if a is not None:
            if a['id'] in event_assignments:
                issue('duplicate_assignment_event')
            event_assignments[a['id']] = a
            tid = a['task_id']
            if tid in task_replay:
                task_replay[tid].update(status='assigned', assignment_id=a['id'])
            if not _close(a['dispatch_time'], now):
                issue('dispatch_event_time', assignment_id=a['id'])
            fid = a['flight_id']
            if flight_replay.get(fid, {}).get('status') != 'on_stand':
                issue('dispatch_without_admitted_aircraft', 'safety', assignment_id=a['id'])
        if kind == 'arrival':
            fid = payload['flight_id']
            if fid not in flights:
                issue('unknown_arrival_flight')
                continue
            if not _close(now, flights[fid]['arrival']):
                issue('arrival_event_time', flight_id=fid)
            stand = flights[fid]['stand_id']
            if stand in stand_owners:
                waiting[stand].append(fid)
                flight_replay[fid]['status'] = 'waiting_stand'
            else:
                stand_owners[stand] = fid
                flight_replay[fid].update(status='on_stand', on_block=now)
        elif kind in ('service_start', 'service_end'):
            tid = payload['task_id']
            if tid not in task_replay:
                issue('unknown_service_task')
                continue
            expected_status = 'assigned' if kind == 'service_start' else 'running'
            if task_replay[tid]['status'] != expected_status:
                issue('task_event_transition', task_id=tid)
            a = bytask.get(tid)
            if a is None or not _close(now, a[kind]):
                issue('service_event_time', task_id=tid)
            task_replay[tid].update(status='running' if kind == 'service_start' else 'completed', **{kind: now})
        elif kind == 'departure':
            fid = payload['flight_id']
            if fid not in flights:
                issue('unknown_departure_flight')
                continue
            stand = flights[fid]['stand_id']
            if stand_owners.get(stand) != fid:
                issue('departure_without_stand_ownership', 'safety', flight_id=fid)
            own_tasks = [t for t, task in tasks.items() if task['flight_id'] == fid]
            if any(task_replay[t]['status'] != 'completed' for t in own_tasks):
                issue('premature_aircraft_departure', 'safety', flight_id=fid)
            flight_replay[fid].update(status='departed', departure=now)
            stand_owners.pop(stand, None)
            if waiting[stand]:
                nxt = min(waiting[stand], key=lambda f: (flights[f]['arrival'], f))
                waiting[stand].remove(nxt)
                stand_owners[stand] = nxt
                flight_replay[nxt].update(status='on_stand', on_block=now)
    if not result.get('events'):
        issue('missing_event_trace')
    if event_assignments != assignments:
        issue('assignment_event_inventory')
    final = result.get('final_state', {})
    if task_replay != final.get('tasks', {}):
        issue('task_final_semantic_replay')
    if flight_replay != final.get('flights', {}):
        issue('flight_final_semantic_replay')
    if stand_owners != final.get('stand_owner', {}):
        issue('stand_final_semantic_replay')
    expected_waiting = {k: v for k, v in waiting.items() if v}
    if expected_waiting != final.get('waiting', {}):
        issue('stand_waiting_semantic_replay')
    for tid, a in bytask.items():
        fid = tasks[tid]['flight_id']
        on_block = flight_replay.get(fid, {}).get('on_block')
        if on_block is None or a['dispatch_time'] < on_block-TOL:
            issue('dispatch_before_on_block', 'safety', task_id=tid)

    minimum = math.inf
    pairs = 0
    if geometry:
        active = []
        clearance = result.get('model', {}).get('minimum_separation_m', 0.)
        for s in sorted(motion, key=lambda x: (x['start'], x['end'], x['assignment_id'])):
            active = [a for a in active if a['end'] > s['start']+TOL]
            for a in active:
                if a['vehicle_id'] == s['vehicle_id']:
                    continue
                closest = _distance(a, s)
                if closest is None:
                    continue
                pairs += 1
                distance, time = closest
                minimum = min(minimum, distance)
                if distance < max(clearance-TOL, TOL):
                    issue('continuous_moving_point_clearance', 'safety', time=time, distance=distance,
                          required=clearance, assignments=[a['assignment_id'], s['assignment_id']])
            active.append(s)
    # Counts retain every observed failure even when verbose issue output is capped.
    integrity_passed = 'integrity' not in failure_categories
    safety_passed = 'safety' not in failure_categories
    return dict(passed=integrity_passed and (safety_passed or not expect_safe),
                integrity_passed=integrity_passed, safety_passed=safety_passed,
                issue_counts=dict(counts), issues=issues, issue_output_capped=sum(counts.values()) > len(issues),
                checks=dict(tasks=len(tasks), assignments=len(assignments), motion_segments=len(motion),
                            continuous_motion_pairs=pairs, events=len(result.get('events', []))),
                minimum_moving_point_separation_m=None if math.isinf(minimum) else minimum,
                scope='software consistency on synthetic inputs; no empirical or full-body airport safety validation')
