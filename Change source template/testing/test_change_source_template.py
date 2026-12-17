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
                "CHECK_TEMPLATE_NAMES": "off",
                "LIST_SOURCES": "off",
                "LIST_TEMPLATE_DETAILS": "off",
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

    def test_parse_field_mapping_and_unquote_config_string(self):
        self.assertEqual(
            [["Title", "Title"], ["OldSource", "NULL"], ["NULL", "NewSource"]],
            CHANGE.parse_field_mapping(
                ' "Title" > "Title"\nOldSource > NULL\nNULL > NewSource '))
        self.assertEqual("Old Template", CHANGE.unquote_config_string('"Old Template"'))
        self.assertEqual("Old Template", CHANGE.unquote_config_string("'Old Template'"))
        self.assertEqual("unquoted", CHANGE.unquote_config_string("unquoted"))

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
            "Title > Title\nOldSource > NULL")
        CHANGE.check_mapping_feature(config, report, self.connection)
        self.assertIn("No problems detected", report.getvalue())

    def test_check_mapping_feature_rejects_wrong_field_category(self):
        config = self.source_config()
        config["FIELD_MAP"]["MAPPING_SOURCE"] = "Person > Title"
        with self.assertRaisesRegex(
                CHANGE.RMc.RM_Py_Exception,
                "is not a source field"):
            CHANGE.check_mapping_feature(config, io.StringIO(), self.connection)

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
