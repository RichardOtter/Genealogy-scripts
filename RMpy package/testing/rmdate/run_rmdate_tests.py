#!/usr/bin/env python3
"""
Launcher script to run RMDate test suite.
Can be run directly or imported as a module.
Saves results to rmdate_test_results.txt in the testing folder.
Includes analysis of test results (summary statistics, failure grouping, test case analysis).
"""

import subprocess
import sys
from pathlib import Path
from collections import defaultdict
import re

sys.path.append(str(Path.resolve(Path(__file__).resolve().parent / '../../../RMpy package')))

import RMpy.common as RMc
import rmdate_test_config as config


def _load_test_data_sortdate_order() -> dict:
    """Load test data sorted by SortDate and create event_id -> position mapping."""
    db_path = config.TEST_DATABASE_PATH

    if not db_path.exists():
        raise RMc.RM_Py_Exception(
            f'ERROR: Database path not found:\n"{db_path}"\n'
            f"Set RMDATE_TEST_DATA_FOLDER environment variable if path differs."
        )

    db_connection = RMc.create_db_connection(db_path, None)
    db_cursor = db_connection.cursor()

    sql_stmt = """
    SELECT EventID, ftt.Name, et.Date, et.SortDate, et.Details
    FROM EventTable AS et
    INNER JOIN FactTypeTable AS ftt ON et.EventType = ftt.FactTypeID
    ORDER BY et.SortDate ASC;
    """
    db_cursor.execute(sql_stmt)

    sortdate_order = {}
    position = 1
    for row in db_cursor:
        event_id = row[0]
        sortdate_order[event_id] = position
        position += 1

    db_connection.close()
    return sortdate_order


def _get_test_case_counts_per_class() -> dict:
    """Get the number of test cases each test class has by loading test data."""
    test_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(test_dir))
    
    try:
        # Import the test module to use its data loading functions
        import test_rmdate
        
        # Load test data using the same process as the test classes
        test_data = test_rmdate._load_test_data_from_db()
        test_data = test_rmdate._order_test_data(test_data)
        test_data_filtered = [
            tc for tc in test_data
            if tc.date_type not in config.SKIP_DATE_TYPES
            and tc.event_id not in config.SKIP_EVENT_IDS
        ]
        
        num_test_cases = len(test_data_filtered)
        
        # All test classes use the same filtered test data for subtests
        # (TestSystemDates is the only one without subtests)
        counts = {
            'TestEnglishDateFromRMDate': num_test_cases,
            'TestRMDateFromSortDate': num_test_cases,
            'TestSortDateFromRMDate': num_test_cases,
            'TestDateRoundTrips': num_test_cases,
            'TestSystemDates': 1  # One test for today's date
        }
        
        return counts
    except Exception as e:
        # If we can't load, return empty dict
        return {}

def run_tests():
    """Run the RMDate test suite and save results to rmdate_test_results.txt."""
    # Script is in the testing folder, so test_dir is the same as script's directory
    test_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(test_dir))
    
    # Load SortDate ordering and test case counts
    try:
        sortdate_order = _load_test_data_sortdate_order()
    except Exception as e:
        print(f"Warning: Could not load SortDate ordering: {e}")
        sortdate_order = {}
    
    try:
        test_case_counts = _get_test_case_counts_per_class()
    except Exception as e:
        print(f"Warning: Could not load test case counts: {e}")
        test_case_counts = {}
    
    # Save results to rmdate_test_results.txt in the testing folder
    results_file = test_dir / "rmdate_test_results.txt"
    
    with open(results_file, "w", encoding="utf-8") as f:
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "test_rmdate", "-v"],
            cwd=test_dir,
            stdout=f,
            stderr=subprocess.STDOUT
        )
    
    print(f"Test results saved to: {results_file}")
    
    # Analyze results
    analysis = analyze_results(results_file, sortdate_order, test_case_counts)
    
    # Print analysis to console
    print_analysis(analysis)
    
    # Save analysis to separate file
    analysis_file = test_dir / "rmdate_test_analysis.txt"
    with open(analysis_file, "w", encoding="utf-8") as f:
        f.write(format_analysis(analysis))
    print(f"Analysis saved to: {analysis_file}")
    
    return result.returncode


def analyze_results(results_file, sortdate_order=None, test_case_counts=None):
    """Parse test results and generate analysis."""
    if sortdate_order is None:
        sortdate_order = {}
    if test_case_counts is None:
        test_case_counts = {}
    
    with open(results_file, "r", encoding="utf-8") as f:
        content = f.read()
    
    analysis = {
        "summary": {},
        "by_test_class": defaultdict(lambda: {"pass": 0, "fail": 0, "error": 0, "total": 0}),
        "by_error_type": defaultdict(int),
        "by_date_type": defaultdict(lambda: {"pass": 0, "fail": 0, "error": 0}),
        "failure_details": [],
        "sortdate_order": sortdate_order,
        "test_case_counts": test_case_counts
    }
    
    # Extract summary line (Ran X tests)
    ran_match = re.search(r"Ran (\d+) tests", content)
    if ran_match:
        analysis["summary"]["total_tests"] = int(ran_match.group(1))
    
    # Extract final result line (OK or FAILED)
    final_match = re.search(r"(OK|FAILED) \(([^)]+)\)", content)
    if final_match:
        status = final_match.group(1)
        analysis["summary"]["status"] = status
        
        # Parse error/failure counts
        counts_str = final_match.group(2)
        for count_match in re.finditer(r"(\w+)=(\d+)", counts_str):
            key, value = count_match.groups()
            analysis["summary"][key] = int(value)
    else:
        # Maybe it's just OK with no details
        if "OK" in content:
            analysis["summary"]["status"] = "OK"
    
    # First, initialize all test classes with their expected test case counts
    test_case_counts = analysis.get("test_case_counts", {})
    for test_class, total in test_case_counts.items():
        analysis["by_test_class"][test_class]["total"] = total
    
    # Extract passing tests by parsing line-by-line
    # Track the current test being processed
    lines = content.split('\n')
    current_test_class = None
    current_test_name = None
    current_date_type = None
    test_name_pattern = re.compile(r'^(test_\w+|test_\w+) \(test_rmdate\.(\w+)\.[\w_]+\)')
    
    for i, line in enumerate(lines):
        # Check if this line starts a new test
        test_match = test_name_pattern.match(line)
        if test_match:
            current_test_name, current_test_class = test_match.groups()
            current_date_type = None
            
            # Check if there's a date_type parameter on this line
            date_type_match = re.search(r"date_type='([^']+)'", line)
            if date_type_match:
                current_date_type = date_type_match.group(1)
        
        # Check if this line contains "ok" (indicating test passed)
        # It could be "... ok" on the same line or just "ok" on its own line
        elif line.strip() == "ok" or "... ok" in line:
            if current_test_class:
                # For tests that use subtests, if it shows "ok", ALL subtests passed
                total_for_class = test_case_counts.get(current_test_class, 1)
                analysis["by_test_class"][current_test_class]["pass"] = total_for_class
    
    # Count total passes
    total_passes = sum(counts["pass"] for counts in analysis["by_test_class"].values())
    analysis["summary"]["passed"] = total_passes
    
    # Extract ERROR details
    error_pattern = r"ERROR: (.+?)\n.*?\n.*?\n(.*?)\n\n"
    for match in re.finditer(error_pattern, content, re.DOTALL):
        test_info = match.group(1)
        error_msg = match.group(2).strip()
        
        # Extract test class, date_type, and event_id
        test_class_match = re.search(r"test_rmdate\.(\w+)\.", test_info)
        date_type_match = re.search(r"date_type='([^']+)'", test_info)
        event_id_match = re.search(r"event_id=(\d+)", test_info)
        
        test_class = test_class_match.group(1) if test_class_match else "Unknown"
        date_type = date_type_match.group(1) if date_type_match else "Unknown"
        event_id = int(event_id_match.group(1)) if event_id_match else None
        
        # Get SortDate position
        sortdate_pos = sortdate_order.get(event_id, None) if event_id else None
        
        analysis["by_test_class"][test_class]["error"] += 1
        analysis["by_date_type"][date_type]["error"] += 1
        
        # Extract error type
        error_type_match = re.search(r"(\w+Error): ", error_msg)
        if error_type_match:
            error_type = error_type_match.group(1)
        else:
            error_type = error_msg.split('\n')[0][:50]
        
        analysis["by_error_type"][error_type] += 1
        
        # Store failure details
        analysis["failure_details"].append({
            "type": "error",
            "test_class": test_class,
            "date_type": date_type,
            "event_id": event_id,
            "sortdate_pos": sortdate_pos,
            "error": error_type,
            "message": error_msg.split('\n')[0][:100]
        })
    
    # Extract FAIL details
    fail_pattern = r"FAIL: (.+?)\n.*?\n.*?\n(.*?)\n\n"
    for match in re.finditer(fail_pattern, content, re.DOTALL):
        test_info = match.group(1)
        error_msg = match.group(2).strip()
        
        # Extract test class, date_type, and event_id
        test_class_match = re.search(r"test_rmdate\.(\w+)\.", test_info)
        date_type_match = re.search(r"date_type='([^']+)'", test_info)
        event_id_match = re.search(r"event_id=(\d+)", test_info)
        
        test_class = test_class_match.group(1) if test_class_match else "Unknown"
        date_type = date_type_match.group(1) if date_type_match else "Unknown"
        event_id = int(event_id_match.group(1)) if event_id_match else None
        
        # Get SortDate position
        sortdate_pos = sortdate_order.get(event_id, None) if event_id else None
        
        analysis["by_test_class"][test_class]["fail"] += 1
        analysis["by_date_type"][date_type]["fail"] += 1
        
        # Extract assertion error type
        error_type = "AssertionError"
        analysis["by_error_type"][error_type] += 1
        
        # Store failure details
        analysis["failure_details"].append({
            "type": "failure",
            "test_class": test_class,
            "date_type": date_type,
            "event_id": event_id,
            "sortdate_pos": sortdate_pos,
            "error": error_type,
            "message": error_msg.split('\n')[0][:100]
        })
    
    # Calculate pass count for each test class as: total - fail - error
    # (or use the pass count already set if it shows "ok")
    for test_class, counts in analysis["by_test_class"].items():
        if counts["pass"] == 0:  # Not explicitly set by "ok" detection
            counts["pass"] = max(0, counts["total"] - counts["fail"] - counts["error"])
    
    return analysis


def print_analysis(analysis):
    """Print analysis to console."""
    print("\n" + "="*70)
    print("TEST RESULTS ANALYSIS")
    print("="*70)
    
    # Summary
    print("\n1. SUMMARY STATISTICS")
    print("-" * 70)
    summary = analysis["summary"]
    
    # Calculate total test cases by summing from test class breakdown
    total_test_cases = 0
    total_pass_cases = 0
    total_fail_cases = 0
    total_error_cases = 0
    for counts in analysis["by_test_class"].values():
        total_pass_cases += counts["pass"]
        total_fail_cases += counts["fail"]
        total_error_cases += counts["error"]
        total_test_cases += counts["pass"] + counts["fail"] + counts["error"]
    
    total = summary.get("total_tests", 0)
    
    if total_test_cases > 0:
        pass_rate = (total_pass_cases / total_test_cases * 100)
        print(f"Total Test Cases: {total_test_cases}")
        print(f"Passing: {total_pass_cases} ({pass_rate:.1f}%)")
        print(f"Failing: {total_fail_cases}")
        print(f"Errors: {total_error_cases}")
        print(f"Test Methods: {total}")
        print(f"Status: {summary.get('status', 'Unknown')}")
    
    # By Test Class
    print("\n2. BREAKDOWN BY TEST CLASS")
    print("-" * 70)
    for test_class in sorted(analysis["by_test_class"].keys()):
        counts = analysis["by_test_class"][test_class]
        total_in_class = counts.get("total", counts["pass"] + counts["fail"] + counts["error"])
        pass_rate = (counts["pass"] / total_in_class * 100) if total_in_class > 0 else 0
        status = "✅ PASS" if counts["fail"] == 0 and counts["error"] == 0 else "❌ FAIL"
        print(f"{status} {test_class:40} {counts['pass']:3}/{total_in_class:3} pass ({pass_rate:5.1f}%)  {counts['fail']:3} fail  {counts['error']:3} error")
    
    # By Error Type
    print("\n3. FAILURE GROUPING BY ERROR TYPE")
    print("-" * 70)
    if analysis["by_error_type"]:
        for error_type in sorted(analysis["by_error_type"].keys(), key=lambda x: analysis["by_error_type"][x], reverse=True):
            count = analysis["by_error_type"][error_type]
            print(f"{error_type:40} {count:3} occurrences")
    else:
        print("No errors or failures")
    
    # By Date Type (top failing)
    print("\n4. TEST CASE ANALYSIS BY DATE TYPE")
    print("-" * 70)
    print(f"{'Date Type':40} {'Pass':>5} {'Fail':>5} {'Error':>5} {'Pass Rate':>10}")
    print("-" * 70)
    
    # Sort by pass rate (ascending) to show worst first
    date_types_sorted = sorted(
        analysis["by_date_type"].items(),
        key=lambda x: (x[1]["pass"] / (x[1]["pass"] + x[1]["fail"] + x[1]["error"]) if (x[1]["pass"] + x[1]["fail"] + x[1]["error"]) > 0 else 0)
    )
    
    for date_type, counts in date_types_sorted:
        total = counts["pass"] + counts["fail"] + counts["error"]
        if total > 0:
            pass_rate = (counts["pass"] / total * 100)
            print(f"{date_type:40} {counts['pass']:>5} {counts['fail']:>5} {counts['error']:>5} {pass_rate:>9.1f}%")


def format_analysis(analysis):
    """Format analysis as a string for file output."""
    lines = []
    
    lines.append("=" * 70)
    lines.append("RMDate TEST RESULTS ANALYSIS")
    lines.append("=" * 70)
    
    # Summary
    lines.append("\n1. SUMMARY STATISTICS")
    lines.append("-" * 70)
    summary = analysis["summary"]
    
    # Calculate total test cases by summing from test class breakdown
    total_test_cases = 0
    total_pass_cases = 0
    total_fail_cases = 0
    total_error_cases = 0
    for counts in analysis["by_test_class"].values():
        total_pass_cases += counts["pass"]
        total_fail_cases += counts["fail"]
        total_error_cases += counts["error"]
        total_test_cases += counts["pass"] + counts["fail"] + counts["error"]
    
    total = summary.get("total_tests", 0)
    
    if total_test_cases > 0:
        pass_rate = (total_pass_cases / total_test_cases * 100)
        lines.append(f"Total Test Cases: {total_test_cases}")
        lines.append(f"Passing: {total_pass_cases} ({pass_rate:.1f}%)")
        lines.append(f"Failing: {total_fail_cases}")
        lines.append(f"Errors: {total_error_cases}")
        lines.append(f"Test Methods: {total}")
        lines.append(f"Status: {summary.get('status', 'Unknown')}")
    
    # By Test Class
    lines.append("\n2. BREAKDOWN BY TEST CLASS")
    lines.append("-" * 70)
    for test_class in sorted(analysis["by_test_class"].keys()):
        counts = analysis["by_test_class"][test_class]
        total_in_class = counts.get("total", counts["pass"] + counts["fail"] + counts["error"])
        pass_rate = (counts["pass"] / total_in_class * 100) if total_in_class > 0 else 0
        status = "PASS" if counts["fail"] == 0 and counts["error"] == 0 else "FAIL"
        lines.append(f"{status:4} {test_class:40} {counts['pass']:3}/{total_in_class:3} pass ({pass_rate:5.1f}%)  {counts['fail']:3} fail  {counts['error']:3} error")
    
    # By Error Type
    lines.append("\n3. FAILURE GROUPING BY ERROR TYPE")
    lines.append("-" * 70)
    if analysis["by_error_type"]:
        for error_type in sorted(analysis["by_error_type"].keys(), key=lambda x: analysis["by_error_type"][x], reverse=True):
            count = analysis["by_error_type"][error_type]
            lines.append(f"{error_type:40} {count:3} occurrences")
    else:
        lines.append("No errors or failures")
    
    # By Date Type
    lines.append("\n4. TEST CASE ANALYSIS BY DATE TYPE")
    lines.append("-" * 70)
    lines.append(f"{'Date Type':40} {'Pass':>5} {'Fail':>5} {'Error':>5} {'Pass Rate':>10}")
    lines.append("-" * 70)
    
    date_types_sorted = sorted(
        analysis["by_date_type"].items(),
        key=lambda x: (x[1]["pass"] / (x[1]["pass"] + x[1]["fail"] + x[1]["error"]) if (x[1]["pass"] + x[1]["fail"] + x[1]["error"]) > 0 else 0)
    )
    
    for date_type, counts in date_types_sorted:
        total = counts["pass"] + counts["fail"] + counts["error"]
        if total > 0:
            pass_rate = (counts["pass"] / total * 100)
            lines.append(f"{date_type:40} {counts['pass']:>5} {counts['fail']:>5} {counts['error']:>5} {pass_rate:>9.1f}%")
    
    # Failure Details with SortDate positions
    if analysis["failure_details"]:
        lines.append("\n5. FAILURES AND ERRORS WITH SORTDATE POSITION")
        lines.append("-" * 70)
        
        # Sort by SortDate position for context
        sorted_failures = sorted(
            analysis["failure_details"],
            key=lambda x: (x["sortdate_pos"] if x["sortdate_pos"] is not None else 999999)
        )
        
        for detail in sorted_failures:
            event_id = detail.get("event_id", "?")
            sortdate_pos = detail.get("sortdate_pos", "?")
            test_type = detail["type"].upper()
            test_class = detail["test_class"]
            date_type = detail["date_type"]
            error = detail["error"]
            
            if sortdate_pos != "?":
                pos_str = f"Event {event_id:3d} [Pos {sortdate_pos:3d}]"
            else:
                pos_str = f"Event {event_id:>3s}"
            
            lines.append(f"{test_type:7} {pos_str} | {test_class:30} | {date_type:20} | {error}")
    
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(run_tests())
