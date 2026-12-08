# RMDate Test Suite

## Overview

The refactored `test_rmdate.py` is a professional Python unittest suite that validates conversions between multiple date formats used by RootsMagic:

- **RMDate**: Internal RM format (e.g., `1959/01/10`)
- **RMSortDate**: Internal RM sort format (integer)
- **English dates**: Human-readable formats (e.g., `10 January 1959`)

Test data is loaded from an RM database file containing real genealogical events.

## Running the Tests

### Quick Start

```bash
# Run all tests with verbose output
python -m unittest test_rmdate -v > test_results.txt 2>&1

# Or run the script directly
python test_rmdate.py

# Run the suite and save its results and analysis in REPORT_FOLDER
python run_rmdate_tests.py
```

### Run Specific Test Classes

```bash
# Test only RMDate conversion from SortDate
python -u -m unittest test_rmdate.TestRMDateFromSortDate -v > test_results.txt 2>&1

# Test only English date conversion
python -u -m unittest test_rmdate.TestEnglishDateFromRMDate -v > test_results.txt 2>&1

# Test only SortDate conversion
python -u -m unittest test_rmdate.TestSortDateFromRMDate -v > test_results.txt 2>&1

# Test round-trip conversions
python -u -m unittest test_rmdate.TestDateRoundTrips -v > test_results.txt 2>&1

# Test system date handling
python -u -m unittest test_rmdate.TestSystemDates -v > test_results.txt 2>&1
```

### Run Specific Test Methods

```bash
# Run a single test method
python -u -m unittest test_rmdate.TestRMDateFromSortDate.test_rmdate_from_sortdate_conversion -v > test_results.txt 2>&1
```

## Configuration

Test configuration is centralized in `rmdate_test_config.py`:

- **TEST_DATA_FOLDER**: Path to test database directory (can be overridden via `RMDATE_TEST_DATA_FOLDER` environment variable)
- **TEST_DATABASE_PATH**: Full path to RM database file
- **REPORT_FOLDER**: Directory for the runner's results and analysis files
- **SKIP_DATE_TYPES**: Date types to skip during testing
- **SKIP_EVENT_IDS**: Event IDs to skip during testing
- **LOG_LEVEL**: Logging verbosity (INFO, DEBUG, etc.)

### Quarter-date coverage

`Quar_1` and `Quar_2` test data is included. `R`-type RMDate values format as March, June, September, or December Quarter and map to the first month of that quarter in SortDate. SortDate does not retain the RMDate type or confidence codes, so reverse-conversion tests check SortDate equivalence for those values.

`C_Quaker` fixture rows are also included. Current coverage is limited to the fixture date forms: numbered days and months, pre-1752 month numbering (including year rollover), post-1752 numbering, ranges, and slash double dates. A month without a year cannot be sorted because the calendar convention is ambiguous. As with quarter dates, reverse conversion cannot recover the Quaker type or double-date marker from SortDate alone.

### Setting Custom Test Data Path

```powershell
# PowerShell
$env:RMDATE_TEST_DATA_FOLDER = "C:\Custom\Path\To\Test\Data"
python test_rmdate.py

# Command Prompt
set RMDATE_TEST_DATA_FOLDER=C:\Custom\Path\To\Test\Data
python test_rmdate.py

# Bash/Unix
export RMDATE_TEST_DATA_FOLDER="/path/to/test/data"
python test_rmdate.py
```

## Test Organization

### TestRMDateFromSortDate
Validates that RMDate derived from SortDate matches the value stored in the database.

**Method**: `test_rmdate_from_sortdate_conversion()`

### TestEnglishDateFromRMDate
Validates that English-readable dates derived from RMDate match the GUI display format.

**Method**: `test_english_date_from_rmdate()`

### TestSortDateFromRMDate
Validates that SortDate derived from RMDate matches the value stored in the database.

**Method**: `test_sortdate_from_rmdate_conversion()`

### TestDateRoundTrips
Validates round-trip conversions to ensure data integrity:
- SortDate → RMDate → SortDate
- RMDate → English → RMDate

**Methods**:
- `test_sortdate_to_rmdate_to_sortdate_roundtrip()`
- `test_rmdate_to_english_to_rmdate_roundtrip()`

### TestSystemDates
Validates that the current system date can be converted to all supported formats.

**Method**: `test_today_date_formats()`

## Understanding Test Results

### Subtests
Each test uses parametrized subtests to test all data cases. If a subtest fails, the event_id and date_type are shown:

```
test_rmdate_from_sortdate_conversion (...) (event_id=42, date_type='Std_1')
FAIL: Event 42: RMDate mismatch. Expected '1959/01/10', got '1959/01/11'
```

### Logging
Tests produce logging output for debugging:
- INFO level: Basic test execution info
- DEBUG level: Detailed conversion results and intermediate values

## Improvements Over Original

1. **Framework**: Migrated from custom harness to Python's standard `unittest`
2. **Configuration**: Extracted to separate `rmdate_test_config.py` file
3. **Parameterization**: Uses subtests instead of repetitive if/try blocks
4. **Organization**: Tests grouped by logical functionality
5. **Logging**: Uses Python's logging module instead of file writes
6. **Assertions**: Clear `self.assertEqual()` with descriptive error messages
7. **Environment**: Test data path configurable via environment variable
8. **Extensibility**: Easy to add new test cases or test classes

## Troubleshooting

### "Database path not found" Error

The test database file is not in the configured location. Either:

1. Place the database in `C:\Users\rotter\dev\Genealogy\Test Data\RMDate and SortDate test data`
2. Set the `RMDATE_TEST_DATA_FOLDER` environment variable
3. Edit `rmdate_test_config.py` to update the path

### Import Errors

Ensure the RMpy package is in the Python path. The test file automatically adds it, but verify:

```python
# Should not raise ModuleNotFoundError
import RMpy.RMDate
import RMpy.common
```

### "No module named pytest" Error

The tests use `unittest` (built-in), not pytest. To run with pytest (optional):

```bash
pip install pytest
pytest test_rmdate.py -v
```

## Development Notes

- Each test class loads test data once in `setUpClass()` for efficiency
- Tests skip date types in `SKIP_DATE_TYPES` configuration
- Test cases follow the database query order
- Error messages include event_id and date_type for easy debugging
