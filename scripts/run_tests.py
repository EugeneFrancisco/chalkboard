#!/usr/bin/env python3
"""Run standard unittest discovery with useful failure summaries on GitHub CI."""
from __future__ import annotations

import inspect
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def escape_annotation(value, property=False):
    value = str(value).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
    return value.replace(':', '%3A').replace(',', '%2C') if property else value


def test_location(test):
    try:
        cls = test.__class__
        method = getattr(cls, test._testMethodName)
        path = Path(inspect.getsourcefile(method)).resolve().relative_to(ROOT)
        line = inspect.getsourcelines(method)[1]
        return path.as_posix(), line
    except (AttributeError, TypeError, ValueError, OSError):
        return None


def report_failures(result, summary_path=None):
    """Expose fixture-only tracebacks in check annotations and the job summary."""
    failures = [*result.failures, *result.errors]
    sections = [f'## Tests: {result.testsRun} run, {len(failures)} failures/errors\n']
    for test, traceback in failures:
        properties = 'title=' + escape_annotation(test.id(), property=True)
        location = test_location(test)
        if location:
            path, line = location
            properties += f',file={escape_annotation(path, property=True)},line={line}'
        print(f'::error {properties}::{escape_annotation(traceback)}', flush=True)
        sections.append(f'### {test.id()}\n\n```text\n{traceback.rstrip()}\n```\n')
    if summary_path:
        with Path(summary_path).open('a', encoding='utf-8') as stream:
            stream.write('\n'.join(sections) + '\n')


def main():
    suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        report_failures(result, os.environ.get('GITHUB_STEP_SUMMARY'))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
