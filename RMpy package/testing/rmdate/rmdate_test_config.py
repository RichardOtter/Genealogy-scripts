"""
Configuration for RMDate test suite.
Centralizes test data paths, logging, and test parameters.
"""

from pathlib import Path
import os

# Test data database configuration
TEST_DATA_FOLDER = Path(os.getenv(
    'RMDATE_TEST_DATA_FOLDER',
    r"C:\Users\rotter\dev\Genealogy\Test Data\RMDate and SortDate test data"
))
TEST_DATA_FILENAME = "TEST DATA RMDates -format_v12 -FROM dumpID2026-12-08-1316  -v004 -RW.rmtree"
TEST_DATABASE_PATH = TEST_DATA_FOLDER / TEST_DATA_FILENAME

# Logging and reporting
REPORT_FOLDER = Path(__file__).resolve().parent / "Result_Reports"
REPORT_FOLDER.mkdir(exist_ok=True)

# Test data filtering - skip these date types
SKIP_DATE_TYPES = (
    'C_JulGeor', 'Std_1 FAIL differ',
    'Std_1_Conf', 'Std_1_Mod+Conf', 'Std_2_Mod+Conf'  # Confidence codes not stored in SortDate
)

# Skip specific events due to known database bugs or non-round-trippable formats
SKIP_EVENT_IDS = (
    66,   # Largest date (9999): has incorrect SortDate in database ($NG notation)
    34,   # T-type (text) date: cannot distinguish from '.' when decoding max sortdate
    83,   # T-type (text) date: cannot distinguish from '.' when decoding max sortdate
)

# Logging configuration
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_LEVEL = "INFO"
