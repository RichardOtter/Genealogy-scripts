"""
Test suite for RMpy.RMDate module.

Tests conversion between:
- RMDate (internal RM format)
- RMSortDate (internal RM sort format)
- English human-readable dates (various formats)

Data is loaded from an RM database file containing test cases.
"""

import sys
from pathlib import Path
sys.path.append(str(Path.resolve(Path(__file__).resolve().parent / '../../../RMpy package')))

import unittest
import logging
from datetime import date
from typing import NamedTuple

import RMpy.RMDate
import RMpy.common as RMc
import rmdate_test_config as config

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format=config.LOG_FORMAT
)
logger = logging.getLogger(__name__)


class DateTestCase(NamedTuple):
    """Container for a single date test case from database."""
    event_id: int
    date_type: str
    rmdate: str
    sortdate: int
    details: str


def _load_test_data_from_db() -> list[DateTestCase]:
    """Load test data from RM database file."""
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
    ORDER BY Name COLLATE NOCASE ASC;
    """
    db_cursor.execute(sql_stmt)

    test_data = []
    for row in db_cursor:
        test_data.append(DateTestCase(
            event_id=row[0],
            date_type=row[1],
            rmdate=row[2],
            sortdate=int(row[3]),
            details=row[4]
        ))

    db_connection.close()
    return test_data


def _order_test_data(test_data: list[DateTestCase]) -> list[DateTestCase]:
    """Order test data according to predefined sequence."""
    # Validate test case ordering
    seen = set()
    duplicates = []
    for tc_id in config.TEST_CASE_ORDER:
        if tc_id in seen:
            duplicates.append(tc_id)
        seen.add(tc_id)

    if duplicates:
        logger.warning(f"Duplicates in TEST_CASE_ORDER: {duplicates}")

    unassigned = [tc.event_id for tc in test_data if tc.event_id not in seen]
    if unassigned:
        logger.warning(f"Test cases not in ordering: {unassigned}")

    # Reorder test data
    ordered = []
    for tc_id in config.TEST_CASE_ORDER:
        for td in test_data:
            if td.event_id == tc_id:
                ordered.append(td)
                break

    return ordered


def _parse_description(text: str, field_index: int) -> str:
    """
    Parse test description field.

    Format: full_date || sort_date || comments
    field_index: 0=full_date, 1=sort_date, 2=comments
    """
    parts = text.split("||")
    return parts[field_index].strip() if field_index < len(parts) else ""


class TestRMDateFromSortDate(unittest.TestCase):
    """Test RMDate conversion from SortDate."""

    @classmethod
    def setUpClass(cls):
        """Load and prepare test data once for all tests in class."""
        cls.test_data = _load_test_data_from_db()
        # cls.test_data = _order_test_data(cls.test_data)
        cls.test_data = [
            tc for tc in cls.test_data
            if tc.date_type not in config.SKIP_DATE_TYPES
            and tc.event_id not in config.SKIP_EVENT_IDS
        ]

    def test_rmdate_from_sortdate_conversion(self):
        """Test RMDate derived from SortDate matches DB RMDate."""
        for test_case in self.test_data:
            with self.subTest(event_id=test_case.event_id, date_type=test_case.date_type):
                result = RMpy.RMDate.RMSortDate_int_TO_RMDate_str(test_case.sortdate)
                if (
                    test_case.rmdate.startswith(('Q', 'R'))
                    or (
                        len(test_case.rmdate) == 24
                        and (test_case.rmdate[12] != '.' or test_case.rmdate[23] != '.')
                    )
                ):
                    result_sortdate = RMpy.RMDate.RMDate_str_TO_RMSortDate_int(result)
                    self.assertEqual(
                        test_case.sortdate, result_sortdate,
                        f"Event {test_case.event_id}: "
                        f"SortDate mismatch after reverse conversion."
                    )
                else:
                    self.assertEqual(
                        test_case.rmdate, result,
                        f"Event {test_case.event_id}: "
                        f"RMDate mismatch. Expected '{test_case.rmdate}', got '{result}'"
                    )


class TestEnglishDateFromRMDate(unittest.TestCase):
    """Test English date conversion from RMDate."""

    @classmethod
    def setUpClass(cls):
        """Load and prepare test data once for all tests in class."""
        cls.test_data = _load_test_data_from_db()
        # cls.test_data = _order_test_data(cls.test_data)
        cls.test_data = [
            tc for tc in cls.test_data
            if tc.date_type not in config.SKIP_DATE_TYPES
            and tc.event_id not in config.SKIP_EVENT_IDS
        ]

    def test_english_date_from_rmdate(self):
        """Test English date derived from DB RMDate matches GUI display format."""
        for test_case in self.test_data:
            with self.subTest(event_id=test_case.event_id, date_type=test_case.date_type):
                expected_english = _parse_description(test_case.details, 0)
                result = RMpy.RMDate.RMDate_str_TO_English_str(test_case.rmdate)
                self.assertEqual(
                    expected_english, result,
                    f"Event {test_case.event_id}: "
                    f"English date mismatch. Expected '{expected_english}', got '{result}'"
                )


class TestSortDateFromRMDate(unittest.TestCase):
    """Test SortDate conversion from RMDate."""

    @classmethod
    def setUpClass(cls):
        """Load and prepare test data once for all tests in class."""
        cls.test_data = _load_test_data_from_db()
        # cls.test_data = _order_test_data(cls.test_data)
        cls.test_data = [
            tc for tc in cls.test_data
            if tc.date_type not in config.SKIP_DATE_TYPES
            and tc.event_id not in config.SKIP_EVENT_IDS
        ]

    def test_sortdate_from_rmdate_conversion(self):
        """Test SortDate derived from RMDate matches DB SortDate."""
        for test_case in self.test_data:
            with self.subTest(event_id=test_case.event_id, date_type=test_case.date_type):
                result = RMpy.RMDate.RMDate_str_TO_RMSortDate_int(test_case.rmdate)
                self.assertEqual(
                    test_case.sortdate, result,
                    f"Event {test_case.event_id}: "
                    f"SortDate mismatch. Expected {test_case.sortdate}, got {result}"
                )


class TestDateRoundTrips(unittest.TestCase):
    """Test round-trip conversions maintain data integrity."""

    @classmethod
    def setUpClass(cls):
        """Load and prepare test data once for all tests in class."""
        cls.test_data = _load_test_data_from_db()
        # cls.test_data = _order_test_data(cls.test_data)
        cls.test_data = [
            tc for tc in cls.test_data
            if tc.date_type not in config.SKIP_DATE_TYPES
            and tc.event_id not in config.SKIP_EVENT_IDS
        ]

    def test_rmdate_to_english_to_rmdate_roundtrip(self):
        """Test RMDate -> English -> RMDate preserves value."""
        for test_case in self.test_data:
            with self.subTest(event_id=test_case.event_id, date_type=test_case.date_type):
                english = RMpy.RMDate.RMDate_str_TO_English_str(test_case.rmdate)
                result = RMpy.RMDate.en_str_TO_RMDate_str(english)
                self.assertEqual(
                    test_case.rmdate, result,
                    f"Event {test_case.event_id}: "
                    f"RMDate mismatch after round-trip. Expected '{test_case.rmdate}', got '{result}'"
                )


class TestQuakerDateSupport(unittest.TestCase):
    """Test Quaker-specific behavior not covered by the fixture rows."""

    def test_quaker_month_without_year_is_ambiguous(self):
        with self.assertRaisesRegex(Exception, "calendar convention is ambiguous"):
            RMpy.RMDate.RMDate_str_TO_RMSortDate_int(
                "Q.+00000300..+00000000.."
            )


class TestSystemDates(unittest.TestCase):
    """Test system date handling."""

    def test_today_date_formats(self):
        """Verify today's date can be converted to all supported formats."""
        today = date.today()
        logger.info("")
        logger.info(f"Today: {today}")

        rmdate = RMpy.RMDate.now_RMDate()
        logger.info(f"RMDate: {rmdate}")

        sortdate = RMpy.RMDate.now_RMSortDate()
        logger.info(f"SortDate: {sortdate}")

        # Verify conversions work
        self.assertIsInstance(rmdate, str)
        self.assertIsInstance(sortdate, int)
        self.assertEqual(len(rmdate), 24)


if __name__ == '__main__':
    unittest.main()
