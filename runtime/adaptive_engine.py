"""Causal completion-conditioned repair of conservative reservation suffixes.

The frozen M9 engine is imported read-only. Only after an actual service-complete
event is observed may this subclass replace that trip's unexecuted retreat and
return suffix. Every other accepted trajectory remains fixed. Original geometry,
speeds, bounds, inputs and dispatch policy are unchanged.
"""
from __future__ import annotations

import copy
import hashlib
import heapq
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
BASE_CANDIDATES = [
    HERE,
    WORKSPACE / 'source/m9/system',
]
BASE_SYSTEM = next((p for p in BASE_CANDIDATES if (p/'model/safe_apron/engine.py').is_file()), None)
if BASE_SYSTEM is None:
    raise FileNotFoundError('Provide the unchanged M9 system under M12/source/m9/system')
sys.path.insert(0, str(BASE_SYSTEM/'model'))

from safe_apron.engine import Simulator as FrozenSimulator
from safe_apron.geometry import SpatialIndex, overlap


class CompletionRepairSimulator(FrozenSimulator):
    """Ordered safe suffix repair; no guarantee on global scheduling objectives."""

    def __init__(self, config, policy='FIFO', workers=1):
        self._accepted_templates = {}
        self.repair_records = []
        self.repair_rejections = []
        self.repair_attempts = 0
        self.repair_ceil_jumps = 0
        self.repair_variant = str(config.get('repair_variant','full'))
        super().__init__(config, policy, workers)

    def commit(self, proposal):
        template = copy.deepcopy(proposal['_template'])
        departure = float(proposal['departure_time'])
        super().commit(proposal)
        assignment = self.assignments[-1]
        self._accepted_templates[assignment['id']] = (template, departure)

    def event(self, kind, payload):
        super().event(kind, payload)
        if kind == 'service_complete':
            # Base engine updates task state immediately before this callback.
            # The only newly used information is this observed event time.
            aid = self.task_state[payload['task_id']]['assignment_id']
            self._repair_suffix(aid)

    def _repair_suffix(self, aid):
        self.repair_attempts += 1
        assignment = next(a for a in self.assignments if a['id'] == aid)
        template, departure = self._accepted_templates[aid]
        service_index = next(i for i,p in enumerate(template['primitives'])
                             if p['status'] == 'serving_or_reserved_hold')
        service = template['primitives'][service_index]
        old_start = departure + service['end']
        old_return = float(assignment['completion_time'])
        if self.now >= old_start - 1e-8:
            self.repair_rejections.append(dict(task_id=assignment['task_id'],observed_at=float(self.now),reason='no_unused_hold'))
            return
        suffix = copy.deepcopy(template['primitives'][service_index+1:])
        if not suffix:
            self.repair_rejections.append(dict(task_id=assignment['task_id'],observed_at=float(self.now),reason='no_suffix'))
            return
        for p in suffix:
            p['start'] -= service['end']
            p['end'] -= service['end']
        suffix_template = {'primitives':suffix}
        vid = assignment['vehicle_id']
        new_start = self.planner.earliest(suffix_template, float(self.now), vid)
        # The original accepted suffix is the immutable fallback. Numerical
        # guards must never allow a repair to postpone an accepted return.
        if new_start >= old_start - 1e-8:
            self.repair_rejections.append(dict(task_id=assignment['task_id'],observed_at=float(self.now),reason='no_earlier_start',requested_start=float(self.now),guarded_start=float(new_start)))
            return
        requested_start=float(self.now)
        if (abs(requested_start-round(requested_start))>1e-9
                and new_start>requested_start+1e-9
                and abs(new_start-round(new_start))<=1e-9):
            self.repair_ceil_jumps += 1
        new_return = new_start + suffix[-1]['end']
        if new_return > old_return + 1e-8:
            raise AssertionError('Suffix repair delayed its own return')

        replacements = []
        for index, p in enumerate(template['primitives']):
            if index < service_index:
                start, end = departure+p['start'], departure+p['end']
            elif index == service_index:
                start, end = departure+p['start'], new_start
            else:
                start = new_start+p['start']-service['end']
                end = new_start+p['end']-service['end']
            if end > start:
                replacements.append(dict(polygon=p['polygon'], start=start,
                                         end=end, owner=vid, assignment_id=aid))
        # Independently recheck the new future intervals against every other
        # owner before staging the replacement index. A dock hold is a subset
        # of the old accepted hold; route polygons and speeds do not change.
        for p in replacements:
            if p['end'] <= self.now:
                continue
            for other in self.planner.dynamic.query(p['polygon']):
                if other['owner'] == vid:
                    continue
                if p['start'] < other['end'] and other['start'] < p['end']:
                    if overlap(p['polygon'], other['polygon']):
                        raise AssertionError('Repair left a complete-body conflict')
        new_index = SpatialIndex(self.planner.dynamic.size)
        for other in self.planner.dynamic.items:
            if other.get('assignment_id') != aid:
                new_index.add(other)
        for p in replacements:
            new_index.add(p)

        # Stage future numerical poses with the already executed prefix intact.
        frames = [copy.deepcopy(f) for f in self.trajectories[vid]
                  if f['t'] <= self.now + 1e-8]
        if not frames or abs(frames[-1]['t']-self.now)>1e-7:
            raise AssertionError('Observed completion has no matching pose')
        executed_prefix = copy.deepcopy(frames)
        if new_start > self.now:
            frames.append(dict(t=new_start, x=service['a'][0], z=service['a'][1],
                               yaw=service['yaw0'], status='reserved_dock_hold',
                               assignment_id=aid))
        for p in suffix:
            start, end = new_start+p['start'], new_start+p['end']
            first = dict(t=start,x=p['a'][0],z=p['a'][1],yaw=p['yaw0'],
                         status=p['status'],assignment_id=aid)
            last = dict(t=end,x=p['b'][0],z=p['b'][1],yaw=p['yaw1'],
                        status=p['status'],assignment_id=aid)
            if abs(frames[-1]['t']-start)<1e-8:
                # Status at this right-continuous boundary may change; position
                # and yaw at the observed completion must remain identical.
                if math.hypot(frames[-1]['x']-first['x'],frames[-1]['z']-first['z'])>1e-7:
                    raise AssertionError('Repair displaced the completed prefix')
                if abs(math.atan2(math.sin(frames[-1]['yaw']-first['yaw']),
                                  math.cos(frames[-1]['yaw']-first['yaw'])))>1e-7:
                    raise AssertionError('Repair rotated the completed prefix')
                frames[-1] = first
            else:
                frames.append(first)
            frames.append(last)
        frames[-1]['status'] = 'parked'
        for old,new in zip(executed_prefix,frames):
            if old['t'] < self.now - 1e-8 and old != new:
                raise AssertionError('Repair modified a past pose')

        route_segments = [copy.deepcopy(s) for s in assignment['route_segments']
                          if s['end'] <= self.now+1e-8]
        for p in suffix:
            if p['motion']=='linear':
                route_segments.append(dict(start=new_start+p['start'],
                    end=new_start+p['end'],x0=p['a'][0],y0=p['a'][1],
                    x1=p['b'][0],y1=p['b'][1],status=p['status'],yaw=p['yaw0']))
        queue = [e for e in self.queue if not (e[-1]=='returned' and e[2]==aid)]
        if len(queue) != len(self.queue)-1:
            raise AssertionError('Repair requires exactly one pending return')
        heapq.heapify(queue)
        suffix_hash=hashlib.sha256(json.dumps(suffix,sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
        record = dict(assignment_id=aid, task_id=assignment['task_id'],
                      observed_at=float(self.now), original_suffix_start=old_start,
                      repaired_suffix_start=new_start, original_return=old_return,
                      repaired_return=new_return, reclaimed_seconds=old_return-new_return,
                      requested_start=requested_start, guarded_start=float(new_start),
                      suffix_primitive_sha256=suffix_hash,
                      no_past_pose_change=True, unchanged_route_and_speed=True)

        # Atomic state transition: no policy call or event execution occurs
        # between staging and installation of this repaired future commitment.
        self.planner.dynamic = new_index
        self.trajectories[vid] = frames
        self.queue = queue
        assignment['initial_planned_service_end'] = assignment['planned_service_end']
        assignment['initial_completion_time'] = old_return
        assignment['initial_reservation_duration'] = assignment['reservation_duration']
        assignment['planned_service_end'] = new_start
        assignment['reservation_duration'] = new_start-assignment['service_start']
        assignment['completion_time'] = new_return
        assignment['route_segments'] = route_segments
        assignment['suffix_repair'] = record
        for resource in assignment['reservations']:
            resource['end'] = new_return
        for resource in self.reservations:
            if resource.get('assignment_id') == aid:
                resource['end'] = new_return
        self.vehicle_free[vid] = new_return
        if self.repair_variant == 'crew_hold':
            # Conservative attribution variant: the physical vehicle and zone
            # are released earlier, but the crew remains unavailable until the
            # originally accepted return.
            self.crew_free[assignment['crew_id']] = max(float(old_return), self.crew_free[assignment['crew_id']])
        else:
            self.crew_free[assignment['crew_id']] = new_return
        if self.repair_variant == 'zone_hold':
            # Conservative attribution variant: stand zones remain booked to
            # the original return even though the vehicle has departed. Keep
            # assignment-level and global reservation views identical.
            for resource in assignment['reservations']:
                resource['end'] = max(float(old_return), resource['end'])
            for resource in self.reservations:
                if resource.get('assignment_id') == aid:
                    resource['end'] = max(float(old_return), resource['end'])
            for intervals in self.zones.values():
                for resource in intervals:
                    if resource.get('assignment_id') == aid:
                        resource['end'] = max(float(old_return), resource['end'])
        self.schedule(new_return, 'returned', aid)
        self.repair_records.append(record)
        super().event('reservation_suffix_repaired', record)

    def run(self, cancel=None):
        result = super().run(cancel)
        result['config']['completion_conditioned_suffix_repair'] = True
        result['adaptive_reservation_audit'] = dict(
            attempts=self.repair_attempts, accepted_repairs=len(self.repair_records),
            reclaimed_vehicle_seconds=sum(r['reclaimed_seconds'] for r in self.repair_records),
            records=self.repair_records,rejections=self.repair_rejections,
            rejection_reasons={k:sum(1 for r in self.repair_rejections if r['reason']==k) for k in ('no_unused_hold','no_suffix','no_earlier_start')},
            ceil_jumps=self.repair_ceil_jumps,repair_variant=self.repair_variant,
            scope='Observed-completion local suffix replacement; no future hidden duration read; unchanged geometric trips and speeds; every other accepted commitment fixed')
        result['system']['architecture'] += '; causal observed-completion suffix repair'
        return result


def run(config, policy='FIFO', workers=1, **kwargs):
    if kwargs.get('publish') or kwargs.get('controls') or kwargs.get('live_speed',0):
        raise ValueError('Audited offline computation and numerical replay only')
    return CompletionRepairSimulator(config,policy,workers).run(kwargs.get('cancel'))
