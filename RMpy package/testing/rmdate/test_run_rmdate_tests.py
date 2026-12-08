"""Tests for the RMDate test runner configuration."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import rmdate_test_config as config
import run_rmdate_tests as runner
import test_rmdate


class TestRunnerConfiguration(unittest.TestCase):
    def test_counts_use_filters(self):
        cases = [
            test_rmdate.DateTestCase(1, "included", "", 0, ""),
            test_rmdate.DateTestCase(2, "skipped", "", 0, ""),
            test_rmdate.DateTestCase(3, "included", "", 0, ""),
            test_rmdate.DateTestCase(4, "included", "", 0, ""),
        ]
        with (
            patch.object(test_rmdate, "_load_test_data_from_db", return_value=cases),
            patch.object(config, "SKIP_DATE_TYPES", ("skipped",)),
            patch.object(config, "SKIP_EVENT_IDS", (3,)),
        ):
            counts = runner._get_test_case_counts_per_class()

        self.assertEqual(2, counts["TestDateRoundTrips"])
        self.assertEqual(2, counts["TestEnglishDateFromRMDate"])
        self.assertEqual(2, counts["TestRMDateFromSortDate"])
        self.assertEqual(2, counts["TestSortDateFromRMDate"])

    def test_runner_writes_to_configured_report_folder(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            report_folder = Path(temp_dir) / "reports"

            def run_subprocess(*args, **kwargs):
                kwargs["stdout"].write("Ran 1 tests\n\nOK\n")
                return unittest.mock.Mock(returncode=0)

            with (
                patch.object(config, "REPORT_FOLDER", report_folder),
                patch.object(runner, "_load_test_data_sortdate_order", return_value={}),
                patch.object(runner, "_get_test_case_counts_per_class", return_value={}),
                patch.object(runner.subprocess, "run", side_effect=run_subprocess),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(0, runner.run_tests())

            self.assertIn("Ran 1 tests", (report_folder / "rmdate_test_results.txt").read_text())
            self.assertIn("TEST RESULTS ANALYSIS", (report_folder / "rmdate_test_analysis.txt").read_text())


if __name__ == "__main__":
    unittest.main()
