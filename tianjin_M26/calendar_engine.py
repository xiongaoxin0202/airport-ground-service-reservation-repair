"""Airport-scale discrete-event model with identified resource intervals."""

from bisect import bisect_left, bisect_right, insort
from collections import Counter, defaultdict
from hashlib import sha256
import heapq
import json
import math
import random
import time

from calendar_network import build_network, load


SPEC = load('service_spec.json')
TASKS = SPEC['task_specs']
FAMILY = {code: family for family, spec in SPEC['families'].items() for code in spec['codes']}
EVENT_ORDER = {'service_complete': 0, 'return': 1, 'departure': 2, 'arrival': 3, 'release': 4, 'dispatch': 5}


def keyed_rng(seed, *labels):
    value = '|'.join(map(str, (seed, *labels))).encode()
    return random.Random(int.from_bytes(sha256(value).digest()[:8], 'big'))


def make_work(schedule, config, network):
    by_id = {}
    tasks = {}
    horizon = config['horizon_seconds']
    seed = config['seed']
    bounds = config['lambda_bound']
    weather = sorted((float(o['time_s']), float(o['visibility_m'])) for o in config.get('weather', ())
                     if o.get('visibility_m') not in (None, ''))
    weather_times = [t for t, _ in weather]
    for row in sorted(schedule, key=lambda item: (item['arrival'], item['id'])):
        fid = row['id']
        arrival = float(row['arrival'])
        declared = row.get('departure_release_s')
        declared = None if declared in (None, '') else float(declared)
        deadline = float(row['deadline'])
        if (fid in by_id or not all(math.isfinite(t) for t in (arrival, deadline))
                or not 0 <= arrival < horizon or deadline < arrival
                or (declared is not None and not arrival <= declared < horizon)):
            raise ValueError(f'Invalid or duplicate effective turn {fid!r}')
        stand_id = str(row.get('model_stand_id') or row['stand_ref'])
        stand = network['stands'][stand_id]
        family = FAMILY[row['aircraft_code']]
        geometry = SPEC['families'][family]
        if (geometry['length_m'] > stand['max_length_m']
                or geometry['wingspan_m'] > stand['max_wingspan_m']):
            raise ValueError(f'{fid} has an incompatible envelope at {stand_id}')
        obs_position = bisect_right(weather_times, arrival) - 1
        observed_vis = weather[obs_position][1] if obs_position >= 0 else None
        speed_factor = 0.65 if observed_vis is not None and observed_vis < 1000. else 1.
        by_id[fid] = dict(row, stand_id=stand_id, arrival=arrival, deadline=deadline,
                         departure_release_s=declared, aircraft_type=family,
                         aircraft_class='wide' if geometry['wingspan_m'] > 36. else 'standard',
                         speed_factor=speed_factor, metar_visibility_m=observed_vis,
                         terminal_area=stand['terminal'])
        passengers = geometry['workload_passengers']
        flight_factor = keyed_rng(seed, fid, 'latent_service_factor').lognormvariate(-.12 ** 2 / 2, .12)
        for name, category, duration, predecessors, zones in TASKS:
            nominal = max(20, math.ceil(duration * max(.4, passengers / 150)))
            if name in ('board', 'deboard'):
                rate = 12 if name == 'board' else 20
                nominal = max(20, math.ceil(60 * passengers / rate))
            upper = math.ceil(nominal * bounds)
            work = keyed_rng(seed, fid, name, 'service').lognormvariate(math.log(nominal) - .20 ** 2 / 2, .20)
            duration = max(20, min(upper, math.ceil(work * flight_factor)))
            identity = f'{fid}:{name}'
            release = declared if name == 'push' and declared is not None else arrival
            tasks[identity] = dict(id=identity, flight_id=fid, stand_id=stand_id, task_type=name,
                                   vehicle_type=category, predecessors=[f'{fid}:{p}' for p in predecessors],
                                   zones=zones, predicted_duration=nominal, base_duration=duration,
                                   duration=duration, reservation_duration=upper, release=release,
                                   deadline=deadline)
    return by_id, tasks


class Calendar:
    """Sorted half-open reservations for exclusive named resources."""

    def __init__(self):
        self.resources = defaultdict(list)

    def conflicts(self, resource, start, end, ignore=None):
        events = self.resources.get(resource, ())
        at = max(0, bisect_left(events, (start,)) - 1)
        while at < len(events) and events[at][0] < end:
            existing = events[at]
            if existing[1] > start and existing[2] != ignore:
                yield existing
            at += 1

    def earliest(self, relative, start, ignore=None):
        while True:
            following = start
            for resource, lo, hi, _ in relative:
                for entry in self.conflicts(resource, start + lo, start + hi, ignore):
                    following = max(following, entry[1] - lo)
                    if following <= start:
                        following = math.nextafter(start, math.inf)
            if following <= start:
                return start
            start = following

    def reserve(self, records):
        for resource, start, end, assignment, phase in records:
            if any(self.conflicts(resource, start, end)):
                raise AssertionError(f'Conflicting commit: {resource} {assignment}')
            insort(self.resources[resource], (start, end, assignment, phase))

    def cancel(self, records):
        for resource, start, end, assignment, phase in records:
            known = self.resources[resource]
            value = (start, end, assignment, phase)
            at = bisect_left(known, value)
            if at >= len(known) or known[at] != value:
                raise AssertionError(f'Missing accepted interval: {resource} {assignment}')
            del known[at]


def absolute(relative, at, assignment):
    return [(resource, at + lo, at + hi, assignment, phase) for resource, lo, hi, phase in relative]


def public_intervals(records):
    return [dict(resource_id=r, start=a, end=b, assignment_id=owner, phase=phase)
            for r, a, b, owner, phase in records]


class Simulator:
    def __init__(self, schedule, config, repair):
        self.config = {name: value for name, value in config.items() if name not in ('stand_inventory', 'weather')}
        self.config.setdefault('horizon_seconds', 259200)
        self.config.setdefault('seed', 1)
        self.config.setdefault('lambda_bound', 1.7)
        self.config.setdefault('road_clearance_s', 2)
        self.horizon = self.config['horizon_seconds']
        if not (math.isfinite(self.horizon) and self.horizon > 0):
            raise ValueError('The evaluation horizon must be positive and finite')
        if not (math.isfinite(self.config['lambda_bound']) and self.config['lambda_bound'] >= 1.):
            raise ValueError('The public service reservation multiplier must be finite and at least one')
        self.repair = repair
        self.network = build_network()
        if inventory := config.get('stand_inventory'):
            identifiers = {str(row.get('model_stand_id') or row['stand_ref']) for row in inventory}
            if identifiers != set(self.network['stands']):
                raise ValueError('Stand inventory and frozen enabled geometry disagree')
        self.flights, self.tasks = make_work(schedule, dict(config, **self.config), self.network)
        self.flight_state = {f: dict(status='scheduled', on_block=None, departure=None) for f in self.flights}
        self.task_state = {t: dict(status='pending') for t in self.tasks}
        self.children = defaultdict(list)
        self.flight_tasks = defaultdict(list)
        for task in self.tasks.values():
            self.flight_tasks[task['flight_id']].append(task['id'])
            for predecessor in task['predecessors']:
                self.children[predecessor].append(task['id'])
        self.calendar = Calendar()
        self.now = 0.
        self.events = []
        self.assignments = {}
        self.flight_assignments = defaultdict(list)
        self.ready = {}
        self.occupied = {}
        self.waiting = set()
        self.queue = []
        self.serial = 0
        self.dispatch_pending = False
        self.repair_records = []
        self.repair_rejections = Counter()
        self.repair_attempts = 0
        self.trips = {}
        self.peak_waiting = 0
        self.peak_queue = 0
        self.fleet = {}
        self.resources_by_pool = {}
        self.free = {}
        for area, depot in self.network['depots'].items():
            by_category = self.fleet[area] = {}
            for category in SPEC['speeds_mps']:
                ratio = 2 if category in ('safety', 'bus', 'belt') else 3
                count = max(3, math.ceil(depot['stands'] / ratio))
                by_category[category] = count
                vehicles = [f'gse:{area}:{category}:{i:02d}' for i in range(1, count + 1)]
                crews = [f'crew:{area}:{category}:{i:02d}' for i in range(1, count + 1)]
                self.resources_by_pool[area, category] = (vehicles, crews)
                self.free.update(dict.fromkeys(vehicles + crews, 0.))
        for identity, flight in self.flights.items():
            self.schedule(flight['arrival'], 'arrival', identity)
            if flight['departure_release_s'] is not None:
                self.schedule(flight['departure_release_s'], 'release', f'{identity}:push')

    def schedule(self, when, kind, identity):
        heapq.heappush(self.queue, (when, EVENT_ORDER[kind], self.serial, kind, identity))
        self.serial += 1
        self.peak_queue = max(self.peak_queue, len(self.queue))

    def log(self, kind, **payload):
        self.events.append(dict(time=self.now, type=kind, payload=payload))

    def request_dispatch(self):
        if not self.dispatch_pending:
            self.dispatch_pending = True
            self.schedule(self.now, 'dispatch', None)

    def stand_conflict(self, flight_id, other_id):
        flight, other = self.flights[flight_id], self.flights[other_id]
        if flight['stand_id'] == other['stand_id']:
            return True
        a, b = self.network['stands'][flight['stand_id']], self.network['stands'][other['stand_id']]
        return (b['id'] in a.get('a320_conflict_stands', ()) or a['id'] in b.get('a320_conflict_stands', ())
                or (flight['aircraft_class'] == 'wide' and b['id'] in a.get('large_aircraft_blocks', ()))
                or (other['aircraft_class'] == 'wide' and a['id'] in b.get('large_aircraft_blocks', ())))

    def admit(self):
        for identity in sorted(self.waiting, key=lambda f: (self.flights[f]['arrival'], f)):
            if any(self.stand_conflict(identity, other) for other in self.occupied.values()):
                continue
            flight = self.flights[identity]
            self.waiting.remove(identity)
            self.occupied[flight['stand_id']] = identity
            self.flight_state[identity].update(status='on_stand', on_block=self.now)
            self.log('on_block', flight_id=identity, stand_id=flight['stand_id'])
            for t in self.flight_tasks[identity]:
                self.release(t)

    def release(self, identity):
        task = self.tasks[identity]
        if (self.flight_state[task['flight_id']]['status'] == 'on_stand'
                and self.task_state[identity]['status'] == 'pending' and task['release'] <= self.now
                and all(self.task_state[p]['status'] == 'completed' for p in task['predecessors'])):
            self.ready.setdefault(identity, self.now)
            self.request_dispatch()

    def paths(self, stand, category, speed_factor):
        key = (stand, category, speed_factor)
        if key not in self.trips:
            speed = min(5., SPEC['speeds_mps'][category]) * speed_factor
            steps = [(r, max(1, math.ceil(d / speed)) + self.config['road_clearance_s'])
                     for r, d in self.network['routes'][stand]['segments']]
            itineraries = []
            for direction, sequence in [('outbound', steps), ('suffix', reversed(steps))]:
                itinerary, time_offset = [], 0
                for resource, travel in sequence:
                    itinerary.append((resource, time_offset, time_offset + travel, direction))
                    time_offset += travel
                itineraries.append((itinerary, time_offset))
            self.trips[key] = itineraries
        return self.trips[key]

    def offer(self, identity):
        task = self.tasks[identity]
        flight = self.flights[task['flight_id']]
        vehicle_pool, crew_pool = self.resources_by_pool[flight['terminal_area'], task['vehicle_type']]
        vehicle = next((owner for owner in vehicle_pool if self.free[owner] <= self.now), None)
        crew = next((owner for owner in crew_pool if self.free[owner] <= self.now), None)
        if vehicle is None or crew is None:
            return None
        (outbound, out_seconds), (suffix, suffix_seconds) = self.paths(task['stand_id'], task['vehicle_type'], flight['speed_factor'])
        service_end_offset = out_seconds + task['reservation_duration']
        end_offset = service_end_offset + suffix_seconds
        zones = [f"zone:{task['stand_id']}:{zone}" for zone in task['zones']]
        relative = [*outbound, *((r, lo + service_end_offset, hi + service_end_offset, phase)
                                 for r, lo, hi, phase in suffix),
                    *((r, out_seconds, end_offset, 'stand_zone') for r in zones)]
        departure = self.calendar.earliest(relative, self.now)
        service_start = departure + out_seconds
        if service_start >= self.horizon:
            return None
        return dict(task_id=identity, vehicle_id=vehicle, crew_id=crew, departure_time=departure,
                    service_start=service_start, planned_service_end=departure + service_end_offset,
                    completion_time=departure + end_offset, suffix=suffix, zones=zones, relative=relative)

    def dispatch(self):
        while self.ready:
            selected = []
            reference_time = math.inf
            for identity, ready in sorted(self.ready.items(), key=lambda item: (item[1], item[0])):
                if ready > reference_time:
                    break
                offer = self.offer(identity)
                if offer is not None:
                    reference_time = ready
                    selected.append(offer)
            if not selected:
                return
            offer = min(selected, key=lambda trial: (trial['service_start'], self.tasks[trial['task_id']]['deadline'],
                                                       trial['task_id'], trial['vehicle_id']))
            self.commit(offer)

    def commit(self, offer):
        task_id = offer['task_id']
        task = self.tasks[task_id]
        identity = f'A{len(self.assignments):06d}'
        returned = offer['completion_time']
        service_done = offer['service_start'] + task['duration']
        ready = self.ready.pop(task_id)
        records = absolute(offer.pop('relative'), offer['departure_time'], identity)
        vehicle, crew = offer['vehicle_id'], offer['crew_id']
        records.extend((owner, self.now, returned, identity, 'resource') for owner in (vehicle, crew))
        self.calendar.reserve(records)
        for owner in (vehicle, crew):
            self.free[owner] = returned
        assignment = dict(offer, id=identity, flight_id=task['flight_id'], stand_id=task['stand_id'],
                          dispatch_time=self.now, ready_time=ready, service_end=service_done,
                          duration=task['duration'], reservation_duration=task['reservation_duration'],
                          distance_m=2 * self.network['routes'][task['stand_id']]['distance_m'],
                          intervals=records)
        self.assignments[identity] = assignment
        self.flight_assignments[task['flight_id']].append(assignment)
        self.task_state[task_id].update(status='assigned', assignment_id=identity)
        self.schedule(service_done, 'service_complete', task_id)
        self.schedule(returned, 'return', identity)
        self.log('dispatch', assignment_id=identity, task_id=task_id)

    def repair_suffix(self, assignment):
        self.repair_attempts += 1
        old_start = assignment['planned_service_end']
        if self.now >= old_start:
            self.repair_rejections['no_unused_hold'] += 1
            return
        identity = assignment['id']
        suffix = assignment['suffix']
        start = self.calendar.earliest(suffix, self.now, ignore=identity)
        if start >= old_start:
            self.repair_rejections['no_earlier_start'] += 1
            return
        returned = start + suffix[-1][2]
        end = assignment['completion_time']
        if returned > end or start < self.now:
            raise AssertionError('Retimed suffix crosses its valid time bounds')
        vehicle, crew = assignment['vehicle_id'], assignment['crew_id']
        resource = assignment['intervals']
        unchanged = [interval for interval in resource if interval[4] == 'outbound']
        replaced = [interval for interval in resource if interval[4] != 'outbound']
        revised = absolute(suffix, start, identity)
        revised.extend((r, lo, returned, owner, phase) for r, lo, _, owner, phase in replaced if phase != 'suffix')
        self.calendar.cancel(replaced)
        self.calendar.reserve(revised)
        record = dict(assignment_id=identity, task_id=assignment['task_id'], observed_at=self.now,
                      original_suffix_start=old_start, repaired_suffix_start=start,
                      original_return=end, repaired_return=returned, reclaimed_seconds=end - returned,
                      unchanged_prefix_sha256=sha256(json.dumps(unchanged).encode()).hexdigest(),
                      suffix_primitive_sha256=sha256(json.dumps(suffix).encode()).hexdigest(),
                      no_executed_prefix_change=True, unchanged_route_and_speed=True)
        assignment.update(intervals=unchanged + revised, completion_time=returned,
                          planned_service_end=start, suffix_repair=record,
                          initial_planned_service_end=old_start, initial_completion_time=end)
        self.free[vehicle] = self.free[crew] = returned
        self.schedule(returned, 'return', identity)
        self.repair_records.append(record)
        self.log('reservation_suffix_repaired', **record)

    def run(self):
        started = time.perf_counter()
        while self.queue:
            self.now, _, _, kind, identity = heapq.heappop(self.queue)
            if self.now >= self.horizon:
                break
            if kind == 'arrival':
                self.waiting.add(identity)
                self.flight_state[identity]['status'] = 'waiting'
                self.log('arrival', flight_id=identity)
                self.admit()
                self.peak_waiting = max(self.peak_waiting, len(self.waiting))
            elif kind == 'release':
                self.release(identity)
            elif kind == 'service_complete':
                task = self.tasks[identity]
                state = self.task_state[identity]
                state.update(status='completed', completion=self.now)
                self.log('service_complete', task_id=identity, flight_id=task['flight_id'])
                if self.repair:
                    self.repair_suffix(self.assignments[state['assignment_id']])
                for child in self.children[identity]:
                    self.release(child)
                if task['task_type'] == 'push':
                    f = task['flight_id']
                    clear = max(a['completion_time'] for a in self.flight_assignments[f])
                    self.schedule(clear, 'departure', f)
            elif kind == 'return':
                if self.assignments[identity]['completion_time'] == self.now:
                    self.log('vehicle_parked', assignment_id=identity)
                    self.request_dispatch()
            elif kind == 'departure':
                self.flight_state[identity].update(status='departed', departure=self.now)
                self.occupied.pop(self.flights[identity]['stand_id'])
                self.log('departure', flight_id=identity)
                self.admit()
            elif kind == 'dispatch':
                self.dispatch_pending = False
                self.dispatch()
        return self.export(time.perf_counter() - started)

    def export(self, runtime):
        assignments = []
        intervals = []
        for operation in self.assignments.values():
            own = public_intervals(operation['intervals'])
            intervals.extend(own)
            assignments.append(dict({k: v for k, v in operation.items() if k not in ('suffix', 'zones', 'intervals')},
                                    reservations=own, suffix_itinerary=operation['suffix']))
        completed = sum(s['departure'] is not None for s in self.flight_state.values())
        return dict(config=dict(self.config, physical_model='mapped_resource_calendar', n_stands=len(self.network['stands']),
                                n_flights=len(self.flights), completion_conditioned_suffix_repair=self.repair,
                                fleet_per_area_category=self.fleet), network=self.network, flights=list(self.flights.values()),
                    tasks=list(self.tasks.values()), assignments=assignments, events=self.events,
                    final_state=dict(flights=self.flight_state, tasks=self.task_state),
                    resource_intervals=intervals, reservations=intervals, runtime_seconds=runtime,
                    adaptive_reservation_audit=dict(attempts=self.repair_attempts,
                        accepted_repairs=len(self.repair_records), records=self.repair_records,
                        reclaimed_vehicle_seconds=sum(r['reclaimed_seconds'] for r in self.repair_records),
                        rejection_reasons=dict(self.repair_rejections)),
                    diagnostics=dict(completed_flights=completed, censored_flights=len(self.flights) - completed,
                        completed_tasks=sum(t['status'] == 'completed' for t in self.task_state.values()),
                        committed_events=len(self.events), assignments=len(assignments),
                        fleet_size=sum(sum(area.values()) for area in self.fleet.values()),
                        peak_queue_length=self.peak_queue, peak_stand_waiting=self.peak_waiting,
                        accepted_resource_intervals=len(intervals)))


def simulate(schedule, config, repair=False):
    """Run one of the paired policy arms and audit the retained interval export."""
    from calendar_verify import audit_result

    model = Simulator(schedule, config, repair)
    result = model.run()
    result['independent_audit'] = audit_result(result)
    return result
