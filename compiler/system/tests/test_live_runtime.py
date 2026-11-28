"""Independent causal-control, streaming and local-API contract tests."""
from pathlib import Path
import copy
import io
import json
import math
import queue
import sys
import time
import unittest

SYSTEM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SYSTEM))
import runtime
import server


def case():
    return dict(seed=20261024, scale='S', layout='tsn', n_stands=6, n_flights=6,
                horizon_seconds=12000, arrival_window_seconds=1200,
                schedule_turnaround_seconds=3600, candidate_vehicle_limit=1,
                fidelity='full', shield=True, hash_each_event=False,
                visibility_speed_factor=1.)


SCHEDULE = [dict(event_index=80, values=dict(visibility_speed_factor=.55)),
            dict(event_index=180, values=dict(policy='NOEXT_ROBUST'))]


class LiveRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.messages = []
        cls.baseline = runtime.run(case(), workers=1)
        cls.serial = runtime.run(case(), workers=1, control_schedule=copy.deepcopy(SCHEDULE), publish=cls.messages.append)
        cls.parallel = runtime.run(case(), workers=2, control_schedule=copy.deepcopy(SCHEDULE))

    def test_controlled_serial_parallel_full_semantic_equality(self):
        for key in ('events', 'assignments', 'initial_state', 'final_state', 'reservations', 'controls_applied'):
            self.assertEqual(self.serial[key], self.parallel[key], key)
        self.assertTrue(self.serial['independent_audit']['passed'])
        self.assertTrue(self.parallel['independent_audit']['passed'])

    def test_prefix_before_first_control_is_immutable(self):
        self.assertEqual(self.baseline['events'][:80], self.serial['events'][:80])
        old = {a['id']: a for a in self.baseline['assignments']}
        admitted = [e['payload']['assignment'] for e in self.serial['events'][:80] if 'assignment' in e['payload']]
        self.assertGreater(len(admitted), 0)
        for assignment in admitted:
            self.assertEqual(old[assignment['id']], assignment)

    def test_controls_have_exact_event_admission_boundaries(self):
        self.assertEqual([x['event_index'] for x in self.serial['controls_applied']], [80, 180])
        self.assertEqual([x['values'] for x in self.serial['controls_applied']], [x['values'] for x in SCHEDULE])

    def test_per_admission_kinematics_after_visibility_change(self):
        self.assertTrue(self.serial['control_audit']['passed'])
        self.assertGreater(self.serial['control_audit']['checked_route_segments'], 0)
        count = 0
        accel, brake = self.serial['config']['acceleration_mps2'], self.serial['config']['braking_mps2']
        vehicles = {x['id']: x for x in self.serial['vehicles']}
        for index, event in enumerate(self.serial['events']):
            a = event['payload'].get('assignment')
            if a is None:
                continue
            factor = 1. if index < 80 else .55
            limit = vehicles[a['vehicle_id']]['speed_mps']*factor
            ramp = .5*limit*limit*(1/accel+1/brake)
            for segment in a['route_segments']:
                length = segment['distance_m']
                if length >= ramp:
                    seconds = limit/accel+limit/brake+(length-ramp)/limit
                else:
                    peak = math.sqrt(2*length/(1/accel+1/brake))
                    seconds = peak/accel+peak/brake
                self.assertEqual(segment['end']-segment['start'], max(1, math.ceil(seconds)))
                count += index >= 80
        self.assertGreater(count, 0)

    def test_initial_stream_scene_does_not_change_after_controls(self):
        scene = next(x['scene'] for x in self.messages if x['type'] == 'scene')
        self.assertEqual(scene['config']['visibility_speed_factor'], 1.)

    def test_scene_omits_hidden_service_and_future_outage_fields(self):
        scene = next(x['scene'] for x in self.messages if x['type'] == 'scene')
        forbidden = {'duration', 'base_duration', 'failure', 'repair_seconds', 'service_was_clipped'}
        for task in scene['tasks']:
            self.assertFalse(forbidden.intersection(task))
            self.assertIn('predicted_duration', task)
            self.assertIn('reservation_duration', task)
        for vehicle in scene['vehicles']:
            self.assertNotIn('outage_windows', vehicle)

    def test_stream_dispatch_payloads_and_ongoing_assignments_mask_future(self):
        checked = 0
        for message in self.messages:
            if message['type'] != 'progress':
                continue
            for event in message['events']:
                a = event['payload'].get('assignment')
                if a is not None:
                    self.assertNotIn('duration', a)
                    self.assertIsNone(a['completion_time'])
                    self.assertEqual(a['service_end'], a['planned_service_end'])
                    checked += 1
            for a in message['assignments']:
                if a['completion_time'] is None:
                    self.assertNotIn('duration', a)
                    self.assertEqual(a['service_end'], a['planned_service_end'])
                    self.assertTrue(all(x['end'] == a['planned_service_end'] for x in a['stand_reservations']))
        self.assertGreater(checked, 0)

    def test_cancel_restores_main_queue_proxy(self):
        module = runtime.get_engine()
        original = module.heapq
        with self.assertRaises(runtime.Cancelled):
            runtime.run(case(), workers=2, cancel=lambda: True)
        self.assertIs(module.heapq, original)

    def test_paced_wait_can_be_cancelled_promptly(self):
        started = time.perf_counter()
        with self.assertRaises(runtime.Cancelled):
            runtime.run(case(), cancel=lambda: time.perf_counter()-started > .1, live_speed=1.)
        self.assertLess(time.perf_counter()-started, 3.)


class LocalControlAPITests(unittest.TestCase):
    def setUp(self):
        self.inbox = queue.Queue()
        server.JOBS['qa_contract'] = dict(execution_mode='live', status='running', _inbox=self.inbox)

    def tearDown(self):
        server.JOBS.pop('qa_contract', None)

    def post(self, values):
        # Exercise the actual handler method without opening a network socket.
        # Localhost connections are restricted in this execution environment.
        body = json.dumps(dict(id='qa_contract', **values)).encode('utf-8')
        handler = server.Handler.__new__(server.Handler)
        handler.path = '/api/control'
        handler.headers = {'Content-Length': str(len(body))}
        handler.rfile = io.BytesIO(body)
        captured = []
        handler.send_json = lambda value, code=200: captured.append((code, value))
        handler.do_POST()
        return captured[-1]

    def test_only_supported_control_fields_reach_live_queue(self):
        status, value = self.post(dict(visibility_speed_factor=.55, duration=1,
                                      repair_seconds=0, outage_windows=[], service_duration_scale=99,
                                      scenario=dict(tasks=[dict(duration=1)])))
        self.assertEqual(status, 200)
        self.assertEqual(self.inbox.get_nowait(), dict(visibility_speed_factor=.55))
        self.assertEqual(value['values'], dict(visibility_speed_factor=.55))

    def test_hidden_service_control_alone_is_rejected(self):
        status, value = self.post(dict(duration=1, failure=False, outage_windows=[]))
        self.assertEqual(status, 400)
        self.assertTrue(self.inbox.empty())

    def test_control_value_ranges_and_types_are_checked(self):
        for values in (dict(visibility_speed_factor=0), dict(visibility_speed_factor=True),
                       dict(live_speed=float('nan')), dict(live_speed=float('inf')),
                       dict(policy='not_a_policy')):
            status, _ = self.post(values)
            self.assertEqual(status, 400, str(values))
        self.assertTrue(self.inbox.empty())

    def test_initial_request_whitelist_excludes_hidden_model_overrides(self):
        config, *_ = server.validate_request(dict(duration=1, failure_rate=1,
                                                 scenario=dict(tasks=[dict(duration=1)]),
                                                 outage_windows=[]))
        for key in ('duration', 'failure_rate', 'scenario', 'outage_windows'):
            self.assertNotIn(key, config)


if __name__ == '__main__':
    unittest.main()
