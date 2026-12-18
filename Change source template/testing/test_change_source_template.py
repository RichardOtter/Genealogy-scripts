import configparser
import importlib.util
import io
import sqlite3
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "ChangeSourceTemplate.py"
SPEC = importlib.util.spec_from_file_location("change_source_template", SCRIPT_PATH)
CHANGE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CHANGE
SPEC.loader.exec_module(CHANGE)


class ChangeSourceTemplateTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.addCleanup(self.connection.close)
        self.connection.create_collation(
            "RMNOCASE", lambda left, right: (left.lower() > right.lower()) -
            (left.lower() < right.lower()))
        self.connection.executescript("""
            CREATE TABLE SourceTemplateTable (
                TemplateID INTEGER PRIMARY KEY,
                Name TEXT,
                FieldDefs BLOB
            );
            CREATE TABLE SourceTable (
                SourceID INTEGER PRIMARY KEY,
                Name TEXT,
                TemplateID INTEGER,
                Fields BLOB
            );
            CREATE TABLE CitationTable (
                CitationID INTEGER PRIMARY KEY,
                SourceID INTEGER,
                CitationName TEXT,
                Fields BLOB
            );
        """)
        old_defs = b"""<Root><Fields>
            <Field><FieldName>Title</FieldName><Type>Text</Type><CitationField>False</CitationField></Field>
            <Field><FieldName>OldSource</FieldName><Type>Text</Type><CitationField>False</CitationField></Field>
            <Field><FieldName>Person</FieldName><Type>Name</Type><CitationField>True</CitationField></Field>
            <Field><FieldName>Page</FieldName><Type>Text</Type><CitationField>True</CitationField></Field>
        </Fields></Root>"""
        new_defs = b"""<Root><Fields>
            <Field><FieldName>Title</FieldName><Type>Text</Type><CitationField>False</CitationField></Field>
            <Field><FieldName>NewSource</FieldName><Type>Text</Type><CitationField>False</CitationField></Field>
            <Field><FieldName>PersonName</FieldName><Type>Name</Type><CitationField>True</CitationField></Field>
            <Field><FieldName>Volume</FieldName><Type>Text</Type><CitationField>True</CitationField></Field>
        </Fields></Root>"""
        self.connection.execute(
            "INSERT INTO SourceTemplateTable VALUES (1, 'Old Template', ?)",
            (old_defs,))
        self.connection.execute(
            "INSERT INTO SourceTemplateTable VALUES (2, 'New Template', ?)",
            (new_defs,))
        self.connection.execute(
            "INSERT INTO SourceTable VALUES (10, 'Selected Source', 1, ?)",
            (b"""<Root><Fields>
                <Field><Name>Title</Name><Value>The Census</Value></Field>
                <Field><Name>OldSource</Name><Value>Remove me</Value></Field>
            </Fields></Root>""",))
        self.connection.execute(
            "INSERT INTO CitationTable VALUES (20, 10, 'Old citation', ?)",
            (b"""<Root><Fields>
                <Field><Name>Person</Name><Value>John Doe</Value></Field>
                <Field><Name>Page</Name><Value>42</Value></Field>
            </Fields></Root>""",))
        self.connection.commit()

    def source_config(self, make_changes="off"):
        config = configparser.ConfigParser(interpolation=None)
        config.read_dict({
            "OPTIONS": {
                "CHECK_MAPPING_DETAILS": "off",
                "MAKE_CHANGES": make_changes,
            },
            "SOURCE_TEMPLATES": {
                "TEMPLATE_OLD": '"Old Template"',
                "TEMPLATE_NEW": '"New Template"',
            },
            "SOURCES": {"SOURCE_NAME_LIKE": "%"},
            "FIELD_MAP": {
                "MAPPING_SOURCE": "Title > Title\nOldSource > NULL\nNULL > NewSource",
                "MAPPING_CITATION":
                    "Person > PersonName\nPage > Volume\nNULL > NewCitation",
            },
        })
        return config

    def test_parse_field_mapping(self):
        self.assertEqual(
            [["Title", "Title"], ["OldSource", "NULL"], ["NULL", "NewSource"]],
            CHANGE.parse_field_mapping(
                ' "Title" > "Title"\nOldSource > NULL\nNULL > NewSource '))

    def test_adjust_xml_fields_renames_deletes_and_creates_fields(self):
        root = ET.fromstring(
            b"<Root><Fields>"
            b"<Field><Name>Title</Name><Value>The Census</Value></Field>"
            b"<Field><Name>OldSource</Name><Value>Remove me</Value></Field>"
            b"</Fields></Root>")
        CHANGE.adjust_xml_fields(
            [["Title", "Title"], ["OldSource", "NULL"],
             ["NULL", "NewSource"]],
            root)
        fields = root.findall("./Fields/Field")
        self.assertEqual(["Title", "NewSource"], [item.findtext("Name") for item in fields])
        self.assertEqual("The Census", fields[0].findtext("Value"))
        self.assertIsNotNone(fields[1].find("Value"))
        self.assertNotIn("NULL", [item.findtext("Name") for item in fields])

    def test_adjust_xml_fields_rejects_duplicate_targets(self):
        root = ET.fromstring(
            b"<Root><Fields>"
            b"<Field><Name>OldName</Name><Value>One</Value></Field>"
            b"<Field><Name>NewName</Name><Value>Existing</Value></Field>"
            b"</Fields></Root>")
        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception, "duplicate Name"):
            CHANGE.adjust_xml_fields([["OldName", "NewName"]], root)

    def test_get_root_element_supports_bytes_prefix_and_missing_fields(self):
        self.connection.execute(
            "UPDATE SourceTable SET Fields = ? WHERE SourceID = 10",
            (b"\xef\xbb\xbfjunk<Root><Fields/></Root>",))
        root = CHANGE.get_root_element(self.connection, SourceID=10)
        self.assertEqual("Root", root.tag)
        self.assertIsNotNone(root.find("./Fields"))

        self.connection.execute(
            "UPDATE SourceTable SET Fields = '<Root><Other>keep</Other></Root>' "
            "WHERE SourceID = 10")
        root = CHANGE.get_root_element(self.connection, SourceID=10)
        self.assertEqual("keep", root.findtext("Other"))
        self.assertIsNotNone(root.find("./Fields"))

    def test_template_field_parsing_and_template_name_checks(self):
        fields = CHANGE.get_list_src_template_fields(1, self.connection)
        self.assertEqual(
            [("Old Template", "source", "Text", "Title"),
             ("Old Template", "source", "Text", "OldSource"),
             ("Old Template", "citation", "Name", "Person"),
             ("Old Template", "citation", "Text", "Page")],
            fields)

        report = io.StringIO()
        CHANGE.check_source_templates(
            report, self.connection, "old template", "NEW TEMPLATE")
        self.assertIn('"old template" checks out OK', report.getvalue())
        self.assertIn('"NEW TEMPLATE" checks out OK', report.getvalue())

        report = io.StringIO()
        CHANGE.check_source_templates(
            report, self.connection, "Missing", "New Template")
        self.assertIn('Could not find a SourceTemplate named: "Missing"', report.getvalue())

        report = io.StringIO()
        CHANGE.check_source_templates(
            report, self.connection, "Old Template", "Old Template")
        self.assertEqual(
            "The old and new template names must be different.",
            report.getvalue())

    def test_check_mapping_feature_accepts_valid_mapping(self):
        report = io.StringIO()
        config = self.source_config()
        # Remove the citation destination not present in the old/correct new template
        # while keeping the source and citation categories unambiguous.
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        config["FIELD_MAP"]["MAPPING_SOURCE"] = (
            "Title > Title\nOldSource > NULL\nNULL > NewSource")
        CHANGE.check_mapping_feature(config, report, self.connection)
        self.assertIn("No problems detected", report.getvalue())

    def test_check_mapping_warns_about_unmapped_old_and_new_fields(self):
        config = self.source_config()
        config["FIELD_MAP"]["MAPPING_SOURCE"] = "Title > Title"
        config["FIELD_MAP"]["MAPPING_CITATION"] = "Person > PersonName"
        report = io.StringIO()

        CHANGE.check_mapping_feature(config, report, self.connection)

        output = report.getvalue()
        self.assertIn(
            'The new source field "NewSource" is not a MAPPING_SOURCE '
            'destination and will not be created.', output)
        self.assertIn(
            'The old source field "OldSource" is not mapped and is absent '
            "from the new template", output)
        self.assertIn(
            'The new citation field "Volume" is not a MAPPING_CITATION '
            'destination and will not be created.', output)
        self.assertIn(
            'The old citation field "Page" is not mapped and is absent '
            "from the new template", output)
        self.assertIn("Mapping checks completed with warnings", output)
        self.assertNotIn("No problems detected", output)

    def test_check_mapping_warns_when_field_types_change(self):
        new_defs = self.connection.execute(
            "SELECT FieldDefs FROM SourceTemplateTable WHERE TemplateID = 2"
        ).fetchone()[0]
        new_defs = new_defs.replace(
            b"<Field><FieldName>NewSource</FieldName><Type>Text</Type>",
            b"<Field><FieldName>NewSource</FieldName><Type>Date</Type>")
        self.connection.execute(
            "UPDATE SourceTemplateTable SET FieldDefs = ? WHERE TemplateID = 2",
            (new_defs,))

        config = self.source_config()
        config["FIELD_MAP"]["MAPPING_SOURCE"] = (
            "Title > Title\nOldSource > NewSource")
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        report = io.StringIO()

        CHANGE.check_mapping_feature(config, report, self.connection)

        self.assertIn(
            'MAPPING_SOURCE maps "OldSource" (Text) to "NewSource" (Date); '
            "verify the type change is intended.", report.getvalue())

    def test_check_mapping_warns_about_duplicate_template_field_names(self):
        new_defs = self.connection.execute(
            "SELECT FieldDefs FROM SourceTemplateTable WHERE TemplateID = 2"
        ).fetchone()[0]
        duplicate_field = (
            b"<Field><FieldName>NewSource</FieldName><Type>Text</Type>"
            b"<CitationField>False</CitationField></Field>")
        new_defs = new_defs.replace(b"</Fields>", duplicate_field + b"</Fields>")
        self.connection.execute(
            "UPDATE SourceTemplateTable SET FieldDefs = ? WHERE TemplateID = 2",
            (new_defs,))

        config = self.source_config()
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        report = io.StringIO()

        CHANGE.check_mapping_feature(config, report, self.connection)

        self.assertIn(
            'The new source template defines the source field "NewSource" '
            "more than once.", report.getvalue())

    def test_make_changes_reports_mapping_warnings_and_continues(self):
        config = self.source_config(make_changes="on")
        config["FIELD_MAP"]["MAPPING_SOURCE"] = "Title > Title"
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        report = io.StringIO()

        CHANGE.run_selected_features(config, self.connection, report)

        self.assertIn("Mapping warnings:", report.getvalue())
        self.assertEqual(
            2,
            self.connection.execute(
                "SELECT TemplateID FROM SourceTable WHERE SourceID = 10"
            ).fetchone()[0])

    def test_check_mapping_feature_rejects_wrong_field_category(self):
        config = self.source_config()
        config["FIELD_MAP"]["MAPPING_SOURCE"] = "Person > Title"
        report = io.StringIO()
        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "is not a source field"):
            CHANGE.check_mapping_feature(config, report, self.connection)
        output = report.getvalue()
        self.assertIn("Source mapping:\nPerson > Title", output)
        self.assertIn(
            "Citation mapping:\nPerson > PersonName\nPage > Volume", output)

    def test_information_steps_run_when_both_options_are_off(self):
        config = self.source_config()
        config.remove_section("FIELD_MAP")
        report = io.StringIO()

        CHANGE.run_selected_features(config, self.connection, report)

        output = report.getvalue()
        self.assertIn(
            "=====================================================\nSOURCE TEMPLATES\n"
            "=====================================================\n",
            output)
        self.assertIn('"Old Template" checks out OK', output)
        self.assertIn('"New Template" checks out OK', output)
        self.assertIn("Selected Source", output)
        self.assertIn("OldSource", output)
        self.assertIn("PersonName", output)
        self.assertIn('source     Text   "Title"', output)
        self.assertIn('citation   Name   "Person"', output)
        self.assertIn(
            "=====================================================\nTEMPLATE DETAILS\n"
            "=====================================================\n\nOld Template",
            output)
        self.assertIn(
            "=====================================================\nMATCHING SOURCES\n"
            "=====================================================\n"
            "Sources with template name: \"Old Template\"",
            output)
        self.assertIn(
            "10     Selected Source\n\n\n\n=====================================================\n"
            "TEMPLATE DETAILS",
            output)

    def test_missing_source_matches_are_reported_but_template_details_continue(self):
        config = self.source_config()
        config["SOURCES"]["SOURCE_NAME_LIKE"] = "No matching source"
        report = io.StringIO()

        CHANGE.run_selected_features(config, self.connection, report)

        output = report.getvalue()
        self.assertIn("No sources found", output)
        self.assertIn("OldSource", output)
        self.assertIn("PersonName", output)

    def test_invalid_template_stops_before_dependent_information_steps(self):
        config = self.source_config()
        config["SOURCE_TEMPLATES"]["TEMPLATE_NEW"] = "Missing Template"
        report = io.StringIO()

        CHANGE.run_selected_features(config, self.connection, report)

        output = report.getvalue()
        self.assertIn('Could not find a SourceTemplate named: "Missing Template"', output)
        self.assertNotIn("Sources with template name", output)
        self.assertNotIn("Traceback", output)

    def test_make_changes_validates_mapping_before_any_database_update(self):
        config = self.source_config(make_changes="on")
        config["FIELD_MAP"]["MAPPING_SOURCE"] = "OldSource > PersonName"
        config["FIELD_MAP"]["MAPPING_CITATION"] = "Person > PersonName\nPage > Volume"
        original_source = self.connection.execute(
            "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
        ).fetchone()

        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "MAPPING_SOURCE line 1.*not a source field"):
            CHANGE.run_selected_features(config, self.connection, io.StringIO())

        self.assertEqual(
            original_source,
            self.connection.execute(
                "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
            ).fetchone())
        self.assertEqual(
            b"""<Root><Fields>
                <Field><Name>Person</Name><Value>John Doe</Value></Field>
                <Field><Name>Page</Name><Value>42</Value></Field>
            </Fields></Root>""",
            self.connection.execute(
                "SELECT Fields FROM CitationTable WHERE CitationID = 20"
            ).fetchone()[0])

    def test_make_changes_rejects_malformed_mapping_without_updates(self):
        config = self.source_config(make_changes="on")
        config["FIELD_MAP"]["MAPPING_SOURCE"] = "OldSource without destination"
        before = self.connection.execute(
            "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
        ).fetchone()

        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "MAPPING_SOURCE line 1 must use the format"):
            CHANGE.run_selected_features(config, self.connection, io.StringIO())

        self.assertEqual(
            before,
            self.connection.execute(
                "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
            ).fetchone())

    def test_make_changes_reports_missing_mapping_configuration(self):
        config = self.source_config(make_changes="on")
        config.remove_section("FIELD_MAP")
        original_source = self.connection.execute(
            "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
        ).fetchone()

        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "Set TEMPLATE_OLD and TEMPLATE_NEW.*MAPPING_SOURCE"):
            CHANGE.run_selected_features(config, self.connection, io.StringIO())

        self.assertEqual(
            original_source,
            self.connection.execute(
                "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
            ).fetchone())

    def test_make_changes_reports_when_source_pattern_matches_nothing(self):
        config = self.source_config(make_changes="on")
        config["SOURCES"]["SOURCE_NAME_LIKE"] = "No matching source"
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        original_source = self.connection.execute(
            "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
        ).fetchone()

        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "No sources match \\[SOURCES\\] SOURCE_NAME_LIKE"):
            CHANGE.run_selected_features(config, self.connection, io.StringIO())

        self.assertEqual(
            original_source,
            self.connection.execute(
                "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
            ).fetchone())

    def test_make_changes_preflights_all_sources_before_updating_any(self):
        config = self.source_config(make_changes="on")
        config["FIELD_MAP"]["MAPPING_SOURCE"] = (
            "Title > Title\nOldSource > NULL\nNULL > NewSource")
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        self.connection.execute(
            "INSERT INTO SourceTable VALUES (11, 'Invalid Source', 1, 'not XML')")
        original_source = self.connection.execute(
            "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
        ).fetchone()
        original_citation = self.connection.execute(
            "SELECT Fields FROM CitationTable WHERE CitationID = 20"
        ).fetchone()

        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "Cannot safely apply the configured mappings to source"):
            CHANGE.run_selected_features(config, self.connection, io.StringIO())

        self.assertEqual(
            original_source,
            self.connection.execute(
                "SELECT TemplateID, Fields FROM SourceTable WHERE SourceID = 10"
            ).fetchone())
        self.assertEqual(
            original_citation,
            self.connection.execute(
                "SELECT Fields FROM CitationTable WHERE CitationID = 20"
            ).fetchone())

    def test_remaining_options_must_be_mutually_exclusive(self):
        config = self.source_config(make_changes="on")
        config["OPTIONS"]["CHECK_MAPPING_DETAILS"] = "on"
        report = io.StringIO()

        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "Only one of CHECK_MAPPING_DETAILS and MAKE_CHANGES"):
            CHANGE.run_selected_features(config, self.connection, report)
        self.assertIn('"Old Template" checks out OK', report.getvalue())
        self.assertIn("OldSource", report.getvalue())

    def test_make_changes_updates_source_citations_and_template_id(self):
        config = self.source_config(make_changes="on")
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        config["FIELD_MAP"]["MAPPING_SOURCE"] = (
            "Title > Title\nOldSource > NULL\nNULL > NewSource")
        report = io.StringIO()
        CHANGE.make_changes_feature(config, report, self.connection)

        source = CHANGE.get_root_element(self.connection, SourceID=10)
        source_fields = {
            item.findtext("Name"): item.findtext("Value")
            for item in source.findall("./Fields/Field")
        }
        self.assertEqual({
            "Title": "The Census",
            "NewSource": "",
        }, source_fields)
        citation = CHANGE.get_root_element(self.connection, CitationID=20)
        citation_fields = {
            item.findtext("Name"): item.findtext("Value")
            for item in citation.findall("./Fields/Field")
        }
        self.assertEqual({
            "PersonName": "John Doe",
            "Volume": "42",
        }, citation_fields)
        self.assertEqual(
            2,
            self.connection.execute(
                "SELECT TemplateID FROM SourceTable WHERE SourceID = 10"
            ).fetchone()[0])
        self.assertIn("Selected Source", report.getvalue())

    def test_convert_citation_writes_xml_without_committing_source_transaction(self):
        config = self.source_config()
        CHANGE.convert_citation(
            20, [["Person", "PersonName"], ["Page", "Volume"]],
            config, self.connection)
        citation = CHANGE.get_root_element(self.connection, CitationID=20)
        self.assertEqual(
            ["PersonName", "Volume"],
            [item.findtext("Name") for item in citation.findall("./Fields/Field")])

    def test_run_selected_features_uses_make_changes(self):
        config = self.source_config(make_changes="on")
        config["FIELD_MAP"]["MAPPING_CITATION"] = (
            "Person > PersonName\nPage > Volume")
        config["FIELD_MAP"]["MAPPING_SOURCE"] = (
            "Title > Title\nOldSource > NULL\nNULL > NewSource")
        report = io.StringIO()
        CHANGE.run_selected_features(config, self.connection, report)
        self.assertEqual(
            2,
            self.connection.execute(
                "SELECT TemplateID FROM SourceTable WHERE SourceID = 10"
            ).fetchone()[0])

    def test_invalid_option_boolean_is_rejected(self):
        config = self.source_config(make_changes="invalid")
        with self.assertRaises(CHANGE.RMc.RM_Py_Exception):
            CHANGE.run_selected_features(config, self.connection, io.StringIO())


if __name__ == "__main__":
    unittest.main()
