import os
import sys
from pathlib import Path
from datetime import datetime
import sqlite3
import ctypes


# ===================================================DIV60==
def create_db_connection(db_file_path, db_extension_file_path_list):

    dbConnection = None
    try:
        dbConnection = sqlite3.connect(db_file_path)
        if db_extension_file_path_list is not None:
            dbConnection.enable_load_extension(True)
            # load SQLite extensions
            for extension in db_extension_file_path_list:
                dbConnection.load_extension(str(extension))
    except Exception as e:
        raise RM_Py_Exception(
            e, "\n\n" "Cannot open the RM database file." "\n")
    return dbConnection


# ===================================================DIV60==
def get_SQLite_library_version(dbConnection):

    # returns a string like 3.42.0
    SqlStmt = "SELECT sqlite_version()"
    cur = dbConnection.cursor()
    cur.execute(SqlStmt)
    return cur.fetchone()[0]


# ===================================================DIV60==
def time_stamp_now(type=None):

    # return a TimeStamp string
    now = datetime.now()
    if type is None:
        dt_string = now.strftime("%Y-%m-%d %H:%M:%S")
    elif type == 'file':
        dt_string = now.strftime("%Y-%m-%d_%H%M%S")
    return dt_string


# ===================================================DIV60==
def reindex_RMNOCASE(dbConnection):

    SqlStmt = "REINDEX RMNOCASE;"
    cur = dbConnection.cursor()
    cur.execute(SqlStmt, ())


# ===================================================DIV60==
def q_str(in_str):

    return '"' + str(in_str) + '"'


# ===================================================DIV60==
def get_bool_option(config, section_name, option_name, default=False):

    if not config.has_option(section_name, option_name):
        return default
    value = config[section_name][option_name]
    value = get_unquoted_value(value) if value is not None else ""
    try:
        return config.BOOLEAN_STATES[value.lower()]
    except KeyError as exc:
        raise RM_Py_Exception(
            f"ERROR: [{section_name}] {option_name} must be a boolean "
            f"(on/off, yes/no, true/false, or 1/0); got {value!r}.") from exc


# ===================================================DIV60==
def get_unquoted_value(value, *, preserve_unquoted=False):
    """Remove matching quotes around a value or its individual lines."""
    stripped = value.strip()
    if "\n" in stripped:
        first_line = stripped.split("\n", 1)[0].strip()
        first_line_quoted = (len(first_line) >= 2 and first_line[0] in "\"'"
                             and first_line[-1] == first_line[0])
        if (not first_line_quoted and stripped[0] in "\"'"
                and stripped[-1] == stripped[0]):
            return stripped[1:-1]
        lines = value.split("\n") if preserve_unquoted else stripped.split("\n")
        return "\n".join(get_unquoted_value(line, preserve_unquoted=preserve_unquoted)
                         for line in lines)
    if len(stripped) >= 2 and stripped[0] in "\"'" and stripped[-1] == stripped[0]:
        return stripped[1:-1]
    return value if preserve_unquoted else stripped


# ===================================================DIV60==
def launched_from_explorer():
    # Check how many processes are attached to the console
    arr = (ctypes.c_uint * 10)()
    count = ctypes.windll.kernel32.GetConsoleProcessList(arr, 10)

    # VS Code always sets TERM_PROGRAM=vscode
    in_vscode = os.environ.get("TERM_PROGRAM", "").lower() == "vscode"

    # Explorer launch: count == 2 AND not VS Code
    return count == 2 and not in_vscode


# ===================================================DIV60==
def pause_with_message(message=None):
    # Don't pause when running from a terminal or when input output is redirected
    if (message != None):
        print(str(message))
    if launched_from_explorer():
        input("\n" "Press the <Enter> key to continue...")
    return


# ===================================================DIV60==
def get_current_directory(script_path: Path) -> Path:

    # Determine if application is a script file or frozen exe and get its directory
    # see   https://pyinstaller.org/en/stable/runtime-information.html
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        application_path = (Path(sys.executable)).parent
    else:
        application_path = script_path
    return application_path


# ===================================================DIV60==
class RM_Py_Exception(Exception):

    '''Exceptions thrown for configuration/database/application logic issues'''


# ===================================================DIV60==
# Guard against direct execution
if __name__ == '__main__':
    sys.exit(
        "ERROR: common.py is a module for internal use and should not be run directly.\n"
        "       It must be imported by utility scripts or the launcher module.\n"
        "       See CitationNameUpdater.py or other utility scripts for examples."
    )

