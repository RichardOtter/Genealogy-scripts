"""Tests for RMDate test generation and runner reporting."""

import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import rmdate_test_config as config
import run_rmdate_tests as runner
import test_rmdate


class TestRunnerConfiguration(unittest.TestCase):
    def test_individual_tests_follow_configured_filters(self):
        included = {
            f"test_event_{case.event_id}" for case in test_rmdate.TEST_DATA
            if case.date_type not in config.SKIP_DATE_TYPES
            and case.event_id not in config.SKIP_EVENT_IDS
        }
        for test_class in (
            test_rmdate.TestDateRoundTrips,
            test_rmdate.TestEnglishDateFromRMDate,
            test_rmdate.TestRMDateFromSortDate,
            test_rmdate.TestSortDateFromRMDate,
        ):
            with self.subTest(test_class=test_class.__name__):
                names = unittest.defaultTestLoader.getTestCaseNames(test_class)
                self.assertEqual(included, set(names))

    def test_runner_loads_database_once(self):
        script = """
import contextlib
import io
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[2])
import RMpy.common as common
import rmdate_test_config as config
import run_rmdate_tests as runner
config.REPORT_FOLDER = Path(sys.argv[1])
with patch.object(common, "create_db_connection", wraps=common.create_db_connection) as connect:
    with contextlib.redirect_stdout(io.StringIO()):
        runner.run_tests()
    assert connect.call_count == 1, f"Database connections: {connect.call_count}"
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            result = subprocess.run(
                [sys.executable, "-c", script, temp_dir, str(Path(__file__).resolve().parents[2])],
                cwd=Path(__file__).resolve().parent,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_runner_reports_individual_outcomes(self):
        first = test_rmdate.DateTestCase(101, "first", "", 20, "")
        second = test_rmdate.DateTestCase(102, "second", "", 10, "")

        class ExampleTest(unittest.TestCase):
            def test_pass(self):
                self.date_case = first

            def test_failure(self):
                self.date_case = first
                self.fail("example failure")

            def test_error(self):
                self.date_case = second
                raise ValueError("example error")

        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ExampleTest)
        with tempfile.TemporaryDirectory() as temp_dir:
            report_folder = Path(temp_dir) / "reports"
            with (
                patch.object(config, "REPORT_FOLDER", report_folder),
                patch.object(test_rmdate, "TEST_DATA", [first, second]),
                patch.object(unittest.defaultTestLoader, "loadTestsFromModule", return_value=suite),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(1, runner.run_tests())

            results = (report_folder / "rmdate_test_results.txt").read_text(encoding="utf-8")
            analysis = (report_folder / "rmdate_test_analysis.txt").read_text(encoding="utf-8")
            self.assertIn("Ran 3 tests", results)
            self.assertIn("Total Test Cases: 3", analysis)
            self.assertIn("Passing: 1", analysis)
            self.assertIn("Failing: 1", analysis)
            self.assertIn("Errors: 1", analysis)
            self.assertIn("Status: FAILED", analysis)
            self.assertIn("AssertionError", analysis)
            self.assertIn("ValueError", analysis)
            self.assertIn("SORTDATE POSITION (ZERO-BASED)", analysis)
            self.assertLess(analysis.index("Event 102 [Pos   0]"), analysis.index("Event 101 [Pos   1]"))


if __name__ == "__main__":
    unittest.main()
