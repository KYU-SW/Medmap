"""Run existing synthetic suites without suppressing failed suites or stale tests."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

H = Path(__file__).resolve().parents[1]
SUITES = ('test_p0_defects', 'test_followup_v2', 'test_followup', 'test_roles', 'test_argumentation',
          'test_evaluator', 'test_catalog', 'test_integration', 'test_acquire84', 'test_mds',
          'test_v02', 'test_v03', 'test_r85', 'test_scoring85', 'test_contract85', 'test_e2e85', 'test_properties')
LINE = re.compile(r'^\[?(PASS|FAIL)\]?\s+(\S+)')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tag', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.tag):
        raise ValueError('Invalid tag')
    logs = H / 'logs' / args.tag
    logs.mkdir(exist_ok=False)
    target = H / 'outputs' / ('regression86_' + args.tag + '.json')
    if target.exists():
        raise RuntimeError('Refusing overwrite')
    rows = []
    for suite in SUITES:
        command = [sys.executable, '-I', str(H / 'tests' / (suite + '.py'))]
        if suite == 'test_properties':
            command.append('40')  # same configuration as historical regression85
        start = time.perf_counter()
        path = logs / (suite + '.log')
        with path.open('x') as stream:
            rc = subprocess.call(command, cwd=H, stdout=stream, stderr=subprocess.STDOUT)
        checks = [match.groups() for line in path.read_text().splitlines() if (match := LINE.match(line.strip()))]
        failures = [key for status, key in checks if status == 'FAIL']
        status = 'FAIL' if rc != 0 or failures else ('PASS' if checks else 'UNVERIFIED')
        row = {'suite': suite, 'exit_code': rc, 'seconds': time.perf_counter() - start,
               'status': status, 'checks': len(checks), 'failed_check_ids': failures}
        rows.append(row)
        with (logs / (suite + '.status.json')).open('x') as stream:
            json.dump(row, stream)
        print(suite, status, rc, flush=True)
    result = {'synthetic_only': True, 'suites': rows, 'n_expected': len(SUITES),
              'n_pass': sum(row['status'] == 'PASS' for row in rows),
              'n_fail': sum(row['status'] == 'FAIL' for row in rows),
              'n_unverified': sum(row['status'] == 'UNVERIFIED' for row in rows)}
    with target.open('x') as stream:
        json.dump(result, stream, indent=2)
    return int(result['n_fail'] > 0 or result['n_unverified'] > 0)


if __name__ == '__main__':
    raise SystemExit(main())
