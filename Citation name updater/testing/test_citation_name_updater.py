import configparser
import importlib.util
import io
import sqlite3
import unittest
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parents[1] / 'CitationNameUpdater.py'
SPEC = importlib.util.spec_from_file_location('citation_name_updater', SCRIPT_PATH)
UPDATER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATER)


class DefaultCitationNameTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(':memory:')
        self.addCleanup(self.connection.close)
        self.connection.create_collation('RMNOCASE', lambda a, b: (a > b) - (a < b))
        self.connection.executescript('''
            CREATE TABLE SourceTemplateTable (
                TemplateID INTEGER PRIMARY KEY, Name TEXT, FieldDefs BLOB
            );
            CREATE TABLE SourceTable (
                SourceID INTEGER PRIMARY KEY, Name TEXT, TemplateID INTEGER
            );
            CREATE TABLE CitationTable (
                CitationID INTEGER PRIMARY KEY, SourceID INTEGER,
                CitationName TEXT, Fields BLOB
            );
        ''')
        definitions = b'''<Root><Fields>
            <Field><FieldName>Title</FieldName><Type>Text</Type>
                <CitationField>False</CitationField></Field>
            <Field><FieldName>Person</FieldName><Type>Name</Type>
                <CitationField>True</CitationField></Field>
            <Field><FieldName>Date</FieldName><Type>Date</Type>
                <CitationField>True</CitationField></Field>
            <Field><FieldName>Page</FieldName><Type>Text</Type>
                <CitationField>True</CitationField></Field>
            <Field><FieldName>Missing</FieldName><Type>Place</Type>
                <CitationField>True</CitationField></Field>
        </Fields></Root>'''
        fields = b'''<Root><Fields>
            <Field><Name>Person</Name><Value>John Doe</Value></Field>
            <Field><Name>Date</Name><Value>1900</Value></Field>
            <Field><Name>Page</Name><Value>42</Value></Field>
        </Fields></Root>'''
        self.connection.execute(
            'INSERT INTO SourceTemplateTable VALUES (?, ?, ?)',
            (1, 'Template', definitions))
        self.connection.execute('INSERT INTO SourceTable VALUES (1, ?, 1)', ('Source',))
        self.connection.execute(
            'INSERT INTO CitationTable VALUES (1, 1, ?, ?)', ('Old name', fields))

    def run_updater(self, make_changes, options=None, filters=None, report=None):
        config = configparser.ConfigParser(interpolation=None)
        config.read_dict({
            'FILTER': {'USE_REGEXP': 'off'},
            'CITATION_NAME_UPDATER': {
                'MAKE_CHANGES': make_changes,
                'ALWAYS_USE_DEFAULT_TEMPLATE': 'on',
                'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off',
                'CUSTOM_TEMPLATE': '',
            },
        })
        if options:
            config['CITATION_NAME_UPDATER'].update(options)
        if filters:
            config['FILTER'].update(filters)
        if report is None:
            report = io.StringIO()
        UPDATER.run_update_citation_name(config, self.connection, report)
        return report.getvalue()

    def add_source_and_citation(self, source_id, template_id, citation_id):
        self.connection.execute(
            'INSERT INTO SourceTable VALUES (?, ?, ?)',
            (source_id, f'Source {source_id}', template_id))
        self.connection.execute(
            'INSERT INTO CitationTable '
            'SELECT ?, ?, ?, Fields FROM CitationTable WHERE CitationID = 1',
            (citation_id, source_id, f'Old name {citation_id}'))

    def test_preview_includes_all_citation_fields_in_template_order(self):
        report = self.run_updater('off')
        self.assertIn("'John Doe; 1900; 42; [Missing]'", report)
        self.assertEqual(
            'Old name',
            self.connection.execute('SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_update_writes_all_citation_fields(self):
        self.run_updater('on')
        self.assertEqual(
            'John Doe; 1900; 42; [Missing]',
            self.connection.execute('SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_quoted_boolean_and_filter_values(self):
        report = self.run_updater('"on"', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': "'off'",
            'TEMPLATE_FROM_SOURCE_TEMPLATE': '"off"',
            'CUSTOM_TEMPLATE': '"[Person]"',
        }, {'USE_REGEXP': "'off'", 'SOURCE_TEMPLATE': '"Template"',
            'SOURCE_NAME': "'Source'", 'CITATION_NAME': '"Old name"'})
        self.assertIn('update database\n', report)
        self.assertEqual('John Doe', self.connection.execute(
            'SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_invalid_boolean_values_report_error_without_changes(self):
        for section, option in (
            ('FILTER', 'USE_REGEXP'),
            ('CITATION_NAME_UPDATER', 'MAKE_CHANGES'),
            ('CITATION_NAME_UPDATER', 'ALWAYS_USE_DEFAULT_TEMPLATE'),
            ('CITATION_NAME_UPDATER', 'TEMPLATE_FROM_SOURCE_TEMPLATE'),
        ):
            for value in ('invalid', '"invalid"', '""'):
                with self.subTest(option=option, value=value):
                    options = {'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
                               'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off',
                               'CUSTOM_TEMPLATE': '[Person]'}
                    filters = {}
                    make_changes = 'on'
                    if section == 'FILTER':
                        filters[option] = value
                    elif option == 'MAKE_CHANGES':
                        make_changes = value
                    else:
                        options[option] = value
                    with self.assertRaisesRegex(
                            UPDATER.RMc.RM_Py_Exception,
                            rf'\[{section}\] {option} must be a boolean'):
                        self.run_updater(make_changes, options, filters)
                    self.assertEqual('Old name', self.connection.execute(
                        'SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_operating_mode_reports_selected_template(self):
        self.connection.execute(
            'ALTER TABLE SourceTemplateTable ADD COLUMN CitationName TEXT')
        cases = (
            ({'ALWAYS_USE_DEFAULT_TEMPLATE': 'on',
              'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on', 'CUSTOM_TEMPLATE': '[ignored]'},
             "default template for each citation's source template"),
            ({'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
              'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on', 'CUSTOM_TEMPLATE': '[ignored]'},
             'citation name template from each source template '
             '(default if the template is blank)'),
            ({'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
              'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off', 'CUSTOM_TEMPLATE': '[Person]'},
             "CUSTOM_TEMPLATE '[Person]'"),
        )
        for make_changes, mode in (('off', 'preview only'), ('on', 'update database')):
            for options, description in cases:
                with self.subTest(make_changes=make_changes, options=options):
                    report = self.run_updater(make_changes, options)
                    self.assertIn(
                        f'+=+=+=+= Operating Mode\n{mode}\nTemplate: {description}\n',
                        report)

    def test_date_field_formats_in_custom_template(self):
        self.connection.execute(
            'UPDATE CitationTable SET Fields = ? WHERE CitationID = 1',
            (b'<Root><Fields><Field><Name>Date</Name><Value>22 March 1997</Value>'
             b'</Field></Fields></Root>',))
        self.run_updater('on', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '[Date:Short] | [Date:ISO] | [Date:Year]',
        })
        self.assertEqual(
            '22 Mar 1997 | 1997-03-22 | 1997',
            self.connection.execute('SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_quarter_date_field_formats_in_custom_template(self):
        self.connection.execute(
            'UPDATE CitationTable SET Fields = ? WHERE CitationID = 1',
            (b'<Root><Fields><Field><Name>Date</Name><Value>March Quarter 1974</Value>'
             b'</Field></Fields></Root>',))
        self.run_updater('on', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '[Date:ISO]',
        })
        self.assertEqual(
            '1974-03',
            self.connection.execute('SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_custom_template_rejects_multiple_templates_before_any_update(self):
        self.connection.execute(
            'INSERT INTO SourceTemplateTable '
            'SELECT 2, ?, FieldDefs FROM SourceTemplateTable WHERE TemplateID = 1',
            ('Template',))
        self.add_source_and_citation(2, 2, 2)
        options = {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '[Person]',
        }
        for mode in ('off', 'on'):
            with self.subTest(make_changes=mode):
                with self.assertRaisesRegex(
                        UPDATER.RMc.RM_Py_Exception, 'same source template'):
                    self.run_updater(mode, options)
                self.assertEqual(
                    [('Old name',), ('Old name 2',)],
                    self.connection.execute(
                        'SELECT CitationName FROM CitationTable ORDER BY CitationID'
                    ).fetchall())

    def test_custom_template_accepts_multiple_sources_with_same_template(self):
        self.add_source_and_citation(2, 1, 2)
        self.run_updater('on', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '[Person]',
        })
        self.assertEqual(
            [('John Doe',), ('John Doe',)],
            self.connection.execute(
                'SELECT CitationName FROM CitationTable ORDER BY CitationID'
            ).fetchall())

    def test_template_validation_only_considers_filtered_citations(self):
        self.connection.execute(
            'INSERT INTO SourceTemplateTable '
            'SELECT 2, ?, FieldDefs FROM SourceTemplateTable WHERE TemplateID = 1',
            ('Other template',))
        self.add_source_and_citation(2, 2, 2)
        self.run_updater('on', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '[Person]',
        }, {'SOURCE_NAME': 'Source'})
        self.assertEqual(
            [('John Doe',), ('Old name 2',)],
            self.connection.execute(
                'SELECT CitationName FROM CitationTable ORDER BY CitationID'
            ).fetchall())

    def test_custom_template_allows_empty_intersection(self):
        self.connection.execute(
            'INSERT INTO SourceTemplateTable '
            'SELECT 2, ?, FieldDefs FROM SourceTemplateTable WHERE TemplateID = 1',
            ('Other template',))
        self.add_source_and_citation(2, 2, 2)
        report = self.run_updater('on', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '[Person]',
        }, {'SOURCE_TEMPLATE': 'Template', 'SOURCE_NAME': 'Source 2'})
        self.assertIn('Selected citations: 0', report)
        self.assertIn('No source templates selected.', report)
        self.assertEqual(
            [('Old name',), ('Old name 2',)],
            self.connection.execute(
                'SELECT CitationName FROM CitationTable ORDER BY CitationID'
            ).fetchall())

    def test_default_and_source_templates_allow_multiple_templates(self):
        self.connection.execute(
            'ALTER TABLE SourceTemplateTable ADD COLUMN CitationName TEXT')
        self.connection.execute(
            "UPDATE SourceTemplateTable SET CitationName = '[Person]'")
        self.connection.execute(
            'INSERT INTO SourceTemplateTable '
            'SELECT 2, ?, FieldDefs, CitationName FROM SourceTemplateTable WHERE TemplateID = 1',
            ('Other template',))
        self.add_source_and_citation(2, 2, 2)
        self.assertIn('Selected citations: 2', self.run_updater('off'))
        self.assertIn('Selected citations: 2', self.run_updater('off', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on',
            'CUSTOM_TEMPLATE': 'ignored',
        }))

    def test_report_lists_each_selected_default_template_once_in_all_modes(self):
        self.connection.execute(
            'ALTER TABLE SourceTemplateTable ADD COLUMN CitationName TEXT')
        self.connection.execute(
            "UPDATE SourceTemplateTable SET CitationName = '[Person]'")
        self.connection.execute(
            'INSERT INTO SourceTemplateTable VALUES (?, ?, ?, ?)',
            (2, 'Other template', b'''<Root><Fields>
                <Field><FieldName>Location</FieldName><Type>Place</Type>
                    <CitationField>True</CitationField></Field>
                <Field><FieldName>Title</FieldName><Type>Text</Type>
                    <CitationField>False</CitationField></Field>
            </Fields></Root>''', '[Location]'))
        self.add_source_and_citation(2, 1, 2)
        self.add_source_and_citation(3, 2, 3)
        options_list = [
            {},
            {'ALWAYS_USE_DEFAULT_TEMPLATE': 'off', 'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on',
             'CUSTOM_TEMPLATE': ''},
            {'ALWAYS_USE_DEFAULT_TEMPLATE': 'off', 'TEMPLATE_FROM_SOURCE_TEMPLATE': 'off',
             'CUSTOM_TEMPLATE': '[Person]'},
        ]
        for options in options_list:
            with self.subTest(options=options):
                report = io.StringIO()
                if options.get('TEMPLATE_FROM_SOURCE_TEMPLATE') == 'off':
                    with self.assertRaises(UPDATER.RMc.RM_Py_Exception):
                        self.run_updater('off', options, report=report)
                    text = report.getvalue()
                else:
                    text = self.run_updater('off', options, report=report)
                self.assertEqual(1, text.count('Source template 1: Template\n'))
                self.assertEqual(1, text.count('Source template 2: Other template\n'))
                self.assertIn('[Person]; [Date]; [Page]; [Missing]\n', text)
                self.assertIn('Source template 2: Other template\nDefault template: [Location]\n', text)

        text = self.run_updater('off', filters={'SOURCE_NAME': 'Source'})
        self.assertIn('Source template 1: Template\n', text)
        self.assertNotIn('Source template 2: Other template\n', text)

    def test_custom_template_uses_processor_and_reports_only_substituted_missing_fields(self):
        self.connection.execute(
            "UPDATE CitationTable SET Fields = ? WHERE CitationID = 1",
            (b'''<Root><Fields>
                <Field><Name>Person</Name><Value>John Doe</Value></Field>
                <Field><Name>Page</Name><Value/></Field>
            </Fields></Root>''',))
        options = {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '[person:upper] <[Page]|fallback> '
                               '[Missing:upper] [Unknown:lower] /[literal/] '
                               '<?[Page]|[Date]|no date>',
        }
        report = self.run_updater('on', options)
        self.assertEqual(
            'JOHN DOE fallback [Missing] [Unknown:lower] [literal] no date',
            self.connection.execute('SELECT CitationName FROM CitationTable').fetchone()[0])
        summary = report.split('UNRESOLVED DATA FIELDS')[1]
        self.assertIn('[Missing] in 1 citation(s): 1', summary)
        self.assertIn('[Unknown] in 1 citation(s): 1', summary)
        self.assertNotIn('[Page]', summary)
        self.assertNotIn('[Date]', summary)
        self.assertNotIn('[literal]', summary)

    def test_source_template_uses_processor(self):
        self.connection.execute(
            'ALTER TABLE SourceTemplateTable ADD COLUMN CitationName TEXT')
        self.connection.execute(
            "UPDATE SourceTemplateTable SET CitationName = '[Person:upper]'")
        report = self.run_updater('off', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on',
        })
        self.assertIn("'JOHN DOE'", report)
        self.assertIn('No unresolved data fields found.', report)

    def test_blank_source_template_summary_is_limited_to_selected_source_templates(self):
        self.connection.execute(
            'ALTER TABLE SourceTemplateTable ADD COLUMN CitationName TEXT')
        self.connection.execute(
            "UPDATE SourceTemplateTable SET CitationName = '' WHERE TemplateID = 1")
        for template_id, name, citation_name in (
            (2, 'Null template', None),
            (3, 'Whitespace template', '   '),
            (4, 'Nonblank template', '[Person]'),
            (5, 'Unselected template', ''),
        ):
            self.connection.execute(
                'INSERT INTO SourceTemplateTable '
                'SELECT ?, ?, FieldDefs, ? FROM SourceTemplateTable WHERE TemplateID = 1',
                (template_id, name, citation_name))
            if template_id != 5:
                self.add_source_and_citation(template_id, template_id, template_id)
        self.add_source_and_citation(6, 1, 6)
        self.add_source_and_citation(7, 0, 7)
        options = {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on',
        }
        report = self.run_updater('off', options)
        self.assertIn("'John Doe; 1900; 42; [Missing]'", report)
        heading = 'Source templates with blank citation name templates:'
        summary = report.split(heading)[1].split('+=+=+=+= Citation name changes listing')[0]
        self.assertIn('  1: Template\n', summary)
        self.assertIn('  2: Null template\n', summary)
        self.assertIn('  3: Whitespace template\n', summary)
        self.assertEqual(1, summary.count('  1: Template\n'))
        self.assertNotIn('Nonblank template', summary)
        self.assertNotIn('Unselected template', summary)
        self.assertNotIn('FREE-FORM', summary)
        self.assertNotIn('Default template used because', report)

        filtered = self.run_updater('off', options, {'SOURCE_NAME': 'Source 2'})
        summary = filtered.split(heading)[1].split('+=+=+=+= Citation name changes listing')[0]
        self.assertIn('  2: Null template\n', summary)
        self.assertNotIn('  1: Template\n', summary)
        self.assertNotIn('  3: Whitespace template\n', summary)
        self.assertNotIn(heading, self.run_updater('off'))
        self.assertNotIn(heading, self.run_updater('off', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off', 'CUSTOM_TEMPLATE': '[Person]'},
            {'SOURCE_NAME': 'Source'}))

    def test_source_template_mode_does_not_read_custom_template(self):
        self.connection.execute(
            'ALTER TABLE SourceTemplateTable ADD COLUMN CitationName TEXT')
        self.connection.execute(
            "UPDATE SourceTemplateTable SET CitationName = '[Person:upper]'")
        for custom_value in (None, '%'):
            with self.subTest(custom_value=custom_value):
                config = configparser.ConfigParser()
                config.read_dict({
                    'FILTER': {'USE_REGEXP': 'off'},
                    'CITATION_NAME_UPDATER': {
                        'MAKE_CHANGES': 'off',
                        'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
                        'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on',
                    },
                })
                if custom_value is not None:
                    config.read_string(f'[CITATION_NAME_UPDATER]\nCUSTOM_TEMPLATE = {custom_value}')
                report = io.StringIO()
                UPDATER.run_update_citation_name(config, self.connection, report)
                self.assertIn("'JOHN DOE'", report.getvalue())

    def test_default_template_mode_ignores_custom_and_source_settings(self):
        for ignored_settings in ('', 'TEMPLATE_FROM_SOURCE_TEMPLATE = invalid\nCUSTOM_TEMPLATE = %'):
            with self.subTest(ignored_settings=ignored_settings):
                config = configparser.ConfigParser()
                config.read_string(
                    '[FILTER]\nUSE_REGEXP = off\n'
                    '[CITATION_NAME_UPDATER]\nMAKE_CHANGES = off\n'
                    'ALWAYS_USE_DEFAULT_TEMPLATE = on\n' + ignored_settings)
                report = io.StringIO()
                UPDATER.run_update_citation_name(config, self.connection, report)
                self.assertIn("'John Doe; 1900; 42; [Missing]'", report.getvalue())

    def test_custom_template_is_required_in_custom_mode(self):
        for custom_setting in ('', 'CUSTOM_TEMPLATE =', 'CUSTOM_TEMPLATE =   ',
                               'CUSTOM_TEMPLATE', 'CUSTOM_TEMPLATE = ""',
                               "CUSTOM_TEMPLATE = '   '"):
            for mode in ('off', 'on'):
                with self.subTest(custom_setting=custom_setting, mode=mode):
                    config = configparser.ConfigParser(allow_no_value=True)
                    config.read_string(
                        '[FILTER]\nUSE_REGEXP = off\n'
                        f'[CITATION_NAME_UPDATER]\nMAKE_CHANGES = {mode}\n'
                        'ALWAYS_USE_DEFAULT_TEMPLATE = off\n'
                        'TEMPLATE_FROM_SOURCE_TEMPLATE = off\n' + custom_setting)
                    with self.assertRaisesRegex(
                            UPDATER.RMc.RM_Py_Exception, 'CUSTOM_TEMPLATE must be specified'):
                        UPDATER.run_update_citation_name(config, self.connection, io.StringIO())
                    self.assertEqual('Old name', self.connection.execute(
                        'SELECT CitationName FROM CitationTable').fetchone()[0])

        self.connection.execute('DELETE FROM CitationTable')
        with self.assertRaisesRegex(UPDATER.RMc.RM_Py_Exception, 'CUSTOM_TEMPLATE'):
            self.run_updater('off', {
                'ALWAYS_USE_DEFAULT_TEMPLATE': 'off', 'CUSTOM_TEMPLATE': ''})

    def test_custom_template_supports_surrounding_quotes(self):
        cases = (
            ('[Person]', '[Person]', 'John Doe'),
            ('"[Person]"', '[Person]', 'John Doe'),
            ("'[Person]'", '[Person]', 'John Doe'),
            ('" [Person] "', ' [Person] ', ' John Doe '),
            ("'\"[Person]\"'", '"[Person]"', '"John Doe"'),
            ('[Person] "quoted"', '[Person] "quoted"', 'John Doe "quoted"'),
            (' [Person] ', ' [Person] ', ' John Doe '),
        )
        for configured, template, expected in cases:
            with self.subTest(configured=configured):
                self.connection.execute(
                    "UPDATE CitationTable SET CitationName = 'Old name'")
                report = self.run_updater('on', {
                    'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
                    'CUSTOM_TEMPLATE': configured,
                })
                self.assertIn(f'Template: CUSTOM_TEMPLATE {template!r}\n', report)
                self.assertEqual(expected, self.connection.execute(
                    'SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_multiline_custom_template_supports_quoted_lines(self):
        cases = (
            ('[Person]\n    [Page]', '[Person]\n[Page]', 'John Doe\n42'),
            ('"[Person]\n    [Page]"', '[Person]\n[Page]', 'John Doe\n42'),
            ('"[Person]"\n    "[Page]"', '[Person]\n[Page]', 'John Doe\n42'),
            ('"[Person]"\n    [Page]', '[Person]\n[Page]', 'John Doe\n42'),
            ('[Person]\n    "[Page]"', '[Person]\n[Page]', 'John Doe\n42'),
            ("'[Person]'\n    \"[Page]\"", '[Person]\n[Page]', 'John Doe\n42'),
            ('" [Person] "\n    " [Page] "', ' [Person] \n [Page] ', ' John Doe \n 42 '),
            ("'\"[Person]\"'\n    \"[Page]\"", '"[Person]"\n[Page]', '"John Doe"\n42'),
        )
        for configured, template, expected in cases:
            with self.subTest(configured=configured):
                config = configparser.ConfigParser(interpolation=None)
                config.read_string(
                    '[FILTER]\nUSE_REGEXP = off\n'
                    '[CITATION_NAME_UPDATER]\nMAKE_CHANGES = on\n'
                    'ALWAYS_USE_DEFAULT_TEMPLATE = off\n'
                    'TEMPLATE_FROM_SOURCE_TEMPLATE = off\n'
                    f'CUSTOM_TEMPLATE = {configured}\n')
                self.connection.execute(
                    "UPDATE CitationTable SET CitationName = 'Old name'")
                report = io.StringIO()
                UPDATER.run_update_citation_name(config, self.connection, report)
                self.assertIn(f'Template: CUSTOM_TEMPLATE {template!r}\n',
                              report.getvalue())
                self.assertEqual(expected, self.connection.execute(
                    'SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_multiline_filter_supports_partially_quoted_lines(self):
        self.connection.execute("UPDATE SourceTable SET Name = ?", ('Source\nPart',))
        config = configparser.ConfigParser(interpolation=None)
        config.read_string(
            '[FILTER]\nUSE_REGEXP = off\nSOURCE_NAME = "Source"\n    Part\n'
            '[CITATION_NAME_UPDATER]\nMAKE_CHANGES = on\n'
            'ALWAYS_USE_DEFAULT_TEMPLATE = off\nTEMPLATE_FROM_SOURCE_TEMPLATE = off\n'
            'CUSTOM_TEMPLATE = [Person]\n')
        UPDATER.run_update_citation_name(config, self.connection, io.StringIO())
        self.assertEqual('John Doe', self.connection.execute(
            'SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_blank_field_result_is_preserved_in_both_template_modes(self):
        self.connection.execute(
            "UPDATE CitationTable SET Fields = ? WHERE CitationID = 1",
            (b'''<Root><Fields>
                <Field><Name>Person</Name><Value>John Doe</Value></Field>
                <Field><Name>Page</Name><Value/></Field>
            </Fields></Root>''',))
        self.connection.execute(
            'ALTER TABLE SourceTemplateTable ADD COLUMN CitationName TEXT')
        self.connection.execute(
            "UPDATE SourceTemplateTable SET CitationName = '[Page]'")
        for options in (
            {'ALWAYS_USE_DEFAULT_TEMPLATE': 'off', 'CUSTOM_TEMPLATE': '[Page]'},
            {'ALWAYS_USE_DEFAULT_TEMPLATE': 'off', 'CUSTOM_TEMPLATE': '<[Page]>'},
            {'ALWAYS_USE_DEFAULT_TEMPLATE': 'off', 'TEMPLATE_FROM_SOURCE_TEMPLATE': 'on'},
        ):
            with self.subTest(options=options):
                self.connection.execute(
                    "UPDATE CitationTable SET CitationName = 'Old name' WHERE CitationID = 1")
                report = self.run_updater('off', options)
                self.assertIn("  'Old name'\n  ''\n", report)
                self.assertEqual('Old name', self.connection.execute(
                    'SELECT CitationName FROM CitationTable').fetchone()[0])
                self.assertNotIn('Source templates with blank citation name templates:', report)
                self.assertIn('No unresolved data fields found.', report)
                self.run_updater('on', options)
                self.assertEqual('', self.connection.execute(
                    'SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_blank_default_result_is_preserved(self):
        self.connection.execute(
            "UPDATE SourceTemplateTable SET FieldDefs = ? WHERE TemplateID = 1",
            (b'''<Root><Fields><Field><FieldName>Page</FieldName><Type>Text</Type>
                <CitationField>True</CitationField></Field></Fields></Root>''',))
        self.add_source_and_citation(2, 1, 2)
        self.connection.execute(
            "UPDATE CitationTable SET Fields = ? WHERE CitationID = 2",
            (b'<Root><Fields><Field><Name>Page</Name><Value/></Field></Fields></Root>',))
        report = self.run_updater('off')
        self.assertIn("  'Old name 2'\n  ''\n", report)
        self.assertEqual(
            [('Old name',), ('Old name 2',)],
            self.connection.execute(
                'SELECT CitationName FROM CitationTable ORDER BY CitationID').fetchall())
        self.run_updater('on')
        self.assertEqual(
            [('42',), ('',)],
            self.connection.execute(
                'SELECT CitationName FROM CitationTable ORDER BY CitationID').fetchall())

    def test_nonblank_fieldless_template_may_produce_blank(self):
        report = self.run_updater('on', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': '< >',
        })
        self.assertIn("  ' '\n", report)
        self.assertEqual(
            ' ', self.connection.execute('SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_blank_result_with_empty_schema_is_preserved(self):
        self.connection.execute(
            "UPDATE SourceTemplateTable SET FieldDefs = '<Root><Fields/></Root>'")
        for options in ({}, {'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
                             'CUSTOM_TEMPLATE': '<[Unknown]>'}):
            with self.subTest(options=options):
                self.connection.execute("UPDATE CitationTable SET CitationName = 'Old name'")
                report = self.run_updater('on', options)
                self.assertIn("  'Old name'\n  ''\n", report)
                self.assertEqual('', self.connection.execute(
                    'SELECT CitationName FROM CitationTable').fetchone()[0])

    def test_empty_field_schema_still_processes_literal_and_unknown_fields(self):
        self.connection.execute(
            "UPDATE SourceTemplateTable SET FieldDefs = '<Root><Fields/></Root>'")
        report = self.run_updater('on', {
            'ALWAYS_USE_DEFAULT_TEMPLATE': 'off',
            'CUSTOM_TEMPLATE': 'literal [Unknown]',
        })
        self.assertEqual(
            'literal [Unknown]',
            self.connection.execute('SELECT CitationName FROM CitationTable').fetchone()[0])
        self.assertIn('[Unknown]', report.split('UNRESOLVED DATA FIELDS')[1])


if __name__ == '__main__':
    unittest.main()
