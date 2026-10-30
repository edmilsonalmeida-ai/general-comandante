"""Run all local tests and write a technical receipt, never a homologation."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from datetime import datetime, timezone


def acceptable(result):
    return (result.testsRun > 0 and result.wasSuccessful() and
            not result.skipped and not result.expectedFailures and
            not result.unexpectedSuccesses)


def main():
    root = Path(__file__).resolve().parent
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=False)
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(root), pattern='test_*.py')
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    log = stream.getvalue()
    (output / 'tests.log').write_text(log, encoding='utf-8')
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(root.glob('*.py'))}
    receipt = dict(protocol='GENERAL-ACADEMICO-CE-20261030-001',
                   contract='GENERAL_TECHNICAL_TEST_RECEIPT_V1',
                   recorded_at=datetime.now(timezone.utc).isoformat(),
                   commit=os.environ.get('GENERAL_COMMIT', 'LOCAL_UNVERSIONED'),
                   run_id=os.environ.get('GITHUB_RUN_ID'),
                   tests_run=result.testsRun, failures=len(result.failures),
                   errors=len(result.errors), skipped=len(result.skipped),
                   expected_failures=len(result.expectedFailures),
                   unexpected_successes=len(result.unexpectedSuccesses),
                   technical_tests_passed=acceptable(result),
                   operational_homologation=False, academic_approval=False,
                   independent_review=False, external_calls_observed='NOT_INSTRUMENTED',
                   model_adapters_invoked=False, source_sha256=hashes,
                   log_sha256=hashlib.sha256(log.encode()).hexdigest(),
                   scope='UNIT_TESTS_ONLY; NO MANUSCRIPT OR MODEL EXECUTION')
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
    files = sorted(output.iterdir())
    (output / 'SHA256SUMS').write_text(''.join(
        hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in files))
    print(log, end='')
    return 0 if acceptable(result) else 1


if __name__ == '__main__':
    raise SystemExit(main())
