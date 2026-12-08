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
TEST_DATA_FILENAME = "TEST DATA Dates -format_v12 -dump -reduced -v003 -RW.rmtree"
TEST_DATABASE_PATH = TEST_DATA_FOLDER / TEST_DATA_FILENAME

# Logging and reporting
REPORT_FOLDER = Path(__file__).resolve().parent / "Result_Reports"
REPORT_FOLDER.mkdir(exist_ok=True)

# Test data filtering - skip these date types
SKIP_DATE_TYPES = (
    'C_Quaker', 'C_JulGeor', 'Quar_1', 'Quar_2', 'Std_1 FAIL differ',
    'Std_1_Conf', 'Std_1_Mod+Conf', 'Std_2_Mod+Conf'  # Confidence codes not stored in SortDate
)

# Skip specific events due to known database bugs or non-round-trippable formats
SKIP_EVENT_IDS = (
    66,   # Largest date (9999): has incorrect SortDate in database ($NG notation)
    34,   # T-type (text) date: cannot distinguish from '.' when decoding max sortdate
    83,   # T-type (text) date: cannot distinguish from '.' when decoding max sortdate
)

# Test case ordering - defines the sequence tests should run
# Organized by date standard and format type
TEST_CASE_ORDER = [
    # Std_1
    18, 34, 72, 41, 42, 84, 28,
    71, 27, 29, 26, 92, 30,
    66, 67,
    # Std_1 BC
    49, 50, 51,
    # Std_1_LY
    74, 82, 83,
    # Std_1 FAIL
    38, 39, 40,
    # Std_1_Conf
    9, 13, 93, 10, 94, 95, 96, 97, 98, 99, 100, 101,
    86, 102, 103, 104, 105,
    # Std_1 Mod
    8, 11, 6, 7, 4, 5, 3, 111,
    # Std_1_Mod_p
    44, 59, 60, 87, 88, 89, 106,
    # Std_1_Mod+Conf
    64,
    # Std_2_Mod
    17, 14, 16, 15,
    # Std_2_Mod_RevTL
    110, 112, 113, 114,
    # Std_2_Mod_p
    78, 69,
    # Std_2_Dash
    35, 36, 37, 91, 75,
    58, 55, 107, 108, 109,
    56, 53, 32, 54, 57,
    # Std_2_Mod+Conf
    76, 77, 90,
    # Quar_1
    46, 47, 48, 79, 80, 81, 45,
    # Quar_2
    12, 63,
    # C_Quaker
    20, 21, 22, 23, 25, 31, 33, 73,
    # C_JulGeor
    19, 43, 52, 62, 68
]

# Logging configuration
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_LEVEL = "INFO"
