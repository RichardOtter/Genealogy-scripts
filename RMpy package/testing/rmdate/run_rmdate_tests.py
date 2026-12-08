#!/usr/bin/env python3
"""Run the RMDate tests and save their results and analysis."""

from collections import defaultdict
from contextlib import redirect_stderr, redirect_stdout
import logging
import sys
import unittest

import rmdate_test_config as config


class AnalysisResult(unittest.TextTestResult):
    """Collect results for the runner's report as each test finishes."""

    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self.outcomes = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.outcomes.append((test, "pass", None))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcomes.append((test, "fail", err))

    def addError(self, test, err):
        super().addError(test, err)
        self.outcomes.append((test, "error", err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.outcomes.append((test, "skip", None))

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.outcomes.append((test, "skip", None))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.outcomes.append((test, "fail", None))


def analyze_results(result, test_data):
    """Summarize individual outcomes using the same data used by the tests."""
    sortdate_order = {
        case.event_id: position
        for position, case in enumerate(sorted(test_data, key=lambda case: case.sortdate))
    }
    analysis = {
        "summary": {
            "total_tests": result.testsRun,
            "status": "OK" if result.wasSuccessful() else "FAILED",
        },
        "by_test_class": defaultdict(lambda: {"pass": 0, "fail": 0, "error": 0, "skip": 0, "total": 0}),
        "by_error_type": defaultdict(int),
        "by_date_type": defaultdict(lambda: {"pass": 0, "fail": 0, "error": 0, "skip": 0}),
        "failure_details": [],
    }

    for test, outcome, err in result.outcomes:
        test_class = type(test).__name__
        class_counts = analysis["by_test_class"][test_class]
        class_counts[outcome] += 1
        class_counts["total"] += 1
        date_case = getattr(test, "date_case", None)
        if date_case is not None:
            analysis["by_date_type"][date_case.date_type][outcome] += 1

        if outcome in ("fail", "error"):
            error_type = err[0].__name__ if err else "UnexpectedSuccess"
            analysis["by_error_type"][error_type] += 1
            analysis["failure_details"].append({
                "type": outcome,
                "test_class": test_class,
                "date_type": date_case.date_type if date_case else "Unknown",
                "event_id": date_case.event_id if date_case else None,
                "sortdate_pos": sortdate_order.get(date_case.event_id) if date_case else None,
                "error": error_type,
                "message": str(err[1]) if err else "Unexpected success",
            })
    return analysis


def format_analysis(analysis):
    """Format the result summary for the console and report file."""
    lines = ["=" * 70, "RMDate TEST RESULTS ANALYSIS", "=" * 70]
    counts = analysis["by_test_class"].values()
    totals = {key: sum(item[key] for item in counts) for key in ("pass", "fail", "error", "skip")}
    total = sum(totals.values())
    pass_rate = totals["pass"] / total * 100 if total else 0
    lines.extend([
        "\n1. SUMMARY STATISTICS",
        "-" * 70,
        f"Total Test Cases: {total}",
        f"Passing: {totals['pass']} ({pass_rate:.1f}%)",
        f"Failing: {totals['fail']}",
        f"Errors: {totals['error']}",
        f"Skipped: {totals['skip']}",
        f"Test Methods: {analysis['summary']['total_tests']}",
        f"Status: {analysis['summary']['status']}",
        "\n2. BREAKDOWN BY TEST CLASS",
        "-" * 70,
    ])
    for test_class, item in sorted(analysis["by_test_class"].items()):
        rate = item["pass"] / item["total"] * 100 if item["total"] else 0
        status = "FAIL" if item["fail"] or item["error"] else "PASS"
        lines.append(
            f"{status:4} {test_class:40} {item['pass']:3}/{item['total']:3} pass "
            f"({rate:5.1f}%)  {item['fail']:3} fail  {item['error']:3} error  {item['skip']:3} skipped"
        )

    lines.extend(["\n3. FAILURE GROUPING BY ERROR TYPE", "-" * 70])
    if analysis["by_error_type"]:
        for error_type, count in sorted(analysis["by_error_type"].items(), key=lambda item: -item[1]):
            lines.append(f"{error_type:40} {count:3} occurrences")
    else:
        lines.append("No errors or failures")

    lines.extend([
        "\n4. TEST CASE ANALYSIS BY DATE TYPE",
        "-" * 70,
        f"{'Date Type':40} {'Pass':>5} {'Fail':>5} {'Error':>5} {'Skip':>5} {'Pass Rate':>10}",
        "-" * 70,
    ])
    for date_type, item in sorted(analysis["by_date_type"].items()):
        date_total = sum(item.values())
        rate = item["pass"] / date_total * 100 if date_total else 0
        lines.append(
            f"{date_type:40} {item['pass']:5} {item['fail']:5} {item['error']:5} "
            f"{item['skip']:5} {rate:9.1f}%"
        )

    if analysis["failure_details"]:
        lines.extend(["\n5. FAILURES AND ERRORS WITH SORTDATE POSITION (ZERO-BASED)", "-" * 70])
        for detail in sorted(
            analysis["failure_details"],
            key=lambda item: (item["sortdate_pos"] is None, item["sortdate_pos"] or 0),
        ):
            event = detail["event_id"] if detail["event_id"] is not None else "?"
            position = detail["sortdate_pos"]
            position_text = f" [Pos {position:3d}]" if position is not None else ""
            lines.append(
                f"{detail['type'].upper():7} Event {event!s:>3}{position_text} | "
                f"{detail['test_class']:30} | {detail['date_type']:20} | {detail['error']}"
            )
    return "\n".join(lines)


def run_tests():
    """Run the RMDate suite and write reports to the configured folder."""
    import test_rmdate

    config.REPORT_FOLDER.mkdir(parents=True, exist_ok=True)
    results_file = config.REPORT_FOLDER / "rmdate_test_results.txt"
    analysis_file = config.REPORT_FOLDER / "rmdate_test_analysis.txt"

    with results_file.open("w", encoding="utf-8") as output:
        handlers = [
            (handler, handler.stream)
            for handler in logging.getLogger().handlers
            if isinstance(handler, logging.StreamHandler)
            and handler.stream in (sys.stdout, sys.stderr)
        ]
        try:
            for handler, _ in handlers:
                handler.setStream(output)
            with redirect_stdout(output), redirect_stderr(output):
                suite = unittest.defaultTestLoader.loadTestsFromModule(test_rmdate)
                result = unittest.TextTestRunner(
                    stream=output, verbosity=2, resultclass=AnalysisResult
                ).run(suite)
        finally:
            for handler, stream in handlers:
                handler.setStream(stream)

    analysis = format_analysis(analyze_results(result, test_rmdate.TEST_DATA))
    print(f"Test results saved to: {results_file}")
    print("\n" + analysis)
    analysis_file.write_text(analysis, encoding="utf-8")
    print(f"Analysis saved to: {analysis_file}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(run_tests())
