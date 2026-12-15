import configparser
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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


if __name__ == '__main__':
    unittest.main()
