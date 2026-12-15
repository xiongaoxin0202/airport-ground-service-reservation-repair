"""Independent reconstruction of the airport-scale exported calendars."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import math

from calendar_network import load


def digest(records):
    return sha256(json.dumps(records).encode()).hexdigest()


def audit_result(result):
    issues = []
    checked = Counter()
    by_kind = Counter()
    flights = {f['id']: f for f in result['flights']}
    tasks = {t['id']: t for t in result['tasks']}
    assignments = {a['id']: a for a in result['assignments']}
    stand_plan = result['network']['stands']
    families = load('service_spec.json')['families']
    for flight in flights.values():
        stand = stand_plan[flight['stand_id']]
        geometry = families[flight['aircraft_type']]
        checked['stand_family_matches'] += 1
        if (flight['aircraft_code'] not in geometry['codes'] or geometry['length_m'] > stand['max_length_m']
                or geometry['wingspan_m'] > stand['max_wingspan_m']):
            issues.append(dict(kind='incompatible_research_stand', flight=flight['id']))
    for task in tasks.values():
        estimated = math.ceil(task['predicted_duration'] * result['config']['lambda_bound'])
        checked['public_service_bounds'] += 1
        if not 0 < task['duration'] <= estimated == task['reservation_duration']:
            issues.append(dict(kind='service_reservation_bound', task=task['id']))
    by_resource = defaultdict(list)
    all_local = Counter()
    for interval in result['resource_intervals']:
        resource = interval['resource_id']
        lo, hi = interval['start'], interval['end']
        kind = resource.split(':', 1)[0]
        by_kind[kind] += 1
        if not math.isfinite(lo) or not math.isfinite(hi) or not 0 <= lo < hi:
            issues.append({'kind': 'invalid_interval', 'interval': interval})
        by_resource[resource].append(interval)
        all_local.update([(resource, lo, hi, interval['assignment_id'], interval['phase'])])
    for resource, intervals in by_resource.items():
        ordered = sorted(intervals, key=lambda i: (i['start'], i['end'], i['assignment_id']))
        for a, b in zip(ordered, ordered[1:]):
            checked['resource_interval_pairs'] += 1
            if b['start'] < a['end']:
                issues.append(dict(kind='resource_overlap', resource=resource,
                                   first=a['assignment_id'], second=b['assignment_id']))
    reconstructed = Counter()
    served = set()
    state = result['final_state']
    pushes = 0
    for identity, assignment in assignments.items():
        task_id = assignment['task_id']
        task = tasks[task_id]
        flight = flights[task['flight_id']]
        checked['assignments'] += 1
        if task_id in served:
            issues.append(dict(kind='duplicate_task_assignment', assignment=identity))
        served.add(task_id)
        dispatch, release = assignment['dispatch_time'], task['release']
        if dispatch < release or dispatch < state['flights'][flight['id']]['on_block']:
            issues.append(dict(kind='before_task_release', assignment=identity))
        if task['task_type'] == 'push' and flight['departure_release_s'] is not None:
            pushes += 1
            if flight['departure_release_s'] != release or dispatch < flight['departure_release_s']:
                issues.append(dict(kind='departure_gate', assignment=identity))
        for predecessor in task['predecessors']:
            checked['precedence_edges'] += 1
            completion = state['tasks'][predecessor].get('completion')
            if completion is None or completion > dispatch:
                issues.append(dict(kind='precursor', assignment=identity, task=predecessor))
        intervals = assignment['reservations']
        reconstructed.update((r['resource_id'], r['start'], r['end'], r['assignment_id'], r['phase']) for r in intervals)
        by_phase = defaultdict(list)
        for r in intervals:
            by_phase[r['phase']].append((r['resource_id'], r['start'], r['end'], identity, r['phase']))
        expected_resource = {assignment['vehicle_id'], assignment['crew_id']}
        actual_resource = {r for r, lo, hi, _, _ in by_phase['resource']
                           if lo == dispatch and hi == assignment['completion_time']}
        if actual_resource != expected_resource or len(by_phase['resource']) != 2:
            issues.append(dict(kind='resource_trip_range', assignment=identity))
        expected_zones = {f"zone:{task['stand_id']}:{z}" for z in task['zones']}
        actual_zones = {r for r, lo, hi, _, _ in by_phase['stand_zone']
                        if lo == assignment['service_start'] and hi == assignment['completion_time']}
        if actual_zones != expected_zones or len(by_phase['stand_zone']) != len(expected_zones):
            issues.append(dict(kind='zone_trip_range', assignment=identity))
        route = result['network']['routes'][task['stand_id']]['segments']
        out = by_phase['outbound']
        if ([r[0] for r in out] != [r for r, _ in route] or not out
                or out[0][1] != assignment['departure_time'] or out[-1][2] != assignment['service_start']
                or any(b[1] != a[2] for a, b in zip(out, out[1:]))):
            issues.append(dict(kind='outbound_itinerary', assignment=identity))
        itinerary = assignment['suffix_itinerary']
        expected_tail = [(r, assignment['planned_service_end'] + lo, assignment['planned_service_end'] + hi,
                          identity, phase) for r, lo, hi, phase in itinerary]
        if (by_phase['suffix'] != expected_tail or [r[0] for r in itinerary] != [r for r, _ in reversed(route)]
                or expected_tail[-1][2] != assignment['completion_time']):
            issues.append(dict(kind='suffix_itinerary', assignment=identity))
        if assignment['service_end'] > assignment['planned_service_end']:
            issues.append(dict(kind='service_guard', assignment=identity))
        certificate = assignment.get('suffix_repair')
        if certificate is not None:
            checked['repair_certificates'] += 1
            changed = (not assignment['service_end'] == certificate['observed_at'] <= certificate['repaired_suffix_start']
                       < certificate['original_suffix_start'] or certificate['repaired_return'] > certificate['original_return']
                       or certificate['suffix_primitive_sha256'] != digest(itinerary)
                       or certificate['unchanged_prefix_sha256'] != digest(out)
                       or certificate['original_return'] != certificate['original_suffix_start'] + itinerary[-1][2]
                       or certificate['repaired_return'] != assignment['completion_time']
                       or certificate['reclaimed_seconds'] != certificate['original_return'] - certificate['repaired_return'])
            if changed:
                issues.append(dict(kind='suffix_certificate', assignment=identity))
    if reconstructed != all_local:
        issues.append(dict(kind='inconsistent_export_views'))

    horizon = result['config']['horizon_seconds']
    intervals = sorted((status['on_block'], status['departure'] or horizon, identity)
                       for identity, status in state['flights'].items() if status['on_block'] is not None)
    active = []
    for lo, hi, identity in intervals:
        f = flights[identity]
        a = stand_plan[f['stand_id']]
        active = [(end, other) for end, other in active if end > lo]
        for _, other in active:
            checked['stand_occupation_pairs'] += 1
            g = flights[other]
            b = stand_plan[g['stand_id']]
            if (a['id'] == b['id'] or b['id'] in a.get('a320_conflict_stands', ())
                    or a['id'] in b.get('a320_conflict_stands', ())
                    or (f['aircraft_class'] == 'wide' and b['id'] in a.get('large_aircraft_blocks', ()))
                    or (g['aircraft_class'] == 'wide' and a['id'] in b.get('large_aircraft_blocks', ()))):
                issues.append(dict(kind='stand_occupation_overlap', first=identity, second=other))
        active.append((hi, identity))
    checked['stand_occupations'] = len(intervals)
    checked['assigned_departure_gates'] = pushes
    checked['total_resource_intervals'] = len(result['resource_intervals'])
    return dict(passed=not issues, issue_count=len(issues), issues=issues[:50], checks=dict(checked),
                intervals_by_kind=dict(by_kind),
                scope='Independent half-open calendar, stand compatibility, precedence, release and suffix export audit')
