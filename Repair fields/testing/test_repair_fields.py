import configparser
import importlib.util
import io
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "RepairFields.py"
SPEC = importlib.util.spec_from_file_location("repair_fields", SCRIPT_PATH)
REPAIR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REPAIR)


class RepairFieldsTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.addCleanup(self.connection.close)
        self.connection.executescript("""
            CREATE TABLE SourceTemplateTable (TemplateID INTEGER PRIMARY KEY, Name TEXT, FieldDefs BLOB);
            CREATE TABLE SourceTable (SourceID INTEGER PRIMARY KEY, Name TEXT, TemplateID INTEGER, Fields BLOB);
            CREATE TABLE CitationTable (CitationID INTEGER PRIMARY KEY, SourceID INTEGER, Fields BLOB);
        """)
        self.connection.execute(
            "INSERT INTO SourceTemplateTable VALUES (1, 'Template', ?)",
            (b"""<Root><Fields>
                <Field><FieldName>Title</FieldName><CitationField>False</CitationField></Field>
                <Field><FieldName>Author</FieldName><CitationField>0</CitationField></Field>
                <Field><FieldName>Page</FieldName><CitationField>True</CitationField></Field>
                <Field><FieldName>Date</FieldName><CitationField>1</CitationField></Field>
            </Fields></Root>""",),
        )
        self.connection.execute(
            "INSERT INTO SourceTable VALUES (1, 'Selected', 1, ?)",
            (b"<Root><Fields><Field><Name>title</Name><Value>Keep</Value></Field>"
             b"<Field><Name>Author</Name></Field></Fields></Root>",),
        )
        self.connection.execute(
            "INSERT INTO CitationTable VALUES (1, 1, ?)",
            (b"<Root><Fields><Field><Name>PAGE</Name><Value>42</Value></Field>"
             b"</Fields></Root>",),
        )
        self.connection.commit()

    def run_repair(self, changes="on"):
        config = configparser.ConfigParser(interpolation=None)
        config.read_dict({"REPAIR_FIELDS": {"MAKE_CHANGES": changes}})
        report = io.StringIO()
        REPAIR.run_repair_fields(config, self.connection, report)
        return report.getvalue()

    def fields(self, table):
        xml = self.connection.execute(f"SELECT Fields FROM {table} WHERE rowid = 1").fetchone()[0]
        return ET.fromstring(xml).findall("./Fields/Field")

    def test_preview_and_update_both_tables_preserving_existing_values(self):
        before = self.connection.execute("SELECT Fields FROM SourceTable").fetchone()[0]
        report = self.run_repair("off")
        self.assertIn("Sources needing repair: 1", report)
        self.assertIn("Citations needing repair: 1", report)
        self.assertEqual(before, self.connection.execute("SELECT Fields FROM SourceTable").fetchone()[0])

        self.run_repair()
        source_fields = self.fields("SourceTable")
        citation_fields = self.fields("CitationTable")
        self.assertEqual(["title", "Author"], [f.findtext("Name") for f in source_fields])
        self.assertEqual("Keep", source_fields[0].findtext("Value"))
        self.assertIsNotNone(source_fields[1].find("Value"))
        self.assertEqual(["PAGE", "Date"], [f.findtext("Name") for f in citation_fields])
        self.assertEqual("42", citation_fields[0].findtext("Value"))
        self.assertIsNotNone(citation_fields[1].find("Value"))
        report = self.run_repair()
        self.assertIn("Sources updated: 0", report)
        self.assertIn("Citations updated: 0", report)

    def test_empty_xml_and_missing_fields_element(self):
        self.connection.execute("UPDATE SourceTable SET Fields = NULL")
        self.connection.execute("UPDATE CitationTable SET Fields = '<Root><Other>keep</Other></Root>'")
        self.run_repair()
        self.assertEqual(["Title", "Author"], [f.findtext("Name") for f in self.fields("SourceTable")])
        self.assertEqual(["Page", "Date"], [f.findtext("Name") for f in self.fields("CitationTable")])
        xml = self.connection.execute("SELECT Fields FROM CitationTable").fetchone()[0]
        self.assertEqual("keep", ET.fromstring(xml).findtext("Other"))

    def test_all_matching_sources_including_duplicate_names_are_processed(self):
        self.connection.execute("INSERT INTO SourceTable VALUES (2, 'Duplicate', 1, NULL)")
        self.connection.execute("INSERT INTO SourceTable VALUES (3, 'Duplicate', 1, NULL)")
        self.connection.execute("INSERT INTO SourceTable VALUES (4, 'Free form', 0, NULL)")
        report = self.run_repair()
        self.assertIn("Sources updated: 4", report)
        self.assertIsNotNone(self.connection.execute(
            "SELECT Fields FROM SourceTable WHERE SourceID = 2").fetchone()[0])
        self.assertIsNotNone(self.connection.execute(
            "SELECT Fields FROM SourceTable WHERE SourceID = 3").fetchone()[0])
        xml = self.connection.execute(
            "SELECT Fields FROM SourceTable WHERE SourceID = 4").fetchone()[0]
        self.assertEqual(["Footnote", "ShortFootnote", "Bibliography"],
                         [field.findtext("Name") for field in ET.fromstring(xml).findall("./Fields/Field")])

    def test_extra_fields_are_reported_and_preserved_in_preview_and_update(self):
        source_xml = (b"<Root><Fields>"
                      b"<Field><Name>title</Name><Value>Keep</Value></Field>"
                      b"<Field><Name>ExtraSource</Name><Value>Source data</Value></Field>"
                      b"<Field><Name>Page</Name><Value>Wrong record type</Value></Field>"
                      b"</Fields></Root>")
        citation_xml = (b"<Root><Fields>"
                        b"<Field><Name>PAGE</Name><Value>42</Value></Field>"
                        b"<Field><Name>ExtraCitation</Name><Value>Citation data</Value></Field>"
                        b"</Fields></Root>")
        self.connection.execute("UPDATE SourceTable SET Fields = ?", (source_xml,))
        self.connection.execute("UPDATE CitationTable SET Fields = ?", (citation_xml,))

        for mode in ("off", "on", "on"):
            report = self.run_repair(mode)
            self.assertIn("Extra source fields: 'ExtraSource', 'Page'", report)
            self.assertIn("CitationID 1 extra fields: 'ExtraCitation'", report)
            if mode == "off":
                self.assertEqual(source_xml, self.connection.execute(
                    "SELECT Fields FROM SourceTable").fetchone()[0])
                self.assertEqual(citation_xml, self.connection.execute(
                    "SELECT Fields FROM CitationTable").fetchone()[0])
        self.assertEqual("Source data", self.fields("SourceTable")[1].findtext("Value"))
        self.assertEqual("Citation data", self.fields("CitationTable")[1].findtext("Value"))
        self.assertIn("Sources updated: 0", report)
        self.assertIn("Citations updated: 0", report)

    def test_extra_fields_reported_when_no_fields_defined(self):
        self.connection.execute(
            "UPDATE SourceTemplateTable SET FieldDefs = '<Root><Fields/></Root>'")
        source_xml = b"<Root><Fields><Field><Value>Unnamed data</Value></Field></Fields></Root>"
        self.connection.execute("UPDATE SourceTable SET Fields = ?", (source_xml,))
        report = self.run_repair()
        self.assertIn("Extra source fields: <unnamed>", report)
        self.assertIn("CitationID 1 extra fields: 'PAGE'", report)
        self.assertEqual(source_xml, self.connection.execute(
            "SELECT Fields FROM SourceTable").fetchone()[0])

    def test_report_sorted_by_template_source_and_citation(self):
        self.connection.execute(
            "INSERT INTO SourceTemplateTable SELECT 2, 'A Template', FieldDefs "
            "FROM SourceTemplateTable WHERE TemplateID = 1")
        self.connection.execute("INSERT INTO SourceTable VALUES (2, 'Z Source', 2, NULL)")
        self.connection.execute("INSERT INTO SourceTable VALUES (3, 'A Source', 2, NULL)")
        self.connection.execute("INSERT INTO CitationTable VALUES (10, 3, NULL)")
        self.connection.execute("INSERT INTO CitationTable VALUES (2, 3, NULL)")
        report = self.run_repair("off")
        markers = [
            "Source Template Name: A Template (TemplateID 2)",
            "Source Name: A Source (SourceID 3)",
            "CitationID 2 missing fields",
            "CitationID 10 missing fields",
            "Source Name: Z Source (SourceID 2)",
            "Source Template Name: Template (TemplateID 1)",
            "Source Name: Selected (SourceID 1)",
        ]
        positions = [report.index(marker) for marker in markers]
        self.assertEqual(sorted(positions), positions)

    def test_same_template_names_keep_distinct_ids_in_report(self):
        self.connection.execute(
            "INSERT INTO SourceTemplateTable SELECT 2, Name, FieldDefs "
            "FROM SourceTemplateTable WHERE TemplateID = 1")
        self.connection.execute("INSERT INTO SourceTable VALUES (2, 'A Source', 2, NULL)")
        report = self.run_repair("off")
        first = report.index("Source Template Name: Template (TemplateID 2)")
        second = report.index("Source Template Name: Template (TemplateID 1)")
        self.assertLess(first, report.index("Source Name: A Source (SourceID 2)"))
        self.assertLess(first, second)
        self.assertLess(second, report.index("Source Name: Selected (SourceID 1)"))

    def test_free_form_citations_are_previewed_repaired_and_reported(self):
        source_xml = b"<Root><Fields><Field><Name>FreeFormData</Name></Field></Fields></Root>"
        self.connection.execute(
            "INSERT INTO SourceTable VALUES (2, 'Free form', 0, ?)", (source_xml,))
        self.connection.execute("INSERT INTO CitationTable VALUES (2, 2, NULL)")
        self.connection.execute(
            "INSERT INTO CitationTable VALUES (3, 2, ?)",
            (b"<Root><Fields><Field><Name>pAgE</Name><Value>42</Value></Field>"
             b"<Field><Name>Other</Name><Value>Keep</Value></Field></Fields></Root>",))
        self.connection.execute(
            "INSERT INTO CitationTable VALUES (4, 2, ?)",
            (b"<Root><Fields><Field><Name>Page</Name></Field></Fields></Root>",))

        report = self.run_repair("off")
        self.assertIn("Source Template Name: FREE-FORM SOURCE (No Template) (TemplateID 0)", report)
        self.assertIn("Missing source fields: Footnote, ShortFootnote, Bibliography", report)
        self.assertIn("Extra source fields: 'FreeFormData'", report)
        self.assertEqual(source_xml, self.connection.execute(
            "SELECT Fields FROM SourceTable WHERE SourceID = 2").fetchone()[0])
        self.assertIn("CitationID 2 missing fields: Page", report)
        self.assertIn("CitationID 3 extra fields: 'Other'", report)
        self.assertIn("CitationID 4 missing fields: Page", report)
        self.assertIsNone(self.connection.execute(
            "SELECT Fields FROM CitationTable WHERE CitationID = 2").fetchone()[0])

        report = self.run_repair()
        self.assertIn("CitationID 3 extra fields: 'Other'", report)
        xml = self.connection.execute(
            "SELECT Fields FROM SourceTable WHERE SourceID = 2").fetchone()[0]
        self.assertEqual(["FreeFormData", "Footnote", "ShortFootnote", "Bibliography"],
                         [field.findtext("Name") for field in ET.fromstring(xml).findall("./Fields/Field")])
        xml = self.connection.execute(
            "SELECT Fields FROM CitationTable WHERE CitationID = 2").fetchone()[0]
        self.assertEqual("Page", ET.fromstring(xml).findtext("./Fields/Field/Name"))
        self.assertIsNotNone(ET.fromstring(xml).find("./Fields/Field/Value"))
        xml = self.connection.execute(
            "SELECT Fields FROM CitationTable WHERE CitationID = 3").fetchone()[0]
        self.assertEqual("42", ET.fromstring(xml).findtext("./Fields/Field/Value"))
        self.assertEqual("Keep", ET.fromstring(xml).findall("./Fields/Field")[1].findtext("Value"))
        xml = self.connection.execute(
            "SELECT Fields FROM CitationTable WHERE CitationID = 4").fetchone()[0]
        self.assertIsNotNone(ET.fromstring(xml).find("./Fields/Field/Value"))
        report = self.run_repair()
        self.assertIn("Sources updated: 0", report)
        self.assertIn("Citations updated: 0", report)
        self.assertIn("Extra source fields: 'FreeFormData'", report)
        self.assertIn("CitationID 3 extra fields: 'Other'", report)

    def test_free_form_source_preserves_values_and_repairs_missing_value(self):
        source_xml = (b"<Root><Fields>"
                      b"<Field><Name>footnote</Name><Value>Keep</Value></Field>"
                      b"<Field><Name>ShortFootnote</Name></Field>"
                      b"<Field><Name>Bibliography</Name><Value>Bibliography text</Value></Field>"
                      b"</Fields></Root>")
        self.connection.execute(
            "INSERT INTO SourceTable VALUES (2, 'Free form', 0, ?)", (source_xml,))
        report = self.run_repair()
        self.assertIn("Missing source fields: ShortFootnote", report)
        xml = self.connection.execute(
            "SELECT Fields FROM SourceTable WHERE SourceID = 2").fetchone()[0]
        fields = ET.fromstring(xml).findall("./Fields/Field")
        self.assertEqual(["footnote", "ShortFootnote", "Bibliography"],
                         [field.findtext("Name") for field in fields])
        self.assertEqual("Keep", fields[0].findtext("Value"))
        self.assertIsNotNone(fields[1].find("Value"))
        self.assertEqual("Bibliography text", fields[2].findtext("Value"))

    def test_free_form_uses_page_even_if_template_zero_exists(self):
        self.connection.execute(
            "INSERT INTO SourceTemplateTable VALUES (0, 'Not free form', '<broken')")
        self.connection.execute("INSERT INTO SourceTable VALUES (2, 'Free form', 0, NULL)")
        self.connection.execute("INSERT INTO CitationTable VALUES (2, 2, NULL)")
        report = self.run_repair()
        self.assertIn("Source Template Name: FREE-FORM SOURCE (No Template) (TemplateID 0)", report)
        self.assertIn("CitationID 2 missing fields: Page", report)

    def test_form_feed_is_previewed_and_repaired_without_other_field_changes(self):
        source_xml = (b"\xef\xbb\xbf<Root><Fields>"
                      b"<Field><Name>Title</Name><Value>First\x0cSecond</Value></Field>"
                      b"<Field><Name>Author</Name><Value>Keep</Value></Field>"
                      b"</Fields></Root>")
        citation_xml = (b"<Root><Fields>"
                        b"<Field><Name>Page</Name><Value>1\x0c2</Value></Field>"
                        b"<Field><Name>Date</Name><Value>1900</Value></Field>"
                        b"<Field><Name>Extra</Name><Value>Keep</Value></Field>"
                        b"</Fields></Root>")
        self.connection.execute("UPDATE SourceTable SET Fields = ?", (source_xml,))
        self.connection.execute("UPDATE CitationTable SET Fields = ?", (citation_xml,))

        report = self.run_repair("off")
        self.assertIn("Source invalid XML characters to replace: U+000C -> \u240c (1)", report)
        self.assertIn("CitationID 1 invalid XML characters to replace: U+000C -> \u240c (1)", report)
        self.assertEqual(source_xml, self.connection.execute("SELECT Fields FROM SourceTable").fetchone()[0])
        self.assertEqual(citation_xml, self.connection.execute("SELECT Fields FROM CitationTable").fetchone()[0])

        report = self.run_repair()
        self.assertIn("Source invalid XML characters replaced: U+000C -> \u240c (1)", report)
        self.assertIn("CitationID 1 invalid XML characters replaced: U+000C -> \u240c (1)", report)
        self.assertIn("CitationID 1 extra fields: 'Extra'", report)
        self.assertEqual(source_xml.replace(b"\x0c", "\u240c".encode("utf-8")), self.connection.execute(
            "SELECT Fields FROM SourceTable").fetchone()[0])
        self.assertEqual(citation_xml.replace(b"\x0c", "\u240c".encode("utf-8")), self.connection.execute(
            "SELECT Fields FROM CitationTable").fetchone()[0])
        self.assertIn("Citations updated: 0", self.run_repair())

    def test_utf16_form_feed_repair_preserves_encoding(self):
        source_xml = ("\ufeff<Root><Fields>"
                      "<Field><Name>Title</Name><Value>First\x0cSecond</Value></Field>"
                      "<Field><Name>Author</Name><Value>Keep</Value></Field>"
                      "</Fields></Root>").encode("utf-16-be")
        self.connection.execute("UPDATE SourceTable SET Fields = ?", (source_xml,))
        self.run_repair()
        repaired = self.connection.execute("SELECT Fields FROM SourceTable").fetchone()[0]
        self.assertEqual(source_xml.decode("utf-16-be").replace("\x0c", "\u240c").encode("utf-16-be"), repaired)

    def test_other_disallowed_characters_get_control_pictures_or_labels(self):
        controls = "".join(chr(code) for code in range(32) if code not in (9, 10, 13))
        value = controls + "\t\n\r" + "\ufffe\uffff"
        xml = ("<Root><Fields><Field><Name>Page</Name><Value>" + value
               + "</Value></Field><Field><Name>Date</Name><Value>1900</Value>"
               "</Field></Fields></Root>")
        self.connection.execute("UPDATE CitationTable SET Fields = ?", (xml,))
        report = self.run_repair()
        self.assertIn("U+0000 -> \u2400 (1)", report)
        self.assertIn("U+001F -> \u241f (1)", report)
        self.assertIn("U+FFFE -> [U+FFFE] (1)", report)
        self.assertIn("U+FFFF -> [U+FFFF] (1)", report)
        repaired = self.connection.execute("SELECT Fields FROM CitationTable").fetchone()[0]
        pictures = "".join(chr(0x2400 + ord(char)) for char in controls)
        self.assertIn(pictures + "\t\n\r[U+FFFE][U+FFFF]", repaired)
        ET.fromstring(repaired)

    def test_legacy_encoding_is_converted_without_losing_text_or_cdata(self):
        xml = (b'<?xml version="1.0" encoding="ISO-8859-1"?>'
               b"<Root><Fields><Field><Name>Title</Name><Value><![CDATA[Caf\xe9\x0c]]>"
               b"</Value></Field><Field><Name>Author</Name><Value>Keep</Value>"
               b"</Field></Fields></Root>")
        self.connection.execute("UPDATE SourceTable SET Fields = ?", (xml,))
        self.run_repair()
        repaired = self.connection.execute("SELECT Fields FROM SourceTable").fetchone()[0]
        self.assertIn(b'encoding="UTF-8"', repaired)
        self.assertIn("<![CDATA[Caf\u00e9\u240c]]>", repaired.decode("utf-8"))
        self.assertEqual("Caf\u00e9\u240c", ET.fromstring(repaired).findtext("./Fields/Field/Value"))

    def test_unpaired_surrogate_in_text_gets_a_label(self):
        xml = "<Root><Fields><Field><Name>Page</Name><Value>\ud800</Value></Field></Fields></Root>"
        repaired, _, _, replacements = REPAIR.repair_xml_fields(xml, ["Page"])
        self.assertEqual({0xD800: 1}, replacements)
        self.assertEqual("[U+D800]", ET.fromstring(repaired).findtext("./Fields/Field/Value"))

    def test_invalid_character_reference_is_not_silently_modified(self):
        malformed = b"<Root><Fields><Field><Name>Page</Name><Value>&#12;</Value></Field></Fields></Root>"
        self.connection.execute("UPDATE CitationTable SET Fields = ?", (malformed,))
        self.connection.commit()
        with self.assertRaises(ET.ParseError):
            with self.connection:
                self.run_repair()
        self.assertEqual(malformed, self.connection.execute("SELECT Fields FROM CitationTable").fetchone()[0])

    def test_free_form_text_citation_repairs_form_feed_and_missing_page(self):
        self.connection.execute("INSERT INTO SourceTable VALUES (2, 'Free form', 0, NULL)")
        xml = ("<Root><Fields><Field><Name>Other</Name><Value>First\x0cSecond</Value>"
               "</Field></Fields></Root>")
        self.connection.execute("INSERT INTO CitationTable VALUES (2, 2, ?)", (xml,))
        report = self.run_repair()
        self.assertIn("CitationID 2 invalid XML characters replaced: U+000C -> \u240c (1)", report)
        self.assertIn("CitationID 2 missing fields: Page", report)
        repaired = self.connection.execute(
            "SELECT Fields FROM CitationTable WHERE CitationID = 2").fetchone()[0]
        fields = ET.fromstring(repaired).findall("./Fields/Field")
        self.assertEqual("First\u240cSecond", fields[0].findtext("Value"))
        self.assertEqual("Page", fields[1].findtext("Name"))

    def test_form_feed_does_not_hide_other_malformed_xml(self):
        malformed = b"<Root><Fields>\x0c<broken"
        self.connection.execute("UPDATE CitationTable SET Fields = ?", (malformed,))
        self.connection.commit()
        with self.assertRaises(ET.ParseError):
            with self.connection:
                self.run_repair()
        self.assertEqual(malformed, self.connection.execute("SELECT Fields FROM CitationTable").fetchone()[0])
        self.assertIsNone(self.fields("SourceTable")[1].find("Value"))

    def test_invalid_xml_rolls_back_changes(self):
        self.connection.execute("UPDATE CitationTable SET Fields = '<broken'")
        self.connection.commit()
        with self.assertRaises(ET.ParseError):
            with self.connection:
                self.run_repair()
        self.assertIsNone(self.fields("SourceTable")[1].find("Value"))

    def test_invalid_xml_is_reported_with_record_and_template_context(self):
        config = configparser.ConfigParser(interpolation=None)
        config.read_dict({"REPAIR_FIELDS": {"MAKE_CHANGES": "off"}})
        for table, column, identifier, raw_xml, expected_kind in (
            ("SourceTemplateTable", "FieldDefs", "TemplateID", b"<broken-template", "source template FieldDefs"),
            ("SourceTable", "Fields", "SourceID", "<broken-source", "source Fields"),
            ("CitationTable", "Fields", "CitationID", b"<broken-\xff", "citation Fields"),
        ):
            with self.subTest(table=table):
                old_xml = self.connection.execute(
                    f"SELECT {column} FROM {table} WHERE {identifier} = 1").fetchone()[0]
                self.connection.execute(
                    f"UPDATE {table} SET {column} = ? WHERE {identifier} = 1", (raw_xml,))
                report = io.StringIO()
                try:
                    with self.assertRaises(ET.ParseError):
                        REPAIR.run_repair_fields(config, self.connection, report)
                    output = report.getvalue()
                    self.assertIn("Source template: Template (TemplateID 1)", output)
                    self.assertIn("Source: Selected (SourceID 1)", output)
                    self.assertIn(f"XML: {expected_kind}", output)
                    self.assertIn("Raw XML:", output)
                    self.assertIn(
                        raw_xml.decode("utf-8", errors="backslashreplace")
                        if isinstance(raw_xml, bytes) else raw_xml, output)
                    if table == "CitationTable":
                        self.assertIn("CitationID: 1", output)
                    self.assertIn("no database changes will be committed", output)
                finally:
                    self.connection.execute(
                        f"UPDATE {table} SET {column} = ? WHERE {identifier} = 1", (old_xml,))

    def test_invalid_make_changes_is_rejected(self):
        with self.assertRaises(REPAIR.RMc.RM_Py_Exception):
            self.run_repair(changes="invalid")

    def test_launcher_reads_config_and_commits_or_rolls_back(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            database = directory / "test.rmtree"
            config = directory / "config.ini"
            report = directory / "report.txt"
            self.connection.execute(
                "UPDATE CitationTable SET Fields = ?",
                (b"<Root><Fields><Field><Name>Page</Name><Value>1\x0c2</Value>"
                 b"</Field></Fields></Root>",))
            self.connection.commit()
            with closing(sqlite3.connect(database)) as target:
                self.connection.backup(target)
                target.create_collation("RMNOCASE", lambda a, b: (a > b) - (a < b))
                target.execute("CREATE INDEX idxSourceName ON SourceTable (Name COLLATE RMNOCASE)")
                target.execute("ALTER TABLE CitationTable ADD COLUMN CitationName TEXT COLLATE RMNOCASE")
                target.execute("CREATE INDEX idxCitationName ON CitationTable (CitationName)")
                target.commit()
            config.write_text(
                f"[FILE_PATHS]\nDB_PATH = {database}\nREPORT_FILE_PATH = {report}\n"
                f"REPORT_FILE_DISPLAY_APP =\n"
                "[REPAIR_FIELDS]\nMAKE_CHANGES = on\n",
                encoding="utf-8",
            )

            def launch():
                return subprocess.run(
                    [sys.executable, str(SCRIPT_PATH), str(config)],
                    capture_output=True, text=True, timeout=30, check=True,
                )

            launch()
            output = report.read_text(encoding="utf-8")
            self.assertIn("Sources updated: 1", output)
            self.assertIn("CitationID 1 invalid XML characters replaced: U+000C -> \u240c (1)", output)
            with closing(sqlite3.connect(database)) as target:
                source_xml = target.execute("SELECT Fields FROM SourceTable").fetchone()[0]
                self.assertIsNotNone(ET.fromstring(source_xml).find("./Fields/Field[2]/Value"))
                citation_xml = target.execute("SELECT Fields FROM CitationTable").fetchone()[0]
                self.assertEqual("1\u240c2", ET.fromstring(citation_xml).findtext("./Fields/Field/Value"))
                target.execute("UPDATE SourceTable SET Fields = NULL")
                target.execute("UPDATE CitationTable SET Fields = '<broken'")
                target.commit()

            launch()
            output = report.read_text(encoding="utf-8")
            self.assertIn("ParseError", output)
            self.assertIn("Source template: Template (TemplateID 1)", output)
            self.assertIn("Source: Selected (SourceID 1)", output)
            self.assertIn("CitationID: 1", output)
            self.assertIn("Raw XML:\n<broken", output)
            with closing(sqlite3.connect(database)) as target:
                self.assertIsNone(target.execute("SELECT Fields FROM SourceTable").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
