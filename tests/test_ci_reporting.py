"""Verify CI reports actual failed assertions without hiding a failed result."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest

from scripts.run_tests import report_failures


class CiReportingTests(unittest.TestCase):
    def test_failed_assertions_and_errors_have_escaped_annotations_and_summary(self):
        class Synthetic(unittest.TestCase):
            def test_failure(self):
                self.fail('expected 100%\nactual: 0%')

            def test_error(self):
                raise RuntimeError('synthetic error')

        suite = unittest.TestSuite([Synthetic('test_failure'), Synthetic('test_error')])
        result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        self.assertFalse(result.wasSuccessful())
        with tempfile.TemporaryDirectory() as directory:
            summary = Path(directory) / 'summary.md'
            output = io.StringIO()
            with redirect_stdout(output):
                report_failures(result, summary)
            annotations = output.getvalue()
            self.assertEqual(annotations.count('::error '), 2)
            self.assertIn('100%25%0Aactual: 0%25', annotations)
            self.assertIn('file=tests/test_ci_reporting.py,line=', annotations)
            contents = summary.read_text(encoding='utf-8')
            self.assertIn('2 run, 2 failures/errors', contents)
            self.assertIn('expected 100%\nactual: 0%', contents)
            self.assertIn('synthetic error', contents)

    def test_passing_results_do_not_publish_error_annotations(self):
        result = unittest.TestResult()
        output = io.StringIO()
        with redirect_stdout(output):
            report_failures(result)
        self.assertEqual(output.getvalue(), '')
        self.assertTrue(result.wasSuccessful())


if __name__ == '__main__':
    unittest.main()
