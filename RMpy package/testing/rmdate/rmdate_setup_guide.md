# RMDate Test Suite - Setup & Getting Started

## ✅ What's New

The RMDate test suite has been completely refactored with **all 10 improvement suggestions** implemented:

1. ✅ Hardcoded paths removed (environment variable support)
2. ✅ Refactored to Python unittest framework
3. ✅ Proper assertions instead of file writes
4. ✅ Bugs fixed (unused variables, typos)
5. ✅ Parameterized tests (no duplicates)
6. ✅ Better organization (5 focused test classes)
7. ✅ Logging instead of file writes
8. ✅ Configuration file created
9. ✅ Clear error messages
10. ✅ File naming follows convention

## 📂 New Files

```
RMpy package/testing/
├── test_rmdate.py (REFACTORED - was RMDate -Test.py)
├── rmdate_test_config.py (NEW - configuration)
├── RMDATE_TEST_README.md (NEW - detailed docs)
├── RMDATE_TEST_QUICK_REFERENCE.txt (NEW - quick guide)
├── IMPROVEMENTS_SUMMARY.md (NEW - benefits list)
└── REFACTORING_SUMMARY.md (NEW - change details)
```

## 🚀 Quick Start (60 seconds)

### 1. Navigate to test directory
```bash
cd C:\Users\rotter\dev\Genealogy\repo\ Genealogy-scripts\RMpy\ package\testing
```

### 2. Run the tests
```bash
python -m unittest test_rmdate -v
```

### 3. Verify success
You should see output like:
```
TestRMDateFromSortDate ... ok
TestEnglishDateFromRMDate ... ok
...
Ran 6 tests
```

## 🔧 Configuration

### Default Setup
Works out-of-the-box if test database is in:
```
C:\Users\rotter\dev\Genealogy\Test Data\RMDate and SortDate test data\
```

### Custom Path Setup

**Option 1: Set environment variable (recommended)**
```powershell
# PowerShell
$env:RMDATE_TEST_DATA_FOLDER = "D:\My\Custom\Test\Data\Path"
python test_rmdate.py
```

**Option 2: Edit configuration file**
Edit `rmdate_test_config.py` line 9:
```python
TEST_DATA_FOLDER = Path(r"D:\My\Custom\Test\Data\Path")
```

**Option 3: Set in Command Prompt**
```cmd
set RMDATE_TEST_DATA_FOLDER=D:\My\Custom\Test\Data\Path
python test_rmdate.py
```

## 📖 Documentation

### For Quick Reference
→ Read: `RMDATE_TEST_QUICK_REFERENCE.txt`

### For Complete Details
→ Read: `RMDATE_TEST_README.md`

### To Understand Changes
→ Read: `IMPROVEMENTS_SUMMARY.md` or `REFACTORING_SUMMARY.md`

## 🧪 Running Different Tests

### Run All Tests (Recommended for CI/CD)
```bash
python -m unittest test_rmdate -v
```

### Run Specific Test Class
```bash
# Test SortDate to RMDate conversion
python -m unittest test_rmdate.TestRMDateFromSortDate -v

# Test RMDate to English conversion
python -m unittest test_rmdate.TestEnglishDateFromRMDate -v

# Test SortDate conversion
python -m unittest test_rmdate.TestSortDateFromRMDate -v

# Test round-trip conversions
python -m unittest test_rmdate.TestDateRoundTrips -v

# Test system dates
python -m unittest test_rmdate.TestSystemDates -v
```

### Run Direct (Without unittest)
```bash
python test_rmdate.py
```

## 📊 Understanding Test Output

### Success Indicator
```
Ran 6 tests in 0.116s
OK
```

### With Verbose Flag
```
test_rmdate_from_sortdate_conversion (...) (event_id=18, date_type='Std_1')
Test RMDate derived from SortDate matches DB RMDate. ... ok
```

The `(event_id=18, date_type='Std_1')` shows which test case failed:
- `event_id`: Database event ID
- `date_type`: Type of date standard (Std_1, Std_2_Mod, etc.)

## 🐛 Troubleshooting

### "Database path not found" Error

**Problem**: The test database file is not in the expected location

**Solution**:
1. Check your test database location
2. Set environment variable:
   ```powershell
   $env:RMDATE_TEST_DATA_FOLDER = "C:\Actual\Path\To\Database"
   ```
3. Run tests again

### Import Errors

**Problem**: Python can't find RMpy modules

**Solution**: This is handled automatically, but verify:
- You're in the correct directory: `RMpy package\testing\`
- RMpy package exists two levels up

### Tests Run but All Fail/Error

**Likely Cause**: Pre-existing issues with test data or RMDate functions (not problems with the test framework)

**What to do**:
- Check error messages for event_id and date_type
- These indicate which specific test cases are failing
- Errors with specific event IDs can be investigated in the test database

## ✨ What's Better

| Aspect | Before | After |
|--------|--------|-------|
| Framework | Custom harness | Python unittest |
| Paths | Hardcoded | Environment variables |
| Configuration | Scattered in code | Centralized config file |
| Assertions | Manual comparisons | unittest.assertEqual() |
| Output | File writes | Logging framework |
| Organization | 1 big function | 5 focused classes |
| Duplicates | 5 repetitive if/try blocks | Single parameterized test |
| Documentation | None | 4 comprehensive files |
| Error Messages | Generic | Specific with event_id |
| Maintainability | Low | High |

## 📝 Configuration File Details

**File**: `rmdate_test_config.py`

Key settings:
- `TEST_DATA_FOLDER`: Path to test database directory
- `TEST_DATABASE_PATH`: Full path to .rmtree file
- `SKIP_DATE_TYPES`: Date types to exclude from testing
- `TEST_CASE_ORDER`: Predefined test sequence (92 test cases)
- `LOG_LEVEL`: Logging verbosity (INFO, DEBUG, etc.)

## 🎓 For CI/CD Integration

The refactored tests work with any CI/CD system:

```yaml
# Example GitHub Actions
- name: Run RMDate tests
  run: |
    cd "RMpy package/testing"
    python -m unittest test_rmdate -v
```

```yaml
# Example Jenkins
stage('RMDate Tests') {
    steps {
        dir('RMpy package/testing') {
            sh 'python -m unittest test_rmdate -v'
        }
    }
}
```

## ✅ Verification Checklist

After setup, verify everything works:

- [ ] Can navigate to test directory
- [ ] `python -m unittest test_rmdate -v` runs without import errors
- [ ] Tests execute and report results
- [ ] Can see event_id and date_type in output
- [ ] Error messages are clear and informative
- [ ] Environment variable can override test data path

## 📞 Support

If you need to:
- **Understand a specific test**: Read `RMDATE_TEST_README.md`
- **Find a command**: Check `RMDATE_TEST_QUICK_REFERENCE.txt`
- **Learn about changes**: See `IMPROVEMENTS_SUMMARY.md`
- **Deep dive into refactoring**: Read `REFACTORING_SUMMARY.md`

## 🎉 Ready to Go!

Your test suite is now:
- ✅ Professional and maintainable
- ✅ CI/CD ready
- ✅ Well-documented
- ✅ Following Python best practices
- ✅ Portable across machines

Happy testing! 🧪

python -u -m unittest test_rmdate -v > rmdate_test_results.txt 2>&1
or
python -m unittest test_rmdate -v 2>&1 | Tee-Object -FilePath rmdate_test_results.txt