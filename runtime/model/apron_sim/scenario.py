"""Common-random-number synthetic turnaround scenarios with explicit assumptions."""
from __future__ import annotations

import copy
import hashlib
import math
import numpy as np

from .geometry import build_network


TASK_SPECS = [
    # name, fleet category, mean seconds, predecessor names, occupied stand zones
    ("secure", "safety", 90, [], ["passenger", "cargo", "rear", "fuel"]),
    ("deboard", "bus", 450, ["secure"], ["passenger", "fuel_passenger"]),
    ("unload", "belt", 300, ["secure"], ["cargo"]),
    ("fuel", "fuel", 480, ["deboard"], ["fuel", "fuel_passenger"]),
    ("cater", "catering", 300, ["deboard"], ["rear"]),
    ("clean", "cleaning", 420, ["deboard"], ["passenger"]),
    ("water", "water", 180, ["secure"], ["rear"]),
    ("load", "belt", 360, ["unload"], ["cargo"]),
    ("board", "bus", 750, ["fuel", "cater", "clean", "load", "water"], ["passenger", "fuel_passenger"]),
    ("inspect", "safety", 120, ["board"], ["passenger", "cargo", "rear", "fuel"]),
    ("push", "tug", 180, ["inspect"], ["passenger", "cargo", "rear", "fuel"]),
]
# Explicit 74-unit small fleet; static bridges are outside this prototype.
FLEET_S = dict(safety=6, bus=12, belt=14, fuel=8, catering=8, cleaning=8, water=6, tug=12)
FLEET_M = dict(safety=22, bus=42, belt=50, fuel=28, catering=28, cleaning=28, water=20, tug=42)
FLEET_L = {k: 2*v for k,v in FLEET_M.items()}
SPEEDS = dict(safety=6.0, bus=5.0, belt=4.0, fuel=4.0, catering=4.0, cleaning=5.0, water=4.0, tug=3.5)
# Fuel proxy rates for a synthetic mixed diesel GSE fleet, not calibrated consumption.
FUEL_MOVING_LPH = dict(safety=5.0, bus=14.0, belt=7.0, fuel=10.0, catering=10.0, cleaning=5.0, water=7.0, tug=12.0)
FUEL_IDLE_LPH = dict(safety=0.6, bus=1.8, belt=0.9, fuel=1.1, catering=1.1, cleaning=0.6, water=0.9, tug=1.2)


def keyed_rng(seed, *parts):
    material = "|".join([str(seed)] + [str(x) for x in parts]).encode("utf-8")
    return np.random.default_rng(int.from_bytes(hashlib.sha256(material).digest()[:8], "big"))


def normalise_config(config):
    c = copy.deepcopy(config)
    c.setdefault("seed", 1)
    c.setdefault("scale", "S")
    if c["scale"] not in ("S", "M", "L"):
        raise ValueError("scale must be S, M or L")
    c.setdefault("n_stands", {"S":20,"M":64,"L":128}[c["scale"]])
    c.setdefault("n_flights", {"S":40,"M":128,"L":256}[c["scale"]])
    c.setdefault("layout", "linear")
    c.setdefault("stand_spacing_m", 65.0)
    c.setdefault("horizon_seconds", 21600)
    c.setdefault("arrival_window_seconds", max(60, c["horizon_seconds"] - 7200))
    c.setdefault("fidelity", "full")
    c.setdefault("shield", True)
    c.setdefault("stress", "nominal")
    c.setdefault("ruleset", "fcfs")
    c.setdefault("service_duration_scale", 1.0)
    # Task repair extensions and vehicle unavailability are separate mechanisms.
    c.setdefault("failure_rate", 0.0)
    c.setdefault("vehicle_outage_probability", 0.08)
    c.setdefault("outage_duration_seconds", [600,1800])
    c.setdefault("service_log_sigma", 0.20)
    c.setdefault("flight_service_log_sigma", 0.12)
    c.setdefault("service_bound_multiplier", 1.7)
    c.setdefault("acceleration_mps2", 0.65)
    c.setdefault("braking_mps2", 0.85)
    c.setdefault("staging_slots_per_origin", 2)
    c.setdefault("candidate_vehicle_limit", 2)
    c.setdefault("node_clearance_m", 8.0)
    c.setdefault("road_headway_seconds", 2)
    c.setdefault("visibility_speed_factor", 0.55 if c["stress"] == "low_visibility" else 1.0)
    c.setdefault("schedule_turnaround_seconds", 3600)
    c.setdefault('passenger_count',150)
    c.setdefault('deboarding_passengers_per_minute',20.)
    c.setdefault('boarding_passengers_per_minute',12.)
    if c["fidelity"] not in ("full", "simplified"):
        raise ValueError("fidelity must be full or simplified")
    if c["stress"] not in ("nominal", "dense", "delayed", "low_visibility", "disruption"):
        raise ValueError("unknown stress")
    if c["ruleset"] not in ("fcfs", "aircraft_priority"):
        raise ValueError("ruleset must be fcfs or aircraft_priority")
    for key in ("horizon_seconds", "n_stands", "candidate_vehicle_limit"):
        if type(c[key]) is not int or c[key] <= 0:
            raise ValueError(f"{key} must be positive")
    if type(c['n_flights']) is not int or c['n_flights']<0:
        raise ValueError('n_flights must be a nonnegative integer')
    if not 0 <= c["failure_rate"] <= 1 or not 0 <= c["vehicle_outage_probability"] <= 1:
        raise ValueError("failure_rate must be a probability")
    if c["visibility_speed_factor"] <= 0 or c["service_duration_scale"] <= 0:
        raise ValueError("speed and duration scales must be positive")
    for key in ("acceleration_mps2","braking_mps2","service_bound_multiplier"):
        if not math.isfinite(c[key]) or c[key] <= 0:
            raise ValueError(f"{key} must be finite and positive")
    if c['service_bound_multiplier'] < 1 or c['service_log_sigma'] < 0 or c['flight_service_log_sigma'] < 0:
        raise ValueError('Invalid service uncertainty parameters')
    if type(c['staging_slots_per_origin']) is not int or c['staging_slots_per_origin']<1:
        raise ValueError('staging_slots_per_origin must be positive integer')
    if any(not math.isfinite(c[x]) or c[x]<=0 for x in ('passenger_count','deboarding_passengers_per_minute','boarding_passengers_per_minute')):
        raise ValueError('Passenger count and processing rates must be positive finite')
    return c


def make_scenario(config):
    c = normalise_config(config)
    network = build_network(c["n_stands"],c['layout'],c['stand_spacing_m'])
    fleet_counts = copy.deepcopy({'S':FLEET_S,'M':FLEET_M,'L':FLEET_L}[c['scale']])
    fleet_counts.update(c.get("fleet", {}))
    crew_counts = {k: max(1, math.ceil(v * 0.7)) for k, v in fleet_counts.items()}
    crew_counts.update(c.get("crew_counts", {}))
    if any(int(v) != v or v < 0 for v in fleet_counts.values()):
        raise ValueError("fleet counts must be nonnegative integers")
    if any(int(v) != v or v < 0 for v in crew_counts.values()):
        raise ValueError("crew counts must be nonnegative integers")
    vehicles = []
    crews = []
    for category in sorted(fleet_counts):
        for j in range(fleet_counts[category]):
            vid=f"V_{category}_{j:03d}"
            outages=[]
            outage_probability=min(1.,c['vehicle_outage_probability']*(4 if c['stress']=='disruption' else 1))
            if keyed_rng(c['seed'],vid,'outage_occurs').random()<outage_probability:
                outage_horizon=float(c.get('outage_window_horizon_seconds',c['horizon_seconds']))
                start=int(keyed_rng(c['seed'],vid,'outage_start').uniform(0,outage_horizon*.8))
                lo,hi=c['outage_duration_seconds']
                duration=int(keyed_rng(c['seed'],vid,'outage_duration').integers(lo,hi+1))
                outages=[dict(start=start,end=start+duration)]
            vehicles.append(dict(id=vid, vehicle_type=category, node="depot",outage_windows=outages,
                                 speed_mps=float(c.get("speeds_mps", {}).get(category, SPEEDS[category]))))
        for j in range(crew_counts[category]):
            crews.append(dict(id=f"C_{category}_{j:03d}", crew_type=category))
    flights, tasks = [], []
    window = c["arrival_window_seconds"] * (0.62 if c["stress"] == "dense" else 1.0)
    # Assign stands cyclically by nominal schedule, retaining physical stand occupancy
    # constraints even when arrival delays invert the planned order.
    planned = sorted(int(keyed_rng(c["seed"], "flight", i, "arrival").uniform(0, window))
                     for i in range(c["n_flights"]))
    for i, planned_arrival in enumerate(planned):
        fid = f"F{i:04d}"
        r = keyed_rng(c["seed"], fid, "attributes")
        delay = max(0, int(keyed_rng(c['seed'],fid,'arrival_delay').normal(80, 100)))
        if c["stress"] == "delayed":
            delay += int(keyed_rng(c['seed'],fid,'extra_arrival_delay').gamma(2.0, 240.0))
        stand_id = f"ST{i % c['n_stands']:03d}"
        aircraft_class=str(keyed_rng(c['seed'],fid,'aircraft_class').choice(['regional','narrow','wide'],p=[.2,.7,.1]))
        aircraft_factor={'regional':.8,'narrow':1.,'wide':1.35}[aircraft_class]
        passenger_count=max(1,round(c['passenger_count']*aircraft_factor))
        fs=c['flight_service_log_sigma']
        # A shared latent flight factor induces correlated service difficulties.
        flight_factor=float(keyed_rng(c['seed'],fid,'latent_service_factor').lognormal(-fs*fs/2,fs))
        flights.append(dict(id=fid, stand_id=stand_id, planned_arrival=planned_arrival,
                            arrival=planned_arrival + delay,
                            deadline=planned_arrival + c["schedule_turnaround_seconds"],
                            airline=f"A{int(r.integers(0, 3))}", priority=int(r.integers(0, 2)),aircraft_class=aircraft_class,
                            passenger_count=passenger_count))
        for name, category, mean, predecessors, zones in TASK_SPECS:
            tr = keyed_rng(c["seed"], fid, name, "service")
            # Positive, moderately dispersed service duration, sampled once per task.
            nominal=max(20,math.ceil(mean*aircraft_factor*c['service_duration_scale']))
            if name in ('deboard','board'):
                rate=c['deboarding_passengers_per_minute' if name=='deboard' else 'boarding_passengers_per_minute']
                nominal=max(20,math.ceil(60*passenger_count/rate*c['service_duration_scale']))
            sigma=c['service_log_sigma']
            raw=tr.lognormal(math.log(nominal)-.5*sigma*sigma,sigma)*flight_factor
            work_cap=float(c.get('work_clip_multiplier',c['service_bound_multiplier']))
            bound=math.ceil(nominal*work_cap)
            base=max(20,min(bound,math.ceil(raw)))
            failure = bool(keyed_rng(c["seed"], fid, name, "failure").random() < c["failure_rate"])
            repair = int(keyed_rng(c["seed"], fid, name, "repair").integers(180, 601)) if failure else 0
            reservation_mult=float(c.get('reservation_slack_multiplier',c['service_bound_multiplier']))
            published=max(base+repair,math.ceil(nominal*reservation_mult))
            tasks.append(dict(id=f"{fid}:{name}", flight_id=fid, stand_id=stand_id,
                              task_type=name, vehicle_type=category,
                              predecessors=[f"{fid}:{p}" for p in predecessors],
                              zones=zones, duration=base+repair, base_duration=base,
                              service_was_clipped=raw>bound,
                              predicted_duration=nominal,
                              reservation_duration=published+(600 if c['failure_rate']>0 else 0),
                              failure=failure, repair_seconds=repair,
                              release=planned_arrival+delay,
                              deadline=planned_arrival+c["schedule_turnaround_seconds"]))
    explicit = c.get("scenario")
    if explicit:
        flights = copy.deepcopy(explicit.get("flights", flights))
        tasks = copy.deepcopy(explicit.get("tasks", tasks))
        vehicles = copy.deepcopy(explicit.get("vehicles", vehicles))
        crews = copy.deepcopy(explicit.get("crews", crews))
        byflight = {f["id"]: f for f in flights}
        defaults = {x[0]: x for x in TASK_SPECS}
        for f in flights:
            f.setdefault("planned_arrival", f["arrival"])
            f.setdefault("deadline", f["planned_arrival"]+c["schedule_turnaround_seconds"])
            f.setdefault("airline", "A0")
            f.setdefault("priority", 0)
        for t in tasks:
            f = byflight[t["flight_id"]]
            t.setdefault("stand_id", f["stand_id"])
            t.setdefault("predecessors", [])
            t.setdefault("release", f["arrival"])
            t.setdefault("deadline", f["deadline"])
            t.setdefault("zones", defaults.get(t["task_type"], (None, None, None, None, ["cargo"]))[4])
            t.setdefault("failure", False)
            t.setdefault("repair_seconds", 0)
            t.setdefault("base_duration", t["duration"])
            t.setdefault("predicted_duration", t['duration'])
            t.setdefault("reservation_duration", max(t['predicted_duration'],t['duration']))
        for v in vehicles:
            v.setdefault("node", "depot")
            v.setdefault("speed_mps", SPEEDS[v["vehicle_type"]])
            v.setdefault('outage_windows',[])
    for name,items in [('flight',flights),('task',tasks),('vehicle',vehicles),('crew',crews)]:
        if len({item['id'] for item in items})!=len(items):
            raise ValueError(f'Duplicate {name} identity')
    for v in vehicles:
        if v['speed_mps']<=0 or not math.isfinite(v['speed_mps']):
            raise ValueError('Vehicle speeds must be finite and positive')
    taskmap = {t["id"]: t for t in tasks}
    children = {tid: [] for tid in taskmap}
    for t in tasks:
        for pred in t["predecessors"]:
            if pred not in taskmap:
                raise ValueError(f"Unknown predecessor {pred}")
            if taskmap[pred]["flight_id"] != t["flight_id"]:
                raise ValueError("Cross-flight task DAG edges are unsupported")
            children[pred].append(t["id"])
    visiting, critical = set(), {}
    def cp(tid):
        if tid in critical:
            return critical[tid]
        if tid in visiting:
            raise ValueError("Task DAG contains a cycle")
        visiting.add(tid)
        critical[tid] = taskmap[tid]["predicted_duration"] + max([cp(x) for x in children[tid]] or [0])
        visiting.remove(tid)
        return critical[tid]
    for t in tasks:
        t["critical_remaining"] = cp(t["id"])
        if t["duration"] <= 0:
            raise ValueError("Task durations must be positive")
        if t['reservation_duration'] < t['duration'] or t['predicted_duration']<=0:
            raise ValueError('Published reservation bound must cover realized duration')
    return dict(config=c, network=network, flights=flights, tasks=tasks, vehicles=vehicles, crews=crews)
