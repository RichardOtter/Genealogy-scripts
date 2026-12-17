import sys
from pathlib import Path

from os import chdir
import traceback
import subprocess
import configparser
import sqlite3
from datetime import datetime

# Add parent directory to path so RMpy can be imported
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import RMpy after path is set up
import RMpy.common as RMc  # type: ignore


# ===================================================DIV60==
def launcher(utility_info):

    db_connection = None
    report_display_app = None
    report_display_app_arg = None
    report_has_errors = False

    # ===========================================DIV50==
    # Errors go to console window
    # ===========================================DIV50==
    try:
        # set the current directory so relative paths work
        chdir(utility_info["script_path"])

        # Configuration file location-
        # either specified by quoted command line argument or default
        # encoded as UTF-8 (no BOM).
        # see   https://docs.python.org/3/library/configparser.html
        if len(sys.argv) > 2:
            raise RMc.RM_Py_Exception(
                "\n\nERROR: Only one commandline parameter allowed.\n"
                "       Enclose the configuration file path parameter with \n"
                "       double quotes if it contains spaces or special characters.")
        if len(sys.argv) == 2:
            # use the parameter path as is.
            # Shell will use current dir for relative paths.
            config_file_path = Path(sys.argv[1]).resolve()
        else:
            config_file_path = Path(utility_info["config_file_name"])
        # Check that config file exists and that it is readable & valid.
        if not config_file_path.exists():
            raise RMc.RM_Py_Exception(
                f'\n\nERROR: The configuration file: "{config_file_path}"'
                F" was not found.\n\n")

        config = configparser.ConfigParser(empty_lines_in_values=False,
                                           interpolation=None)
        try:
            config.read(config_file_path, 'utf-8')
        except:
            raise RMc.RM_Py_Exception(
                F"\n\nERROR: The {config_file_path}"
                F" file contains a format error and cannot be parsed.\n")
        try:
            report_path = RMc.get_unquoted_value(config['FILE_PATHS']['REPORT_FILE_PATH'])
        except:
            raise RMc.RM_Py_Exception(
                F"\n\nERROR: REPORT_FILE_PATH must be specified in the"
                F" {config_file_path}\n\n")
        if RMc.get_bool_option(config, 'FILE_PATHS', 'REPORT_FILENAME_TIMESTAMP'):
            report_file_path = Path(report_path)
            report_path = str(report_file_path.with_name(
                f"{report_file_path.stem}_{RMc.time_stamp_now('file')}"
                f"{report_file_path.suffix}"))
        try:
            # Use UTF-8 encoding for the report file. Test for write-ability
            with open(report_path, mode='w', encoding='utf-8'):
                pass
        except:
            raise RMc.RM_Py_Exception(
                F"\n\nERROR: Cannot create the report file as specified:\n"
                F"{report_path}\n\n")

    except RMc.RM_Py_Exception as e:
        RMc.pause_with_message(e)
        return 1
    except Exception as e:
        traceback.print_exception(e, file=sys.stdout)
        RMc.pause_with_message(
            F"\n\nERROR: Application failed. Please email error report:\n\n "
            F"{e} \n\nto the author")
        return 1

    # open the already tested report file
    report_file = open(report_path,  mode='w', encoding='utf-8')

    # ===========================================DIV50==
    # Errors from here forward, go to Report File
    # ===========================================DIV50==
    try:
        report_display_app_str = config.get(
            'FILE_PATHS', 'REPORT_FILE_DISPLAY_APP', fallback='')
        report_display_app_str = RMc.get_unquoted_value(report_display_app_str)
        report_display_app_str_list = report_display_app_str.split('\n', 1)
        app_path = report_display_app_str_list[0]
        if app_path:
            report_display_app = Path(app_path)
            if len(report_display_app_str_list) > 1:
                report_display_app_arg = report_display_app_str_list[1]
        if report_display_app is not None and not report_display_app.exists():
            if report_display_app.name.casefold() != "code.cmd":
                bad_path = report_display_app
                report_display_app = None
                raise RMc.RM_Py_Exception(
                    F"ERROR: Path for report file display app not found:"
                    F" {bad_path}")

        try:
            database_path = Path(RMc.get_unquoted_value(config['FILE_PATHS']['DB_PATH']))
        except:
            report_has_errors = True
            raise RMc.RM_Py_Exception('ERROR: DB_PATH must be specified.')
        if not database_path.exists():
            report_has_errors = True
            raise RMc.RM_Py_Exception(
                F'ERROR: Database path not found:\n'
                F' "{database_path}"\n')

        rmnocase_path = None
        if utility_info["RMNOCASE_required"]:
            try:
                rmnocase_path = Path(RMc.get_unquoted_value(config['FILE_PATHS']['RMNOCASE_PATH']))
            except:
                report_has_errors = True
                raise RMc.RM_Py_Exception(
                    'ERROR: RMNOCASE_PATH must be specified.')
            if not rmnocase_path.exists():
                report_has_errors = True
                raise RMc.RM_Py_Exception(
                    f'ERROR: Path for RMNOCASE extension (RMNOCASE_surrogate.dll)\n'
                    f'not found: {rmnocase_path}\n\n')

        if utility_info["RMNOCASE_optional"]:
            if config.has_option('FILE_PATHS', 'RMNOCASE_PATH'):
                rmnocase_path = Path(RMc.get_unquoted_value(
                    config['FILE_PATHS']['RMNOCASE_PATH']))
            else:
                rmnocase_path = None
            if rmnocase_path is not None and not rmnocase_path.exists():
                report_has_errors = True
                raise RMc.RM_Py_Exception(
                    f'ERROR: Path for RMNOCASE extension (RMNOCASE_surrogate.dll)\n'
                    f'not found: {rmnocase_path}\n\n')

        regexp_path = None
        if utility_info["RegExp_required"]:
            try:
                regexp_path = Path(RMc.get_unquoted_value(config['FILE_PATHS']['REGEXP_PATH']))
            except:
                report_has_errors = True
                raise RMc.RM_Py_Exception(
                    'ERROR: REGEXP_PATH must be specified.')
            if not regexp_path.exists():
                report_has_errors = True
                raise RMc.RM_Py_Exception(
                    f'ERROR: Path for REGEXP extension not found:'
                    f' {regexp_path}\n\n')

        if utility_info["RegExp_optional"]:
            if config.has_option('FILE_PATHS', 'REGEXP_PATH'):
                regexp_path = Path(RMc.get_unquoted_value(
                    config['FILE_PATHS']['REGEXP_PATH']))
            else:
                regexp_path = None
            if regexp_path is not None and not regexp_path.exists():
                report_has_errors = True
                raise RMc.RM_Py_Exception(
                    f'ERROR: Path for REGEXP extension not found:'
                    f' {regexp_path}\n\n')

        # RM database file info
        file_modification_time = datetime.fromtimestamp(
            database_path.stat().st_mtime)

        if rmnocase_path is not None and regexp_path is None:
            db_connection = RMc.create_db_connection(
                database_path, [rmnocase_path])
        elif regexp_path is not None and rmnocase_path is None:
            db_connection = RMc.create_db_connection(
                database_path, [regexp_path])
        elif regexp_path is not None and rmnocase_path is not None:
            db_connection = RMc.create_db_connection(
                database_path, [rmnocase_path, regexp_path])
        else:
            db_connection = RMc.create_db_connection(database_path, None)

        # write header to report file
        format = "%Y-%m-%d %H:%M:%S"
        report_file.write(
            F"Report generated at      = {RMc.time_stamp_now()}\n"
            F"Utility name             = {utility_info["utility_name"]}\n"
            F"Utility version          = v{utility_info["utility_version"]}\n"
            F"Python version           = v{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}\n"
            F"SQLite library version   = v{RMc.get_SQLite_library_version(db_connection)}\n"
            F"Database last changed on = {file_modification_time.strftime(format)}\n"
            F"Database processed       = {database_path.resolve()}\n"
            F"\n\n\n")

        # Call the function pointer to run the functional part of the app
        utility_info["run_features_function"](
            config, db_connection, report_file)

        if utility_info["allow_db_changes"]:
            db_connection.commit()

    except KeyboardInterrupt:
        # Just quit the app
        return 1
    except (sqlite3.OperationalError, sqlite3.ProgrammingError) as e:
        if str(e) == "database is locked":
            divider = "="*50 + "===DIV60=="
            div_line = divider + "\n"
            report_file.seek(0, 0)
            report_file.write(F"{div_line}{div_line}{div_line}"
                              F"Database is locked.\nRootsMagic is preventing the updates\n"
                              F"Close RootsMagic and rerun this app.\n"
                              F"{div_line}{div_line}{div_line}\n\n\n\n")
        else:
            report_file.write(
                F"ERROR: SQL execution returned an error \n\n{e}")
        report_has_errors = True
        return 1
    except RMc.RM_Py_Exception as e:
        report_file.write(str(e))
        report_has_errors = True
        return 1
    except Exception as e:
        traceback.print_exception(e, file=report_file)
        report_file.write(
            "\n\n" "ERROR: Application failed. Please email report file to author. ")
        report_has_errors = True
        return 1

    finally:
        if db_connection is not None:
            db_connection.close()
        report_file.close()
        if report_display_app is not None:
            should_display = (report_has_errors or not utility_info.get(
                "ReportFile_no_display", False))
            if should_display:
                command = [report_display_app]
                if report_display_app_arg is not None:
                    command.append(report_display_app_arg)
                command.append(report_path)
                if report_display_app.name.casefold() == "code.cmd":
                    # Let the VS Code CLI send its request before debugpy ends.
                    subprocess.run(command, check=True)
                else:
                    subprocess.Popen(command)
    return 0


# ===================================================DIV60==
# Guard against direct execution
if __name__ == '__main__':
    sys.exit(
        "ERROR: launcher.py is a module for internal use and should not be run directly.\n"
        "       It must be imported and called by a utility script using:\n"
        "           RMpy.launcher.launcher(utility_info)\n"
        "       See CitationNameUpdater.py or other utility scripts for examples."
    )
