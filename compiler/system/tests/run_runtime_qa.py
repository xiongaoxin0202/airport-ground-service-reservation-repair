"""Source-hashed final runtime QA with retained controlled execution evidence."""
from pathlib import Path
import gzip
import hashlib
import io
import json
import sys
import time
import unittest

TESTS = Path(__file__).resolve().parent
M7 = TESTS.parents[1]
sys.path.insert(0, str(TESTS))
import test_live_runtime


def sources():
    paths = ['system/runtime.py', 'system/server.py', 'system/model/tsn_adapter.py',
             'system/model/accelerated/translation_engine.py', 'system/model/apron_sim/scenario.py',
             'system/model/apron_sim/geometry.py', 'system/model/apron_sim/cred.py',
             'system/model/apron_sim/independent_validation.py',
             'system/configs/tsn_stands.json', 'system/configs/selected_policies.json',
             'system/tests/test_live_runtime.py']
    return {name: hashlib.sha256((M7/name).read_bytes()).hexdigest() for name in paths}


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def main():
    before, started, log = sources(), time.perf_counter(), io.StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_live_runtime)
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    after = sources()
    reports = M7/'reports'
    reports.mkdir(parents=True, exist_ok=True)
    (reports/'live_runtime_tests.txt').write_text(log.getvalue(), encoding='utf-8')
    cases = {name: getattr(test_live_runtime.LiveRuntimeTests, name) for name in ('baseline', 'serial', 'parallel')}
    evidence = reports/'live_runtime_controlled_case.json.gz'
    with gzip.open(evidence, 'wt', encoding='utf-8', compresslevel=3) as stream:
        json.dump(dict(source_sha256=before, configuration=test_live_runtime.case(),
                       control_schedule=test_live_runtime.SCHEDULE, cases=cases), stream,
                  ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    report = dict(passed=result.wasSuccessful() and before == after, tests_run=result.testsRun,
                  failures=len(result.failures), errors=len(result.errors), source_unchanged=before == after,
                  source_sha256=before, elapsed_seconds=time.perf_counter()-started,
                  configuration=test_live_runtime.case(), control_schedule=test_live_runtime.SCHEDULE,
                  case_summaries={name: dict(events=len(value['events']), assignments=len(value['assignments']),
                                            completed_flights=value['diagnostics']['completed_flights'],
                                            independent_audit_passed=value['independent_audit']['passed'],
                                            control_audit=value['control_audit'],
                                            events_sha256=signature(value['events']),
                                            assignments_sha256=signature(value['assignments']),
                                            final_state_sha256=signature(value['final_state']))
                                  for name, value in cases.items()},
                  retained_evidence=str(evidence.relative_to(M7)), evidence_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest(),
                  scope='Real simulator runs and actual HTTP-handler methods exercised in process; localhost client connection blocked by environment, so transport not asserted here. Synthetic schematic TSN geometry and moving-point model only.',
                  reproducibility='Initial scenario hash alone describes only the initial configuration. Replay of a controlled run additionally requires ordered controls_applied and event-admission indices. Current accepted routes stay immutable.')
    (reports/'live_runtime_qa.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key:value for key,value in report.items() if key not in ('source_sha256','case_summaries')}, ensure_ascii=False, indent=2))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
