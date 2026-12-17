"""
Tests for the Name Template Language Processor
"""

import unittest
import sys
from pathlib import Path

# Add RMpy package to path
rmpy_path = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(rmpy_path))

from RMpy.name_template_processor import (
    process_name_template, NameTemplateProcessingError, NameTemplateProcessor,
)


class TestMissingFieldTracking(unittest.TestCase):
    def test_detects_field_references_but_not_escaped_brackets(self):
        processor = NameTemplateProcessor('/[literal/] <[Page]|>', {'Page': ('Text', '')})
        self.assertTrue(processor.has_field_references())
        processor.template = '/[literal/] < >'
        self.assertFalse(processor.has_field_references())

    def test_tracks_only_substituted_missing_fields_and_resets_between_calls(self):
        processor = NameTemplateProcessor(
            '[Missing:upper] [Unknown:lower] /[escaped/] <[Blank]|ok>',
            {'Missing': ('Text', None), 'Blank': ('Text', '')})
        self.assertEqual('[Missing] [Unknown:lower] [escaped] ok', processor.process())
        self.assertEqual({'Missing', 'Unknown'}, processor.missing_fields)
        processor.template = '[Blank]'
        self.assertEqual('', processor.process())
        self.assertEqual(set(), processor.missing_fields)

    def test_default_tracks_missing_values_and_empty_schema_can_be_enabled(self):
        processor = NameTemplateProcessor(None, {'Missing': ('Text', None)})
        self.assertEqual('[Missing]', processor.process())
        self.assertEqual({'Missing'}, processor.missing_fields)
        processor = NameTemplateProcessor('text [Unknown]', {}, allow_empty_field_data=True)
        self.assertEqual('text [Unknown]', processor.process())
        self.assertEqual({'Unknown'}, processor.missing_fields)


class TestDateFormatting(unittest.TestCase):
    def test_quarter_dates_use_the_ending_month_for_iso(self):
        cases = (
            ('March Quarter 1974', '1974-03', '1974'),
            ('Jun Qtr 1974', '1974-06', '1974'),
            ('SEPTEMBER QUARTER 1974', '1974-09', '1974'),
            ('Dec Qtr 1974', '1974-12', '1974'),
            ('about March Quarter 1974', '1974-03 about', 'about 1974'),
            ('March Quarter', '????-03', '????'),
        )
        for value, iso, year in cases:
            with self.subTest(value=value):
                self.assertEqual(
                    f'{iso}|{year}',
                    process_name_template('[D:ISO]|[D:Year]',
                                     {'D': ('Date', value)}))
        self.assertEqual('1974 about', process_name_template(
            '[D:Year:ISO]', {'D': ('Date', 'about March Quarter 1974')}))
        for value in ('May Quarter 1974', 'March Quarter 0000', 'March Quarter nonsense'):
            with self.subTest(value=value):
                self.assertEqual(value, process_name_template('[D:ISO]', {'D': ('Date', value)}))

    def test_date_formats_and_partial_dates(self):
        cases = (
            ('22 March 1997', '22 Mar 1997', '1997-03-22', '1997'),
            ('March 1997', 'Mar 1997', '1997-03', '1997'),
            ('1900', '1900', '1900', '1900'),
            ('10', '10', '0010', '0010'),
            ('22 March', '22 Mar', '????-03-22', '????'),
            ('22 ??? 1997', '22 ??? 1997', '1997-??-22', '1997'),
            ('1 ???', '1 ???', '????-??-01', '????'),
            ('1997-03-22', '22 Mar 1997', '1997-03-22', '1997'),
            ('1900-1901', '1900', '1900', '1900'),
            ('March 22, 1997', '22 Mar 1997', '1997-03-22', '1997'),
            ('22 Sept 1997', '22 Sep 1997', '1997-09-22', '1997'),
            ('from estimated March 1997 to April 2000',
             'estimated Mar 1997', '1997-03 estimated', 'estimated 1997'),
            ('about 1900', 'about 1900', '1900 about', 'about 1900'),
            ('possibly 22 March', 'possibly 22 Mar', '????-03-22 possibly', 'possibly ????'),
            ('between about 22 March 1997 and 3 April 2000',
             'about 22 Mar 1997', '1997-03-22 about', 'about 1997'),
            ('about 1 January 10 BC',
             'about 1 Jan 10 BC', '0010-01-01 BC about', 'about 0010 BC'),
            ('1 January 10 BC', '1 Jan 10 BC', '0010-01-01 BC', '0010 BC'),
        )
        for value, short, iso, year in cases:
            with self.subTest(value=value):
                result = process_name_template(
                    '[Date:Short]|[date:ISO]|[DATE:Year]', {'Date': ('Date', value)})
                self.assertEqual(f'{short}|{iso}|{year}', result)

    def test_non_dates_and_unparseable_dates_are_unchanged(self):
        for value in ('unknown date', '12 Never 1997', '31 February 1997'):
            with self.subTest(value=value):
                self.assertEqual(
                    f'{value}|{value}|{value}',
                    process_name_template('[D:Short]|[D:ISO]|[D:Year]', {'D': ('Date', value)}))
        self.assertEqual(
            '22 March 1997', process_name_template('[D:ISO]', {'D': ('Text', '22 March 1997')}))

    def test_missing_and_blank_dates_keep_existing_behavior(self):
        processor = NameTemplateProcessor(
            '[Missing:ISO]|[Blank:Short]',
            {'Missing': ('Date', None), 'Blank': ('Date', '')})
        self.assertEqual('[Missing]|', processor.process())
        self.assertEqual({'Missing'}, processor.missing_fields)

    def test_date_options_combine_with_capitalization(self):
        self.assertEqual(
            'ABOUT 22 MAR 1997|1997-03-22 about',
            process_name_template(
                '[D:Short:upper]|[D:upper:ISO:lower]',
                {'D': ('Date', 'about 22 March 1997')}))

    def test_iso_uncertainty_can_be_reformatted(self):
        self.assertEqual(
            '1997-03-22 about|about 22 Mar 1997|about 1997|1997-03-22 ABOUT',
            process_name_template(
                '[D:ISO]|[D:ISO:Short]|[D:ISO:Year]|[D:ISO:upper:ISO]',
                {'D': ('Date', 'about 22 March 1997')}))
        self.assertEqual(
            'about 1 Jan 10 BC',
            process_name_template('[D:ISO:Short]', {'D': ('Date', 'about 1 January 10 BC')}))

    def test_short_option_is_case_insensitive(self):
        self.assertEqual(
            '22 Mar 1997|22 Mar 1997|22 Mar 1997',
            process_name_template('[D:Short]|[D:short]|[D:SHORT]',
                                  {'D': ('Date', '22 March 1997')}))


class TestBasicFieldSubstitution(unittest.TestCase):
    """Test basic field substitution."""
    
    def test_simple_field_substitution(self):
        """Test basic field substitution."""
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", "1900"),
        }
        result = process_name_template("[Person] was born in [Date].", field_data)
        self.assertEqual("John Doe was born in 1900.", result)
    
    def test_case_insensitive_field_names(self):
        """Test that field names are case-insensitive."""
        field_data = {"Person": ("Name", "John Doe")}
        result = process_name_template("[person] [PERSON] [PeRsOn]", field_data)
        self.assertEqual("John Doe John Doe John Doe", result)
    
    def test_missing_field_removed(self):
        """Test that fields not in dict output as [FieldName] (defensive - shouldn't happen in normal use)."""
        # In normal use, all fields from template are in dict (but may be None)
        # This test covers the case where a field isn't in dict at all (edge case)
        field_data = {"Person": ("Name", "John Doe")}
        result = process_name_template("[Person] was born in [Date].", field_data)
        self.assertEqual("John Doe was born in [Date].", result)
    
    def test_empty_field_removed(self):
        """Test that empty field values are removed (output nothing)."""
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", ""),
        }
        result = process_name_template("[Person] was born in [Date].", field_data)
        self.assertEqual("John Doe was born in .", result)
    
    def test_null_template_uses_default(self):
        """Test that null template uses default template."""
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", "1900"),
            "Place": ("Place", "New York"),
        }
        result = process_name_template(None, field_data)
        self.assertEqual("John Doe; 1900; New York", result)
    
    def test_empty_template_uses_default(self):
        """Test that empty string template uses default template."""
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", "1900"),
        }
        result = process_name_template("", field_data)
        self.assertEqual("John Doe; 1900", result)
    
    def test_default_template_includes_empty_values(self):
        """Test that default template includes empty values and their separators."""
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", ""),
            "Place": ("Place", "New York"),
        }
        result = process_name_template(None, field_data)
        self.assertEqual("John Doe; ; New York", result)

    def test_default_template_includes_missing_value_placeholder(self):
        """Test that default template excludes missing/None values."""
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", None),
            "Place": ("Place", "New York"),
        }
        result = process_name_template(None, field_data)
        self.assertEqual("John Doe; [Date]; New York", result)
    
    def test_default_template_empty_dict_raises_error(self):
        """Test that empty field data raises an error (programming error)."""
        with self.assertRaises(NameTemplateProcessingError) as context:
            process_name_template(None, {})
        self.assertIn("field_data cannot be empty", str(context.exception))
    
    def test_empty_values_treated_as_blank(self):
        """Test that empty field values are treated same as empty strings (normal use case)."""
        # In normal usage, all fields from template are in dict
        # but some have None when missing from citation
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", ""),
            "Place": ("Place", "New York"),
        }
        result = process_name_template("[Person] was born in [Date] in [Place].", field_data)
        self.assertEqual("John Doe was born in  in New York.", result)


class TestNoneValues(unittest.TestCase):
    """Test handling of None values (missing data from citation)."""
    
    def test_none_field_in_template_outputs_placeholder(self):
        """Test that None field values output [FieldName] in template."""
        field_data = {"Person": ("Name", "John"), "Date": ("Date", None)}
        result = process_name_template("[Person] born [Date].", field_data)
        self.assertEqual("John born [Date].", result)
    
    def test_none_field_in_simple_switch_outputs_placeholder(self):
        """Test that None fields in simple switch output [FieldName] placeholder."""
        field_data = {"A": ("Text", None), "B": ("Text", "B_value")}
        result = process_name_template("<[A]|[B]>", field_data)
        # A is None, so it outputs [A] which is non-empty
        # So the first piece is valid
        self.assertEqual("[A]", result)
    
    def test_none_field_with_other_fields_in_simple_switch(self):
        """Test None in switch piece with other fields."""
        field_data = {
            "A": ("Text", None),
            "B": ("Text", "B_val"),
            "C": ("Text", "C_val")
        }
        result = process_name_template("<[A] [B]|[C]>", field_data)
        # First piece: A=None (outputs [A]), B=B_val, so result is "[A] B_val"
        # This is non-empty, so first piece is used
        self.assertEqual("[A] B_val", result)

    def test_none_value_switch_true_branch(self):
        """Test value switch returns true branch when field has value."""
        field_data = {"Nurse": ("Text", None)}
        result = process_name_template("<?[Nurse]|He had a nurse.|He had no nurse>", field_data)
        self.assertEqual("He had a nurse.", result)

    def test_none_value_in_value_switch_true_branch(self):
        """Test that None field triggers true branch in value switch."""
        field_data = {"Field": ("Text", None)}
        result = process_name_template("<?[Field]|Has data|No data>", field_data)
        self.assertEqual("Has data", result)
    
    def test_empty_string_in_value_switch_false_branch(self):
        """Test that empty string field triggers false branch in value switch."""
        field_data = {"Field": ("Text", "")}
        result = process_name_template("<?[Field]|Has data|No data>", field_data)
        self.assertEqual("No data", result)
    
    def test_none_in_default_template_shows_placeholder(self):
        """Test that None values show as [FieldName] in default template."""
        field_data = {
            "Person": ("Name", "John"),
            "Date": ("Date", None),
            "Place": ("Place", "New York")
        }
        result = process_name_template(None, field_data)
        self.assertEqual("John; [Date]; New York", result)
    
    def test_empty_string_in_default_template_shows_empty(self):
        """Test that empty string shows with separator in default template."""
        field_data = {
            "Person": ("Name", "John"),
            "Date": ("Date", ""),
            "Place": ("Place", "New York")
        }
        result = process_name_template(None, field_data)
        self.assertEqual("John; ; New York", result)
    
    def test_none_field_with_capitalization_outputs_placeholder(self):
        """Test that capitalization options on None fields still output placeholder."""
        field_data = {"Name": ("Name", None)}
        result = process_name_template("[Name:Upper]", field_data)
        self.assertEqual("[Name]", result)
    
    def test_multiple_none_values_in_template(self):
        """Test multiple None values in a single template."""
        field_data = {
            "A": ("Text", None),
            "B": ("Text", "B"),
            "C": ("Text", None),
            "D": ("Text", "D")
        }
        result = process_name_template("[A] [B] [C] [D]", field_data)
        self.assertEqual("[A] B [C] D", result)
    
    def test_none_in_nested_switch(self):
        """Test None values in nested switches."""
        field_data = {
            "A": ("Text", None),
            "B": ("Text", "B_val"),
            "C": ("Text", "C_val")
        }
        result = process_name_template("<[A]|<[B]|[C]>>", field_data)
        # A is None (outputs [A], which is non-empty)
        # So first piece is valid and returns [A]
        self.assertEqual("[A]", result)


class TestCapitalizationOptions(unittest.TestCase):
    """Test field capitalization options."""
    
    def setUp(self):
        self.field_data = {
            "Name": ("Name", "john doe"),
            "NameNorm": ("Name", "John Doe"),
            "Title": ("Text", "president of the company"),
        }
    
    def test_nocaps_default(self):
        """Test NoCaps option (default, no change)."""
        result = process_name_template("[Name:NoCaps]", self.field_data)
        self.assertEqual("john doe", result)

    def test_nocaps_from_norm(self):
        """Test NoCaps option (default, no change)."""
        result = process_name_template("[NameNorm:NoCaps]", self.field_data)
        self.assertEqual("John Doe", result)
    
    def test_upper_case(self):
        """Test Upper option."""
        result = process_name_template("[Name:Upper]", self.field_data)
        self.assertEqual("JOHN DOE", result)
    
    def test_lower_case(self):
        """Test Lower option."""
        result = process_name_template("[Name:Lower]", self.field_data)
        self.assertEqual("john doe", result)

    def test_lower_case_from_norm(self):
        """Test Lower option."""
        result = process_name_template("[NameNorm:Lower]", self.field_data)
        self.assertEqual("john doe", result)
    
    def test_caps_first_letter(self):
        """Test Caps option (capitalize first letter only)."""
        result = process_name_template("[Name:Caps]", self.field_data)
        self.assertEqual("John doe", result)
    
    def test_proper_case(self):
        """Test Proper option (capitalize each word)."""
        result = process_name_template("[Name:Proper]", self.field_data)
        self.assertEqual("John Doe", result)
    
    def test_proper_case_multiple_words(self):
        """Test Proper case with multiple words."""
        result = process_name_template("[Title:Proper]", self.field_data)
        self.assertEqual("President Of The Company", result)
    
    def test_reverse_name_puts_surname_first_and_only_applies_to_name_fields(self):
        field_data = {
            "Given": ("Name", "John Q. Doe"),
            "Sur": ("Name", "Doe, John Q."),
            "Single": ("Name", "Cher"),
            "Title": ("Text", "Doe, John"),
        }
        self.assertEqual("Doe, John Q.", process_name_template("[Given:Reverse]", field_data))
        self.assertEqual("Doe, John Q.", process_name_template("[Sur:Reverse]", field_data))
        self.assertEqual("Cher", process_name_template("[Single:Reverse]", field_data))
        self.assertEqual("Doe, John", process_name_template("[Title:Reverse]", field_data))
        self.assertEqual("DOE, JOHN Q.", process_name_template("[Given:Reverse:Upper]", field_data))

    def test_marked_surname(self):
        """A /multi word/ surname is output without slashes and kept whole by Reverse."""
        field_data = {
            "Marked": ("Name", "Johann /von Otter/"),
            "Comma": ("Name", "/von Otter/, Johann"),
            "Text": ("Text", "a /b/ c"),
        }
        self.assertEqual("Johann von Otter", process_name_template("[Marked]", field_data))
        self.assertEqual("von Otter, Johann", process_name_template("[Marked:Reverse]", field_data))
        self.assertEqual("von Otter, Johann", process_name_template("[Comma:Reverse]", field_data))
        self.assertEqual("a /b/ c", process_name_template("[Text]", field_data))

    def test_multiple_options(self):
        """Test multiple options applied in order."""
        # Upper followed by nothing else just gives uppercase
        result = process_name_template("[Name:Upper:Caps]", self.field_data)
        # First Upper -> "JOHN DOE", then Caps is applied to already-uppercase
        # Caps just capitalizes first and leaves rest alone, so "JOHN DOE" becomes "JOHN DOE"
        self.assertEqual("JOHN DOE", result)


class TestAbbreviationOptions(unittest.TestCase):
    """Test abbreviation options for text fields."""

    def test_selects_full_and_abbreviated_text(self):
        field_data = {"Title": ("Text", "Full title || Short title")}
        result = process_name_template(
            "[Title:NoAbbrev]|[Title:Abbrev]", field_data)
        self.assertEqual("Full title|Short title", result)

    def test_without_separator_or_on_other_field_types_keeps_value(self):
        self.assertEqual(
            "Plain text",
            process_name_template("[Plain:Abbrev]", {"Plain": ("Text", "Plain text")}),
        )
        for field_type in ("Name", "Date", "Place"):
            with self.subTest(field_type=field_type):
                result = process_name_template(
                    "[Value:NoAbbrev]|[Value:Abbrev]",
                    {"Value": (field_type, "Full||Short")},
                )
                self.assertEqual("Full||Short|Full||Short", result)


class TestFieldOptionApplicability(unittest.TestCase):
    """Test that field options are applied only to supported data types."""

    def test_capitalization_options_apply_to_every_field_type(self):
        expected_by_option = {
            "NoCaps": "march 1900",
            "Upper": "MARCH 1900",
            "Lower": "march 1900",
            "Caps": "March 1900",
            "Proper": "March 1900",
        }
        for field_type in ("Text", "Name", "Date", "Place"):
            for option, expected in expected_by_option.items():
                with self.subTest(field_type=field_type, option=option):
                    result = process_name_template(
                        f"[Value:{option}]",
                        {"Value": (field_type, "march 1900")},
                    )
                    self.assertEqual(expected, result)

    def test_date_options_apply_only_to_date_fields(self):
        expected_for_date = "22 Mar 1900|1900-03-22|1900"
        expected_for_other_types = "22 March 1900|22 March 1900|22 March 1900"
        for field_type in ("Text", "Name", "Date", "Place"):
            with self.subTest(field_type=field_type):
                result = process_name_template(
                    "[Value:Short]|[Value:ISO]|[Value:Year]",
                    {"Value": (field_type, "22 March 1900")},
                )
                expected = (
                    expected_for_date if field_type == "Date"
                    else expected_for_other_types
                )
                self.assertEqual(expected, result)

    def test_name_and_place_options_follow_field_type(self):
        field_data = {
            "Name": ("Name", "John Doe"),
            "Place": ("Place", "Town, County"),
            "Text": ("Text", "Town, County"),
            "Date": ("Date", "22 March 1900"),
        }
        result = process_name_template(
            "[Name:Reverse]|[Place:Reverse]|[Text:Reverse]|[Date:Reverse]",
            field_data,
        )
        self.assertEqual(
            "Doe, John|County. Town|Town, County|22 March 1900", result)

        for field_type in ("Text", "Name", "Date"):
            with self.subTest(field_type=field_type):
                result = process_name_template(
                    "[Value:First]|[Value:Last]|[Value:ReverseComma]",
                    {"Value": (field_type, "Town, County")},
                )
                self.assertEqual("Town, County|Town, County|Town, County", result)

    def test_unimplemented_name_parts_leave_the_name_unchanged(self):
        for option in ("Full", "Given", "First", "Surname"):
            with self.subTest(option=option):
                result = process_name_template(
                    f"[Name:{option}]", {"Name": ("Name", "John Doe")})
                self.assertEqual("John Doe", result)


class TestDataTypes(unittest.TestCase):
    """Test that data types are handled correctly."""
    
    def test_name_type_field(self):
        """Test Name type field."""
        field_data = {"Name": ("Name", "John Doe")}
        result = process_name_template("[Name]", field_data)
        self.assertEqual("John Doe", result)
    
    def test_date_type_field(self):
        """Test Date type field."""
        field_data = {"BirthDate": ("Date", "1 January 1900")}
        result = process_name_template("[BirthDate]", field_data)
        self.assertEqual("1 January 1900", result)
    
    def test_place_type_field(self):
        """Test Place type field."""
        field_data = {"BirthPlace": ("Place", "New York, NY")}
        result = process_name_template("[BirthPlace]", field_data)
        self.assertEqual("New York, NY", result)
    
    def test_text_type_field(self):
        """Test Text type field."""
        field_data = {"Description": ("Text", "Some description")}
        result = process_name_template("[Description]", field_data)
        self.assertEqual("Some description", result)


class TestPlaceOptions(unittest.TestCase):
    """Test options applied to comma-delimited Place fields."""

    def setUp(self):
        self.field_data = {
            "Place": ("Place", "Town, County, State, Country"),
        }

    def test_full_keeps_place_unchanged(self):
        self.assertEqual(
            "Town, County, State, Country",
            process_name_template("[Place:Full]", self.field_data),
        )

    def test_reverse_uses_period_separators(self):
        self.assertEqual(
            "Country. State. County. Town",
            process_name_template("[Place:Reverse]", self.field_data),
        )

    def test_reverse_comma_uses_comma_separators(self):
        expected = "Country, State, County, Town"
        self.assertEqual(
            expected,
            process_name_template("[Place:ReverseComma]", self.field_data),
        )

    def test_first_and_last_return_place_endpoints(self):
        self.assertEqual(
            "Town",
            process_name_template("[Place:First]", self.field_data),
        )
        self.assertEqual(
            "Country",
            process_name_template("[Place:Last]", self.field_data),
        )

    def test_empty_place_parts_are_preserved(self):
        field_data = {"Place": ("Place", "Town, , Country")}
        self.assertEqual(
            "Country,  , Town",
            process_name_template("[Place:ReverseComma]", field_data),
        )


class TestSimpleSwitches(unittest.TestCase):
    """Test simple switches (conditional pieces)."""
    
    def test_simple_switch_first_piece_has_value(self):
        """Test simple switch returns first piece with values."""
        field_data = {
            "Date": ("Date", "1900"),
            "Place": ("Place", ""),
        }
        result = process_name_template("<[Date]|[Place]>", field_data)
        self.assertEqual("1900", result)
    
    def test_simple_switch_second_piece_has_value(self):
        """Test simple switch falls through to second piece."""
        field_data = {
            "Date": ("Date", ""),
            "Place": ("Place", "New York"),
        }
        result = process_name_template("<[Date]|[Place]>", field_data)
        self.assertEqual("New York", result)
    
    def test_simple_switch_no_values_returns_empty(self):
        """Test simple switch returns empty when no piece has values."""
        field_data = {
            "Date": ("Date", ""),
            "Place": ("Place", ""),
        }
        result = process_name_template("<[Date]|[Place]>", field_data)
        self.assertEqual("", result)
    
    def test_simple_switch_with_no_fields(self):
        """Test that piece with no fields is considered complete."""
        field_data = {"Date": ("Date", "")}
        result = process_name_template("<[Date]|default text>", field_data)
        self.assertEqual("default text", result)
    
    def test_simple_switch_multiple_pieces(self):
        """Test simple switch with more than 2 pieces."""
        field_data = {
            "A": ("Text", ""),
            "B": ("Text", ""),
            "C": ("Text", "value_c"),
        }
        result = process_name_template("<[A]|[B]|[C]|fallback>", field_data)
        self.assertEqual("value_c", result)
    
    def test_simple_switch_with_text_and_fields(self):
        """Test simple switch with mixed text and fields."""
        field_data = {
            "Date": ("Date", "1900"),
            "Place": ("Place", ""),
        }
        result = process_name_template("Born <on [Date]|somewhere>", field_data)
        self.assertEqual("Born on 1900", result)

    def test_simple_switch_with_text_and_empty_field(self):
        """Test simple switch with mixed text and empty field."""
        field_data = {
            "Date": ("Date", ""),
            "Place": ("Place", ""),
        }
        result = process_name_template("Born <on [Date]|somewhere>. ", field_data)
        self.assertEqual("Born somewhere. ", result)
    
    def test_simple_switch_with_missing_field_text(self):
        """Test that pieces with missing fields are skipped."""
        field_data = {
            "FirstName": ("Name", ""),
            "LastName": ("Name", "Doe"),
        }
        result = process_name_template("<[FirstName] [LastName]|[LastName]>", field_data)
        # First piece has missing FirstName field
        self.assertEqual("Doe", result)


class TestValueSwitches(unittest.TestCase):
    """Test value switches (conditional on field existence)."""
    
    def test_value_switch_true_branch(self):
        """Test value switch returns true branch when field has value."""
        field_data = {"Nurse": ("Text", "yes")}
        result = process_name_template("<?[Nurse]|He had a nurse.>", field_data)
        self.assertEqual("He had a nurse.", result)

    def test_value_switch_false_branch(self):
        """Test value switch returns false branch when field empty."""
        field_data = {"Nurse": ("Text", "")}
        result = process_name_template("<?[Nurse]|He had a nurse.|He didn't have a nurse.>", field_data)
        self.assertEqual("He didn't have a nurse.", result)
    
    def test_value_switch_missing_false_branch(self):
        """Test value switch with only true branch."""
        field_data = {"Nurse": ("Text", "")}
        result = process_name_template("<?[Nurse]|He had a nurse.>", field_data)
        self.assertEqual("", result)
    
    def test_value_switch_empty_true_branch(self):
        """Test value switch with empty true branch."""
        field_data = {"Nurse": ("Text", "yes")}
        result = process_name_template("<?[Nurse]||He didn't have a nurse.>", field_data)
        self.assertEqual("", result)
    
    def test_value_switch_case_insensitive_field(self):
        """Test that value switch field names are case-insensitive."""
        field_data = {"Nurse": ("Text", "yes")}
        result = process_name_template("<?[nurse]|Has nurse.>", field_data)
        self.assertEqual("Has nurse.", result)


class TestPrivateSwitches(unittest.TestCase):
    """Test switches selected by the source's Private flag."""

    def test_false_private_flag_uses_not_private_branch(self):
        result = process_name_template(
            "<! NOT_PRIVATE_VALUE | PRIVATE_VALUE >",
            {"_": ("Text", "")},
            {"Private": False},
        )
        self.assertEqual("NOT_PRIVATE_VALUE", result)

    def test_true_private_flag_uses_private_branch(self):
        result = process_name_template(
            "<! NOT_PRIVATE_VALUE | PRIVATE_VALUE >",
            {"_": ("Text", "")},
            {"Private": True},
        )
        self.assertEqual("PRIVATE_VALUE", result)

    def test_private_flag_accepts_string_boolean_and_processes_fields(self):
        result = process_name_template(
            "<! Public | Private: [Address]>",
            {"Address": ("Text", "123 Main Street")},
            {"Private": "true"},
        )
        self.assertEqual("Private: 123 Main Street", result)


class TestNestedSwitches(unittest.TestCase):
    """Test nested switches (switches within switches)."""
    
    def test_nested_simple_switches(self):
        """Test simple switch inside another simple switch."""
        field_data = {
            "FirstName": ("Name", "John"),
            "LastName": ("Name", ""),
        }
        # Outer switch: if first piece is valid, use it; otherwise use second
        # First piece is inner switch: <[FirstName] [LastName]|[FirstName]>
        # Inner switch checks: does first piece have all fields? No, LastName is missing
        # So inner switch returns second piece: [FirstName]
        # Then outer switch checks: does the inner switch result have fields? No fields in "John"
        # So outer switch returns the result: "John"
        result = process_name_template("<<[FirstName] [LastName]|[FirstName]>>", field_data)
        self.assertEqual("John", result)
    
    def test_nested_value_switches(self):
        """Test value switch inside simple switch."""
        field_data = {
            "Title": ("Text", "Dr."),
            "Name": ("Name", "John"),
        }
        # Value switch: if [Title] has value, return "[Title] [Name]", else return "[Name]"
        # Result is "Dr. John"
        result = process_name_template("<?[Title]|[Title] [Name]|[Name]>", field_data)
        self.assertEqual("Dr. John", result)
    
    def test_deeply_nested_switches(self):
        """Test multiple levels of nesting."""
        field_data = {
            "A": ("Text", ""),
            "B": ("Text", "b_value"),
            "C": ("Text", ""),
        }
        # Outer switch: <[A]|...> - A is empty, so try next piece
        # Next piece: <[B]|[C]> - inner switch, B has value, so return "b_value"
        # Result: "b_value"
        result = process_name_template("<[A]|<[B]|[C]>>", field_data)
        self.assertEqual("b_value", result)


class TestFormattingTags(unittest.TestCase):
    """Test formatting tags that pass through."""
    
    def test_formatting_tags_pass_through(self):
        """Test that formatting tags pass through unchanged."""
        field_data = {"Person": ("Name", "John Doe")}
        result = process_name_template("<b>[Person]</b> was born.", field_data)
        self.assertEqual("<b>John Doe</b> was born.", result)
    
    def test_multiple_formatting_tags(self):
        """Test multiple different formatting tags."""
        field_data = {"Person": ("Name", "John")}
        result = process_name_template("<b><i>[Person]</i></b>", field_data)
        self.assertEqual("<b><i>John</i></b>", result)
    
    def test_empty_formatting_tags_removed(self):
        """Test that empty formatting tags are removed."""
        field_data = {"A": ("Text", "")}
        result = process_name_template("Text<b>[A]</b>more", field_data)
        # Empty field outputs nothing, so tags become empty and are removed
        self.assertEqual("Textmore", result)
    
    def test_formatting_tags_with_content_preserved(self):
        """Test that formatting tags with content are preserved."""
        result = process_name_template("Text<b>bold</b>more", {"_": ("Text", "")})
        self.assertEqual("Text<b>bold</b>more", result)
    
    def test_all_supported_tags(self):
        """Test all supported formatting tags."""
        result = process_name_template(
            "<i>italic</i> <b>bold</b> <u>underline</u> <sc>smallcaps</sc> <sup>super</sup> <sub>sub</sub>",
            {"_": ("Text", "")}
        )
        expected = "<i>italic</i> <b>bold</b> <u>underline</u> <sc>smallcaps</sc> <sup>super</sup> <sub>sub</sub>"
        self.assertEqual(expected, result)


class TestEscapeCharacters(unittest.TestCase):
    """Test escape character handling."""
    
    def test_escape_bracket(self):
        """Test escaping square brackets."""
        result = process_name_template("[Person] /[This is in brackets/].", {"Person": ("Name", "John")})
        self.assertEqual("John [This is in brackets].", result)
    
    def test_escape_angle_bracket(self):
        """Test escaping angle brackets."""
        result = process_name_template("Value /< 10", {"_": ("Text", "")})
        self.assertEqual("Value < 10", result)
    
    def test_escape_forward_slash(self):
        """Test escaping forward slash."""
        result = process_name_template("Path: C://Users", {"_": ("Text", "")})
        self.assertEqual("Path: C:/Users", result)
    
    def test_escape_prevents_field_substitution(self):
        """Test that escaped brackets prevent field substitution."""
        result = process_name_template("Keyword /[person/] found", {"person": ("Name", "ignored")})
        self.assertEqual("Keyword [person] found", result)
    
    def test_escape_prevents_switch(self):
        """Test that escaped angle brackets prevent switch interpretation."""
        field_data = {"A": ("Text", "value")}
        result = process_name_template("/< /[A/] | text />", field_data)
        self.assertEqual("< [A] | text >", result)


class TestEmptyAndNullInputs(unittest.TestCase):
    """Test handling of empty and null inputs."""
    
    def test_empty_field_data_raises_error(self):
        """Test that empty field data dictionary raises error (programming error)."""
        with self.assertRaises(NameTemplateProcessingError) as context:
            process_name_template("[Person] was born.", {})
        self.assertIn("field_data cannot be empty", str(context.exception))
    
    def test_none_field_data_raises_error(self):
        """Test that None field data raises error (programming error)."""
        with self.assertRaises(NameTemplateProcessingError) as context:
            process_name_template("[Person]", {})
        self.assertIn("field_data cannot be empty", str(context.exception))
    
    def test_none_flags_treated_as_empty(self):
        """Test that None flags are treated as empty."""
        field_data = {"A": ("Text", "value")}
        result = process_name_template("<?[A]|Has value.>", field_data, None)
        self.assertEqual("Has value.", result)
    
    def test_empty_flags_dict(self):
        """Test with empty flags dictionary."""
        field_data = {"A": ("Text", "value")}
        result = process_name_template("<?[A]|Has value.>", field_data, {})
        self.assertEqual("Has value.", result)


class TestEdgeCases(unittest.TestCase):
    """Test edge cases and error conditions."""
    
    def test_unclosed_field_bracket(self):
        """Test that unclosed field bracket is left as-is."""
        result = process_name_template("[Person", {"Person": ("Name", "John")})
        # Unclosed bracket should not be processed
        self.assertEqual("[Person", result)
    
    def test_nested_brackets_in_field(self):
        """Test that nested brackets in fields are handled correctly."""
        # Only matching [..] with no internal brackets are processed
        result = process_name_template("[[Person]]", {"Person": ("Name", "John")})
        # The inner [Person] gets replaced
        self.assertEqual("[John]", result)
    
    def test_whitespace_in_options(self):
        """Test that whitespace in options is handled."""
        field_data = {"Name": ("Name", "john doe")}
        # Options should be stripped of spaces
        result = process_name_template("[Name : Proper]", field_data)
        # Space after : should be stripped
        self.assertEqual("John Doe", result)
    
    def test_many_pipes_in_switch(self):
        """Test switch with many pieces."""
        field_data = {f"F{i}": ("Text", "") for i in range(5)}
        field_data["F5"] = ("Text", "found")
        result = process_name_template("<[F0]|[F1]|[F2]|[F3]|[F4]|[F5]|default>", field_data)
        self.assertEqual("found", result)
    
    def test_field_name_with_numbers_and_underscores(self):
        """Test field names with numbers and underscores."""
        field_data = {"Field_1": ("Text", "value1"), "Field2Name": ("Text", "value2")}
        result = process_name_template("[Field_1] and [Field2Name]", field_data)
        self.assertEqual("value1 and value2", result)


class TestComplexRealWorldExamples(unittest.TestCase):
    """Test complex real-world template examples."""
    
    def test_birth_sentence(self):
        """Test a typical birth sentence template."""
        field_data = {
            "Person": ("Name", "John Doe"),
            "Date": ("Date", "1900"),
            "PlaceDetails": ("Text", ""),
            "Place": ("Place", "New York"),
        }
        template = "[Person] was born<[Date]><[PlaceDetails]><[Place]>."
        result = process_name_template(template, field_data)
        self.assertEqual("John Doe was born1900New York.", result)
    
    def test_format_string(self):
        """Test formatting option in template."""
        field_data = {
            "Format": ("Text", "database and digital images"),
            "Type": ("Text", ""),
        }
        template = "<[Format],| digital image,>"
        result = process_name_template(template, field_data)
        self.assertEqual("database and digital images,", result)
    
    def test_privately_held_source(self):
        """Test privately held source template."""
        field_data = {
            "LastKnownOwner": ("Name", "Jane Smith"),
            "Description": ("Text", ""),
        }
        template = "<privately held by [LastKnownOwner], >"
        result = process_name_template(template, field_data)
        self.assertEqual("privately held by Jane Smith, ", result)
    
    def test_conditional_role(self):
        """Test conditional role text."""
        field_data = {
            "Nurse": ("Text", ""),
        }
        template = "<?[Nurse]||He didn't have a nurse.>"
        result = process_name_template(template, field_data)
        self.assertEqual("He didn't have a nurse.", result)
    
    def test_citation_with_all_features(self):
        """Test a template using most features."""
        field_data = {
            "Person": ("Name", "john doe"),
            "Date": ("Date", "1 january 1900"),
            "Place": ("Place", "new york, new york"),
            "Source": ("Text", "census"),
            "Page": ("Text", "123"),
        }
        template = "<b>[Person:Proper]</b>, <i>[Source]</i>< [Date]>< [Place]>, page [Page]."
        result = process_name_template(template, field_data)
        self.assertEqual("<b>John Doe</b>, <i>census</i> 1 january 1900 new york, new york, page 123.", result)


if __name__ == '__main__':
    unittest.main()
