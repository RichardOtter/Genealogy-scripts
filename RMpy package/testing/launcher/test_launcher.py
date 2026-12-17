import configparser
import datetime as datetime_module
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import RMpy.launcher as launcher


class BooleanOptionTests(unittest.TestCase):
    def test_quoted_and_unquoted_boolean_values(self):
        config = configparser.ConfigParser(interpolation=None)
        config['OPTIONS'] = {}
        for value, expected in (
            ('on', True), ("'YES'", True), ('"true"', True), ('1', True),
            ('off', False), ('"NO"', False), ("'false'", False), ('0', False),
        ):
            with self.subTest(value=value):
                config['OPTIONS']['FLAG'] = value
                self.assertIs(expected, launcher.RMc.get_bool_option(
                    config, 'OPTIONS', 'FLAG'))
        self.assertTrue(launcher.RMc.get_bool_option(
            config, 'OPTIONS', 'MISSING', default=True))

    def test_missing_option_returns_default_without_raising_keyerror(self):
        config = configparser.ConfigParser(interpolation=None)
        config['FILE_PATHS'] = {}
        exceptions = []

        def trace(frame, event, arg):
            if (event == 'exception' and frame.f_code is launcher.RMc.get_bool_option.__code__
                    and arg[0] is KeyError):
                exceptions.append(arg[1])
            return trace

        previous_trace = sys.gettrace()
        try:
            sys.settrace(trace)
            self.assertFalse(launcher.RMc.get_bool_option(
                config, 'FILE_PATHS', 'REPORT_FILENAME_TIMESTAMP'))
            self.assertTrue(launcher.RMc.get_bool_option(
                config, 'MISSING_SECTION', 'FLAG', default=True))
        finally:
            sys.settrace(previous_trace)
        self.assertEqual([], exceptions)


class ReportFileTimeTests(unittest.TestCase):
    def test_report_path_and_viewer_follow_timestamp_option(self):
        for value, name, expected_name in (
            (None, 'report.txt', 'report.txt'),
            ('off', 'report.txt', 'report.txt'),
            ('"on"', 'report.txt', 'report_2026-12-10_080719.txt'),
            ('on', 'report', 'report_2026-12-10_080719'),
            ('on', 'report.data.txt', 'report.data_2026-12-10_080719.txt'),
        ):
            with self.subTest(value=value, name=name), tempfile.TemporaryDirectory() as temp_dir:
                directory = Path(temp_dir)
                report_path = directory / name
                report_path.write_text('old report', encoding='utf-8')
                expected_path = directory / expected_name
                app = directory / 'notepad.exe'
                app.touch()
                database = directory / 'database.sqlite'
                sqlite3.connect(database).close()
                config = configparser.ConfigParser(interpolation=None)
                config['FILE_PATHS'] = {
                    'DB_PATH': str(database),
                    'REPORT_FILE_PATH': f'"{report_path}"',
                    'REPORT_FILE_DISPLAY_APP': str(app),
                }
                if value is not None:
                    config['FILE_PATHS']['REPORT_FILENAME_TIMESTAMP'] = value
                config_path = directory / 'config.ini'
                with config_path.open('w', encoding='utf-8') as config_file:
                    config.write(config_file)
                utility_info = {
                    'script_path': directory,
                    'config_file_name': str(config_path),
                    'utility_name': 'Test',
                    'utility_version': '1',
                    'run_features_function': lambda config, db, report: report.write('new report'),
                    'allow_db_changes': False,
                    'RMNOCASE_required': False,
                    'RMNOCASE_optional': False,
                    'RegExp_required': False,
                    'RegExp_optional': False,
                }
                original_directory = os.getcwd()
                try:
                    with patch.object(sys, 'argv', ['test']), \
                            patch.object(launcher.subprocess, 'Popen') as popen, \
                            patch.object(launcher.RMc, 'time_stamp_now',
                                         return_value='2026-12-10_080719') as timestamp:
                        self.assertEqual(0, launcher.launcher(utility_info))
                    self.assertIn('new report', expected_path.read_text(encoding='utf-8'))
                    popen.assert_called_once_with([app, str(expected_path)])
                    if value and 'on' in value:
                        self.assertEqual('old report', report_path.read_text(encoding='utf-8'))
                        timestamp.assert_any_call('file')
                    else:
                        self.assertNotIn(unittest.mock.call('file'), timestamp.call_args_list)
                finally:
                    os.chdir(original_directory)

    def test_invalid_option_reports_error_before_creating_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            report_path = directory / 'report.txt'
            config_path = directory / 'config.ini'
            config_path.write_text(
                f'[FILE_PATHS]\nREPORT_FILE_PATH = {report_path}\n'
                'REPORT_FILENAME_TIMESTAMP = sometimes\n', encoding='utf-8')
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test']), \
                        patch.object(launcher.RMc, 'pause_with_message') as pause:
                    result = launcher.launcher({
                        'script_path': directory,
                        'config_file_name': str(config_path),
                    })
                self.assertEqual(1, result)
                self.assertIn('REPORT_FILENAME_TIMESTAMP', str(pause.call_args.args[0]))
                self.assertFalse(report_path.exists())
            finally:
                os.chdir(original_directory)


class UnquotedValueTests(unittest.TestCase):
    def test_plain_and_surrounding_quotes_are_handled(self):
        cases = (
            ('plain value', 'plain value'),
            ('  plain value  ', 'plain value'),
            ('"quoted value"', 'quoted value'),
            ("'quoted value'", 'quoted value'),
            ('""', ''),
            ("''", ''),
            ('"mismatched\'', '"mismatched\''),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(
                expected,
                launcher.RMc.get_unquoted_value(value))

    def test_multiline_values_remove_quotes_from_individual_lines(self):
        cases = (
            ('"first"\n"second"', 'first\nsecond'),
            ("'first'\n'second'", 'first\nsecond'),
            ('"first"\n  plain second  ', 'first\nplain second'),
            ("'  first  '\n  'second  '", '  first  \nsecond  '),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(
                expected,
                launcher.RMc.get_unquoted_value(value))

    def test_whole_multiline_value_supports_matching_outer_quotes(self):
        value = '"first\nsecond"'
        self.assertEqual('first\nsecond',
                     launcher.RMc.get_unquoted_value(value))

    def test_preserve_unquoted_keeps_unquoted_line_whitespace(self):
        value = '"first"\n  plain second  '
        self.assertEqual(
            'first\n  plain second  ',
            launcher.RMc.get_unquoted_value(value, preserve_unquoted=True))


class CommonHelperTests(unittest.TestCase):
    def test_create_db_connection_opens_database(self):
        connection = Mock()
        with tempfile.TemporaryDirectory() as temp_dir:
            database = Path(temp_dir) / 'database.sqlite'
            with patch.object(launcher.RMc.sqlite3, 'connect',
                              return_value=connection) as connect:
                result = launcher.RMc.create_db_connection(database, None)
            self.assertIs(connection, result)
            connect.assert_called_once_with(database)
            connection.enable_load_extension.assert_not_called()

    def test_create_db_connection_loads_extensions_successfully(self):
        connection = Mock()
        extensions = [Path('one.dll'), Path('two.dll')]
        with patch.object(launcher.RMc.sqlite3, 'connect',
                          return_value=connection):
            result = launcher.RMc.create_db_connection(
                Path('database.sqlite'), extensions)
        self.assertIs(connection, result)
        connection.enable_load_extension.assert_called_once_with(True)
        self.assertEqual(
            [((str(extensions[0]),), {}), ((str(extensions[1]),), {})],
            [(call.args, call.kwargs)
             for call in connection.load_extension.call_args_list])

    def test_create_db_connection_reports_connect_and_extension_failures(self):
        for failure in (
            ('connect', sqlite3.OperationalError('unable to open database'),
             None),
            ('extension', RuntimeError('extension load failed'), [Path('bad.dll')]),
        ):
            with self.subTest(failure=failure[0]):
                if failure[0] == 'connect':
                    with patch.object(launcher.RMc.sqlite3, 'connect',
                                      side_effect=failure[1]):
                        with self.assertRaisesRegex(
                                launcher.RMc.RM_Py_Exception,
                                'Cannot open the RM database file'):
                            launcher.RMc.create_db_connection(
                                Path('database.sqlite'), None)
                else:
                    connection = Mock()
                    connection.load_extension.side_effect = failure[1]
                    with patch.object(launcher.RMc.sqlite3, 'connect',
                                      return_value=connection):
                        with self.assertRaisesRegex(
                                launcher.RMc.RM_Py_Exception,
                                'Cannot open the RM database file'):
                            launcher.RMc.create_db_connection(
                                Path('database.sqlite'), failure[2])

    def test_time_stamp_now_returns_default_and_file_formats(self):
        fixed = datetime_module.datetime(
            2026, 12, 17, 15, 35, 42)

        class FixedDatetime:
            @classmethod
            def now(cls):
                return fixed

        with patch.object(launcher.RMc, 'datetime', FixedDatetime):
            self.assertEqual(
                '2026-12-17 15:35:42',
                launcher.RMc.time_stamp_now())
            self.assertEqual(
                '2026-12-17_153542',
                launcher.RMc.time_stamp_now('file'))

    def test_direct_execution_guard(self):
        common_path = Path(__file__).resolve().parents[2] / 'RMpy' / 'common.py'
        completed = subprocess.run(
            [sys.executable, str(common_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(1, completed.returncode)
        self.assertIn(
            'common.py is a module for internal use',
            completed.stderr)


class ReportDisplayTests(unittest.TestCase):
    def run_launcher(self, app_name, quoting=None, extensions=False, multiline=True):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            app = directory / app_name
            app.touch()
            db_path = directory / 'database.sqlite'
            sqlite3.connect(db_path).close()
            report_path = directory / 'report.txt'
            rmnocase_path = directory / 'rmnocase.dll'
            regexp_path = directory / 'regexp.dll'
            rmnocase_path.touch()
            regexp_path.touch()
            display = f'{app}\n--new-window' if multiline else str(app)
            if quoting == 'lines':
                display = f'"{app}"\n\'--new-window\'' if multiline else f'"{app}"'
            elif quoting == 'first':
                display = f'"{app}"\n--new-window'
            elif quoting == 'second':
                display = f'{app}\n"--new-window"'
            elif quoting == 'whole':
                display = f'"{display}"'
            quote = (lambda value: f'"{value}"') if quoting else str
            config = configparser.ConfigParser(interpolation=None)
            config['FILE_PATHS'] = {
                'DB_PATH': quote(db_path),
                'REPORT_FILE_PATH': quote(report_path),
                'REPORT_FILE_DISPLAY_APP': display,
                'RMNOCASE_PATH': quote(rmnocase_path),
                'REGEXP_PATH': quote(regexp_path),
            }
            config_path = directory / 'config.ini'
            with config_path.open('w', encoding='utf-8') as config_file:
                config.write(config_file)
            utility_info = {
                'script_path': directory,
                'config_file_name': str(config_path),
                'utility_name': 'Test',
                'utility_version': '1',
                'run_features_function': lambda config, db, report: None,
                'allow_db_changes': False,
                'RMNOCASE_required': extensions == 'required',
                'RMNOCASE_optional': extensions == 'optional',
                'RegExp_required': extensions == 'required',
                'RegExp_optional': extensions == 'optional',
            }
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test']), \
                        patch.object(launcher.subprocess, 'run') as run, \
                        patch.object(launcher.subprocess, 'Popen') as popen, \
                        patch.object(
                            launcher.RMc, 'create_db_connection',
                            side_effect=lambda path, _: sqlite3.connect(path)) as connect:
                    self.assertEqual(0, launcher.launcher(utility_info))
                    connect.assert_called_once_with(
                        db_path, [rmnocase_path, regexp_path] if extensions else None)
                    self.assertTrue(report_path.exists())
                    return app, report_path, run, popen
            finally:
                os.chdir(original_directory)

    def test_waits_for_vscode_cli_to_complete(self):
        app, report, run, popen = self.run_launcher('code.cmd')
        run.assert_called_once_with([app, '--new-window', str(report)], check=True)
        popen.assert_not_called()

    def test_other_viewers_are_still_launched_asynchronously(self):
        app, report, run, popen = self.run_launcher('notepad.exe')
        popen.assert_called_once_with([app, '--new-window', str(report)])
        run.assert_not_called()

    def test_quoted_paths_and_multiline_display(self):
        for quoting in ('lines', 'first', 'second', 'whole'):
            for extensions in ('required', 'optional'):
                with self.subTest(quoting=quoting, extensions=extensions):
                    app, report, run, popen = self.run_launcher(
                        'notepad.exe', quoting=quoting, extensions=extensions)
                    popen.assert_called_once_with([app, '--new-window', str(report)])
                    run.assert_not_called()

    def test_quoted_single_line_display(self):
        app, report, run, popen = self.run_launcher(
            'notepad.exe', quoting='whole', multiline=False)
        popen.assert_called_once_with([app, str(report)])
        run.assert_not_called()


class LauncherBranchTests(unittest.TestCase):
    def make_utility(self, directory, run_features, allow_db_changes=False,
                     rmnocase_required=False, rmnocase_optional=False,
                     regexp_required=False, regexp_optional=False):
        return {
            'script_path': directory,
            'config_file_name': 'RM-Python-config.ini',
            'utility_name': 'Test',
            'utility_version': '1',
            'run_features_function': run_features,
            'allow_db_changes': allow_db_changes,
            'RMNOCASE_required': rmnocase_required,
            'RMNOCASE_optional': rmnocase_optional,
            'RegExp_required': regexp_required,
            'RegExp_optional': regexp_optional,
        }

    def write_config(self, directory, database=None, report='report.txt',
                     extra=None, malformed=False):
        config_path = directory / 'RM-Python-config.ini'
        if malformed:
            config_path.write_text('[FILE_PATHS\nnot valid', encoding='utf-8')
        else:
            config = configparser.ConfigParser(interpolation=None)
            values = {
                'REPORT_FILE_PATH': str(directory / report),
                'REPORT_FILE_DISPLAY_APP': '',
            }
            if database is not None:
                values['DB_PATH'] = str(database)
            if extra:
                values.update(extra)
            config['FILE_PATHS'] = values
            with config_path.open('w', encoding='utf-8') as config_file:
                config.write(config_file)
        return config_path

    def test_too_many_command_line_arguments_stop_before_config_read(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test', 'one', 'two']), \
                        patch.object(launcher.RMc, 'pause_with_message') as pause:
                    result = launcher.launcher(
                        {'script_path': directory, 'config_file_name': 'missing.ini'})
                self.assertEqual(1, result)
                self.assertIn('Only one commandline parameter allowed', str(pause.call_args.args[0]))
            finally:
                os.chdir(original_directory)

    def test_missing_config_and_malformed_config_stop_at_console(self):
        cases = ('missing', 'malformed')
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp_dir:
                directory = Path(temp_dir)
                if case == 'malformed':
                    self.write_config(directory, malformed=True)
                original_directory = os.getcwd()
                try:
                    with patch.object(sys, 'argv', ['test']), \
                            patch.object(launcher.RMc, 'pause_with_message') as pause:
                        result = launcher.launcher(
                            {'script_path': directory,
                             'config_file_name': 'RM-Python-config.ini'})
                    self.assertEqual(1, result)
                    message = str(pause.call_args.args[0])
                    if case == 'missing':
                        self.assertIn('was not found', message)
                    else:
                        self.assertIn('format error', message)
                finally:
                    os.chdir(original_directory)

    def test_missing_report_path_stops_before_report_creation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            config = configparser.ConfigParser(interpolation=None)
            config['FILE_PATHS'] = {'DB_PATH': str(directory / 'database.sqlite')}
            config_path = directory / 'RM-Python-config.ini'
            with config_path.open('w', encoding='utf-8') as config_file:
                config.write(config_file)
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test']), \
                        patch.object(launcher.RMc, 'pause_with_message') as pause:
                    result = launcher.launcher(
                        {'script_path': directory,
                         'config_file_name': str(config_path)})
                self.assertEqual(1, result)
                self.assertIn('REPORT_FILE_PATH must be specified',
                              str(pause.call_args.args[0]))
            finally:
                os.chdir(original_directory)

    def test_missing_database_and_display_app_are_reported(self):
        for missing_item in ('database', 'display app'):
            with self.subTest(missing_item=missing_item), \
                    tempfile.TemporaryDirectory() as temp_dir:
                directory = Path(temp_dir)
                report_path = directory / 'report.txt'
                extra = {}
                if missing_item == 'database':
                    database = directory / 'missing.sqlite'
                else:
                    database = directory / 'database.sqlite'
                    sqlite3.connect(database).close()
                    extra['REPORT_FILE_DISPLAY_APP'] = str(
                        directory / 'missing-notepad.exe')
                self.write_config(directory, database=database,
                                  report='report.txt', extra=extra)
                utility = self.make_utility(directory, lambda c, db, r: None)
                original_directory = os.getcwd()
                try:
                    with patch.object(sys, 'argv', ['test']), \
                            patch.object(launcher.subprocess, 'Popen') as popen:
                        result = launcher.launcher(utility)
                    self.assertEqual(1, result)
                    report = report_path.read_text(encoding='utf-8')
                    if missing_item == 'database':
                        self.assertIn('Database path not found', report)
                    else:
                        self.assertIn('Path for report file display app not found',
                                      report)
                    popen.assert_not_called()
                finally:
                    os.chdir(original_directory)

    def test_required_and_optional_extension_paths(self):
        cases = (
            ('required RMNOCASE', True, False, 'RMNOCASE_PATH must be specified'),
            ('required missing RMNOCASE', True, False, 'RMNOCASE extension'),
            ('required missing RegExp', False, True, 'REGEXP_PATH must be specified'),
        )
        for name, rmnocase_required, regexp_required, expected in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp_dir:
                directory = Path(temp_dir)
                database = directory / 'database.sqlite'
                sqlite3.connect(database).close()
                extra = {}
                if name == 'required missing RMNOCASE':
                    extra['RMNOCASE_PATH'] = str(directory / 'missing.dll')
                if name == 'required missing RegExp':
                    extra['RMNOCASE_PATH'] = str(directory / 'unused.dll')
                self.write_config(directory, database=database, extra=extra)
                utility = self.make_utility(
                    directory, lambda c, db, r: None,
                    rmnocase_required=rmnocase_required,
                    regexp_required=regexp_required)
                original_directory = os.getcwd()
                try:
                    with patch.object(sys, 'argv', ['test']):
                        result = launcher.launcher(utility)
                    self.assertEqual(1, result)
                    report = (directory / 'report.txt').read_text(encoding='utf-8')
                    self.assertIn(expected, report)
                finally:
                    os.chdir(original_directory)

    def test_missing_optional_extension_paths_are_allowed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            database = directory / 'database.sqlite'
            sqlite3.connect(database).close()
            self.write_config(directory, database=database)
            utility = self.make_utility(
                directory, lambda c, db, r: None,
                rmnocase_optional=True, regexp_optional=True)
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test']), \
                        patch.object(launcher.RMc, 'create_db_connection',
                                     side_effect=lambda path, extensions:
                                     sqlite3.connect(path)) as connect:
                    result = launcher.launcher(utility)
                self.assertEqual(0, result)
                connect.assert_called_once_with(database, None)
            finally:
                os.chdir(original_directory)

    def test_feature_rm_exception_is_written_to_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            database = directory / 'database.sqlite'
            sqlite3.connect(database).close()
            self.write_config(directory, database=database)

            def fail(config, db, report):
                raise launcher.RMc.RM_Py_Exception('Feature configuration failed.')

            utility = self.make_utility(directory, fail)
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test']):
                    result = launcher.launcher(utility)
                self.assertEqual(1, result)
                self.assertIn(
                    'Feature configuration failed.',
                    (directory / 'report.txt').read_text(encoding='utf-8'))
            finally:
                os.chdir(original_directory)

    def test_locked_database_and_generic_sql_errors_are_reported(self):
        for error, expected in (
            (sqlite3.OperationalError('database is locked'), 'Database is locked'),
            (sqlite3.ProgrammingError('bad statement'), 'SQL execution returned an error'),
        ):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as temp_dir:
                directory = Path(temp_dir)
                database = directory / 'database.sqlite'
                sqlite3.connect(database).close()
                self.write_config(directory, database=database)

                def fail(config, db, report):
                    raise error

                utility = self.make_utility(directory, fail)
                original_directory = os.getcwd()
                try:
                    with patch.object(sys, 'argv', ['test']):
                        result = launcher.launcher(utility)
                    self.assertEqual(1, result)
                    self.assertIn(
                        expected,
                        (directory / 'report.txt').read_text(encoding='utf-8'))
                finally:
                    os.chdir(original_directory)

    def test_generic_feature_exception_is_reported(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            database = directory / 'database.sqlite'
            sqlite3.connect(database).close()
            self.write_config(directory, database=database)

            def fail(config, db, report):
                raise ValueError('unexpected value')

            utility = self.make_utility(directory, fail)
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test']):
                    result = launcher.launcher(utility)
                self.assertEqual(1, result)
                report = (directory / 'report.txt').read_text(encoding='utf-8')
                self.assertIn('ValueError: unexpected value', report)
                self.assertIn('Please email report file', report)
            finally:
                os.chdir(original_directory)

    def test_keyboard_interrupt_stops_feature_processing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            database = directory / 'database.sqlite'
            sqlite3.connect(database).close()
            self.write_config(directory, database=database)

            def interrupt(config, db, report):
                raise KeyboardInterrupt()

            utility = self.make_utility(directory, interrupt)
            original_directory = os.getcwd()
            try:
                with patch.object(sys, 'argv', ['test']):
                    result = launcher.launcher(utility)
                self.assertEqual(1, result)
            finally:
                os.chdir(original_directory)

    def test_allow_db_changes_commits_feature_transaction(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            for allow_changes, expected_rows in ((True, 1), (False, 0)):
                with self.subTest(allow_changes=allow_changes):
                    directory = Path(temp_dir) / str(allow_changes)
                    directory.mkdir()
                    database = directory / 'database.sqlite'
                    with closing(sqlite3.connect(database)) as db:
                        db.execute('CREATE TABLE test_table (value TEXT)')
                        db.commit()
                    self.write_config(directory, database=database)

                    def insert_value(config, db, report):
                        db.execute("INSERT INTO test_table VALUES ('committed')")

                    utility = self.make_utility(
                        directory, insert_value, allow_db_changes=allow_changes)
                    original_directory = os.getcwd()
                    try:
                        with patch.object(sys, 'argv', ['test']):
                            result = launcher.launcher(utility)
                        self.assertEqual(0, result)
                        with closing(sqlite3.connect(database)) as db:
                            rows = db.execute(
                                'SELECT COUNT(*) FROM test_table').fetchone()[0]
                        self.assertEqual(expected_rows, rows)
                    finally:
                        os.chdir(original_directory)


if __name__ == '__main__':
    unittest.main()
