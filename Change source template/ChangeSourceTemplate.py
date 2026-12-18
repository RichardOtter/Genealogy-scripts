import sys
from pathlib import Path
sys.path.append(str(Path.resolve(Path(__file__).resolve().parent / '../RMpy package')))

import RMpy.launcher            # noqa #type: ignore
import RMpy.common as RMc       # noqa #type: ignore

import xml.etree.ElementTree as ET

# Requirements:
#   RootsMagic database file
#   RM-Python-config.ini

# Tested with:
#   RootsMagic database file v12
#   Python for Windows v3.15

# Config file fields used
#    FILE_PATHS  DB_PATH
#    FILE_PATHS  REPORT_FILE_PATH
#    FILE_PATHS  REPORT_FILE_DISPLAY_APP
#
#    OPTIONS     CHECK_MAPPING_DETAILS
#    OPTIONS     MAKE_CHANGES
#
#    SOURCE_TEMPLATES   TEMPLATE_OLD
#    SOURCE_TEMPLATES   TEMPLATE_NEW
#
#    SOURCES            SOURCE_NAME_LIKE
#
#    FIELD_MAP          MAPPING_SOURCE
#    FIELD_MAP          MAPPING_CITATION


# ===================================================DIV60==
#  Global Variables
G_DEBUG = False

# ===================================================DIV60==
def main():

    # Configuration
    utility_info = {}
    utility_info["utility_name"] = "ChangeSourceTemplate"
    utility_info["utility_version"] = "UTILITY_VERSION_NUMBER_RM_UTILS_OVERRIDE"
    utility_info["config_file_name"] = "RM-Python-config.ini"
    utility_info["script_path"] = Path(__file__).parent
    utility_info["run_features_function"] = run_selected_features
    utility_info["allow_db_changes"] = True
    utility_info["RMNOCASE_required"] = False
    utility_info["RMNOCASE_optional"] = False
    utility_info["RegExp_required"] = False
    utility_info["RegExp_optional"] = False

    RMpy.launcher.launcher(utility_info)


# ===================================================DIV60==
def run_selected_features(config, db_connection, report_file):

    check_mapping = RMc.get_bool_option(
        config, 'OPTIONS', 'CHECK_MAPPING_DETAILS')
    make_changes = RMc.get_bool_option(config, 'OPTIONS', 'MAKE_CHANGES')

    if not check_template_names_feature(config, report_file, db_connection):
        return
    list_sources_feature(config, report_file, db_connection)
    list_template_details_feature(config, report_file, db_connection, False)

    if check_mapping and make_changes:
        raise RMc.RM_Py_Exception(
            "Only one of CHECK_MAPPING_DETAILS and MAKE_CHANGES may be on at a time.")
    if check_mapping:
        check_mapping_feature(config, report_file, db_connection)
    elif make_changes:
        make_changes_feature(config, report_file, db_connection)


# ===================================================DIV60==
def check_template_names_feature(config, report_file, dbConnection):

    report_file.write("\n=====================================================\n")
    report_file.write("SOURCE TEMPLATES\n")
    report_file.write("=====================================================\n")

    try:
        old_template_name = RMc.get_unquoted_value(
            config['SOURCE_TEMPLATES']['TEMPLATE_OLD'])
        new_template_name = RMc.get_unquoted_value(
            config['SOURCE_TEMPLATES']['TEMPLATE_NEW'])
    except (AttributeError, KeyError, TypeError) as exc:
        raise RMc.RM_Py_Exception(
            "ERROR: Set both [SOURCE_TEMPLATES] TEMPLATE_OLD and "
            "TEMPLATE_NEW in the configuration file.") from exc
    return check_source_templates(
        report_file, dbConnection, old_template_name, new_template_name)


# ===================================================DIV60==
def list_template_details_feature(config, reportF, dbConnection, include_mapping):

    try:
        oldTemplateName = RMc.get_unquoted_value(
            config['SOURCE_TEMPLATES']['TEMPLATE_OLD'])
        newTemplateName = RMc.get_unquoted_value(
            config['SOURCE_TEMPLATES']['TEMPLATE_NEW'])
    except (AttributeError, KeyError, TypeError) as exc:
        raise RMc.RM_Py_Exception(
            "ERROR: Set both [SOURCE_TEMPLATES] TEMPLATE_OLD and "
            "TEMPLATE_NEW in the configuration file.") from exc

    old_template_ID = get_unique_template_id(dbConnection, oldTemplateName)
    new_template_ID = get_unique_template_id(dbConnection, newTemplateName)
    reportF.write("=====================================================\n")
    reportF.write("TEMPLATE DETAILS\n")
    reportF.write("=====================================================\n\n")
    try:
        old_fields = get_list_src_template_fields(old_template_ID, dbConnection)
        new_fields = get_list_src_template_fields(new_template_ID, dbConnection)
        all_fields = old_fields + new_fields
        location_width = max(
            (len(item[1]) for item in all_fields), default=0)
        type_width = max((len(item[2]) for item in all_fields), default=0)
        dump_src_template_fields(
            reportF, dbConnection, old_template_ID, old_fields,
            location_width, type_width)
        dump_src_template_fields(
            reportF, dbConnection, new_template_ID, new_fields,
            location_width, type_width)
    except (ET.ParseError, AttributeError, IndexError, TypeError,
            UnicodeDecodeError) as exc:
        raise RMc.RM_Py_Exception(
            "ERROR: Could not read the field definitions for one of the "
            "configured source templates. Check the templates in RootsMagic.") from exc

    if include_mapping:
        try:
            mapping_source = config['FIELD_MAP']['MAPPING_SOURCE']
            mapping_citation = config['FIELD_MAP']['MAPPING_CITATION']
        except KeyError as exc:
            raise RMc.RM_Py_Exception(
                "ERROR: Set [FIELD_MAP] MAPPING_SOURCE and MAPPING_CITATION "
                "in the configuration file.") from exc
        reportF.write(
            '\nThe field mappings, as entered in the configuration file:\n\n')
        reportF.write('Source mapping:\n')

        for each in mapping_source:
            reportF.write(each)
        reportF.write('\n\nCitation mapping:\n')
        for each in mapping_citation:
            reportF.write(each)
        reportF.write('\n\n')

    if G_DEBUG and include_mapping:
        reportF.write('\n\nSource fields:\n')
        reportF.write(str(parse_field_mapping(mapping_source)))
        reportF.write('Source fields:\n')
        reportF.write(str(parse_field_mapping(mapping_citation)))

    return


# ===================================================DIV60==
def list_sources_feature(config, reportF, dbConnection):

    try:
        old_template_name = RMc.get_unquoted_value(
            config['SOURCE_TEMPLATES']['TEMPLATE_OLD'])
        source_names_like = RMc.get_unquoted_value(
            config['SOURCES']['SOURCE_NAME_LIKE'])
    except (AttributeError, KeyError, TypeError):
        reportF.write(
            "ERROR: Set [SOURCES] SOURCE_NAME_LIKE in the configuration file "
            "to list matching sources.\n\n")
        return False

    if not source_names_like:
        reportF.write(
            "ERROR: [SOURCES] SOURCE_NAME_LIKE cannot be empty. Use % to "
            "match all sources using the old template.\n\n")
        return False

    oldTemplateID = get_unique_template_id(dbConnection, old_template_name)
    reportF.write("\n=====================================================\n")
    reportF.write("MATCHING SOURCES\n")
    reportF.write("=====================================================\n")
    reportF.write(F'Sources with template name: "{old_template_name}"\n'
                  F'and source name like: "{source_names_like}"\n\n'
                  F'Source #      Source Name\n\n')

    try:
        srcTuples = get_selected_sources(
            reportF, dbConnection, oldTemplateID, source_names_like)
    except RMc.RM_Py_Exception:
        reportF.write(
            "No sources found. Adjust [SOURCES] SOURCE_NAME_LIKE; use % to "
            "list all sources using the old template.\n\n")
        return False
    for src in srcTuples:
        reportF.write(str(src[0]) + '     ' + src[1] + '\n')
    reportF.write('\n\n\n')
    return True


# ===================================================DIV60==
def validate_field_mappings(config, dbConnection):

    try:
        old_template_name = RMc.get_unquoted_value(
            config['SOURCE_TEMPLATES']['TEMPLATE_OLD'])
        new_template_name = RMc.get_unquoted_value(
            config['SOURCE_TEMPLATES']['TEMPLATE_NEW'])
        mapping_source = config['FIELD_MAP']['MAPPING_SOURCE']
        mapping_citation = config['FIELD_MAP']['MAPPING_CITATION']
    except (AttributeError, KeyError, TypeError) as exc:
        raise RMc.RM_Py_Exception(
            "ERROR: Set TEMPLATE_OLD and TEMPLATE_NEW in [SOURCE_TEMPLATES], "
            "and MAPPING_SOURCE and MAPPING_CITATION in [FIELD_MAP].") from exc

    if not isinstance(mapping_source, str) or not mapping_source.strip():
        raise RMc.RM_Py_Exception(
            "ERROR: [FIELD_MAP] MAPPING_SOURCE must contain field mappings.")
    if not isinstance(mapping_citation, str) or not mapping_citation.strip():
        raise RMc.RM_Py_Exception(
            "ERROR: [FIELD_MAP] MAPPING_CITATION must contain field mappings.")

    old_template_ID = get_unique_template_id(dbConnection, old_template_name)
    new_template_ID = get_unique_template_id(dbConnection, new_template_name)
    if old_template_ID == new_template_ID:
        raise RMc.RM_Py_Exception(
            "ERROR: TEMPLATE_OLD and TEMPLATE_NEW must refer to different "
            "source templates.")

    try:
        old_fields = get_list_src_template_fields(old_template_ID, dbConnection)
        new_fields = get_list_src_template_fields(new_template_ID, dbConnection)
    except (ET.ParseError, AttributeError, IndexError, TypeError,
            UnicodeDecodeError) as exc:
        raise RMc.RM_Py_Exception(
            "ERROR: Could not read the field definitions for one of the "
            "configured source templates. Check the templates in RootsMagic.") from exc

    old_source_fields = {
        field[3] for field in old_fields if field[1] == "source"}
    old_citation_fields = {
        field[3] for field in old_fields if field[1] == "citation"}
    new_source_fields = {
        field[3] for field in new_fields if field[1] == "source"}
    new_citation_fields = {
        field[3] for field in new_fields if field[1] == "citation"}

    field_mapping_source = parse_field_mapping(mapping_source)
    field_mapping_citation = parse_field_mapping(mapping_citation)
    validate_mapping_rows(
        field_mapping_source, "MAPPING_SOURCE",
        old_source_fields, new_source_fields, "source")
    validate_mapping_rows(
        field_mapping_citation, "MAPPING_CITATION",
        old_citation_fields, new_citation_fields, "citation")

    warnings = get_mapping_warnings(
        old_fields, new_fields, field_mapping_source, field_mapping_citation)

    return (
        old_template_ID, new_template_ID,
        field_mapping_source, field_mapping_citation, warnings)


# ===================================================DIV60==
def validate_mapping_rows(mapping, mapping_name, old_fields, new_fields,
                          field_category):

    if not mapping:
        raise RMc.RM_Py_Exception(
            F"ERROR: {mapping_name} must contain at least one field mapping.")

    seen_sources = set()
    seen_destinations = set()
    for line_number, row in enumerate(mapping, start=1):
        if len(row) != 2 or not row[0] or not row[1]:
            raise RMc.RM_Py_Exception(
                F'ERROR: {mapping_name} line {line_number} must use the format '
                '"old field > new field".')

        source_field, destination_field = row
        if source_field == "NULL" and destination_field == "NULL":
            raise RMc.RM_Py_Exception(
                F"ERROR: {mapping_name} line {line_number} cannot map NULL to NULL.")
        if source_field != "NULL" and source_field not in old_fields:
            raise RMc.RM_Py_Exception(
                F'ERROR: {mapping_name} line {line_number}: "{source_field}" '
                F"is not a {field_category} field in the old source template.")
        if destination_field != "NULL" and destination_field not in new_fields:
            raise RMc.RM_Py_Exception(
                F'ERROR: {mapping_name} line {line_number}: "{destination_field}" '
                F"is not a {field_category} field in the new source template.")
        if source_field != "NULL" and source_field in seen_sources:
            raise RMc.RM_Py_Exception(
                F"ERROR: {mapping_name} maps source field "
                F'"{source_field}" more than once.')
        if destination_field != "NULL" and destination_field in seen_destinations:
            raise RMc.RM_Py_Exception(
                F"ERROR: {mapping_name} maps to destination field "
                F'"{destination_field}" more than once.')

        if source_field != "NULL":
            seen_sources.add(source_field)
        if destination_field != "NULL":
            seen_destinations.add(destination_field)


# ===================================================DIV60==
def get_mapping_warnings(old_fields, new_fields, mapping_source,
                         mapping_citation):

    warnings = []
    for template_label, fields in (
            ("old", old_fields), ("new", new_fields)):
        seen_fields = set()
        duplicate_fields = set()
        for field in fields:
            field_key = (field[1], field[3])
            if field_key in seen_fields:
                duplicate_fields.add(field_key)
            seen_fields.add(field_key)
        for field_category, field_name in sorted(
                duplicate_fields, key=lambda item: (item[0], str(item[1]))):
            warnings.append(
                F'The {template_label} source template defines the {field_category} '
                F'field "{field_name}" more than once.')

    for field_category, mapping_name, field_mapping in (
            ("source", "MAPPING_SOURCE", mapping_source),
            ("citation", "MAPPING_CITATION", mapping_citation)):
        old_category_fields = [
            field for field in old_fields if field[1] == field_category]
        new_category_fields = [
            field for field in new_fields if field[1] == field_category]
        old_names = [field[3] for field in old_category_fields]
        new_names = [field[3] for field in new_category_fields]
        old_name_set = set(old_names)
        new_name_set = set(new_names)
        mapped_sources = {
            row[0] for row in field_mapping if row[0] != "NULL"}
        mapped_destinations = {
            row[1] for row in field_mapping if row[1] != "NULL"}

        for field_name in dict.fromkeys(new_names):
            if field_name in mapped_destinations:
                continue
            if field_name in old_name_set:
                warnings.append(
                    F'The new {field_category} field "{field_name}" is not a '
                    F'{mapping_name} destination. Existing values can carry '
                    "over, but missing XML fields will not be recreated.")
            else:
                warnings.append(
                    F'The new {field_category} field "{field_name}" is not a '
                    F'{mapping_name} destination and will not be created.')

        for field_name in dict.fromkeys(old_names):
            if field_name in mapped_sources or field_name in new_name_set:
                continue
            warnings.append(
                F'The old {field_category} field "{field_name}" is not mapped '
                "and is absent from the new template; its XML data may remain "
                "unused.")

        for source_field, destination_field in field_mapping:
            if source_field == "NULL" or destination_field == "NULL":
                continue
            old_matches = [
                field for field in old_category_fields
                if field[3] == source_field]
            new_matches = [
                field for field in new_category_fields
                if field[3] == destination_field]
            if len(old_matches) != 1 or len(new_matches) != 1:
                continue
            old_type = old_matches[0][2]
            new_type = new_matches[0][2]
            if old_type != new_type:
                warnings.append(
                    F'{mapping_name} maps "{source_field}" ({old_type}) to '
                    F'"{destination_field}" ({new_type}); verify the type '
                    "change is intended.")

    return warnings


# ===================================================DIV60==
def write_mapping_warnings(report_file, warnings):

    if not warnings:
        return
    report_file.write("\nMapping warnings:\n")
    for warning in warnings:
        report_file.write(F"WARNING: {warning}\n")
    report_file.write('\n')


# ===================================================DIV60==
def check_mapping_feature(config, report_file, dbConnection):

    report_file.write('\nThe field mappings, as entered in the configuration file:\n\n')
    try:
        field_map = config['FIELD_MAP']
    except KeyError:
        field_map = {}
    for key, label in (
            ('MAPPING_SOURCE', 'Source mapping'),
            ('MAPPING_CITATION', 'Citation mapping')):
        report_file.write(F'{label}:\n')
        try:
            mapping = field_map[key]
        except KeyError:
            report_file.write('<missing>')
        else:
            if mapping is not None:
                report_file.write(mapping)
        report_file.write('\n\n')

    _, _, _, _, warnings = validate_field_mappings(config, dbConnection)
    write_mapping_warnings(report_file, warnings)
    if warnings:
        report_file.write(
            "\nMapping checks completed with warnings; review them before "
            "proceeding.\n\n")
    else:
        report_file.write(
            "\n\n" "No problems detected in the specified mapping." '\n\n')
    return


# ===================================================DIV60==
def make_changes_feature(config, reportF, dbConnection):

    try:
        source_names_like = RMc.get_unquoted_value(
            config['SOURCES']['SOURCE_NAME_LIKE'])
        # TODO confirm empty citation name boolean
    except (AttributeError, KeyError, TypeError) as exc:
        raise RMc.RM_Py_Exception(
            "ERROR: Set [SOURCES] SOURCE_NAME_LIKE before using MAKE_CHANGES.") from exc

    if not source_names_like:
        raise RMc.RM_Py_Exception(
            "ERROR: [SOURCES] SOURCE_NAME_LIKE cannot be empty. Use % to "
            "match all sources using the old template.")

    (oldTemplateID, newTemplateID, field_mapping_source,
     field_mapping_citation, mapping_warnings) = validate_field_mappings(
         config, dbConnection)
    write_mapping_warnings(reportF, mapping_warnings)

    # srcTuples has a subset of sourceTable rows and columns
    try:
        srcTuples = get_selected_sources(
            reportF, dbConnection, oldTemplateID, source_names_like)
    except RMc.RM_Py_Exception as exc:
        raise RMc.RM_Py_Exception(
            "No sources match [SOURCES] SOURCE_NAME_LIKE. Adjust the pattern "
            "or use % to select all sources using the old template.") from exc

    for srcTuple in srcTuples:
        try:
            source_root = get_root_element(dbConnection, SourceID=srcTuple[0])
            adjust_xml_fields(field_mapping_source, source_root)
            for citationTuple in get_citations_of_source(dbConnection, srcTuple[0]):
                citation_root = get_root_element(
                    dbConnection, CitationID=citationTuple[0])
                adjust_xml_fields(field_mapping_citation, citation_root)
        except (ET.ParseError, AttributeError, TypeError, UnicodeDecodeError,
                RMc.RM_Py_Exception) as exc:
            raise RMc.RM_Py_Exception(
                F"Cannot safely apply the configured mappings to source "
                F'{srcTuple[0]} "{srcTuple[1]}". Check [FIELD_MAP] and the '
                "source/citation data before running MAKE_CHANGES again. "
                F"Details: {exc}") from exc

    for srcTuple in srcTuples:
        reportF.write(
            '=====================================================\n')
        reportF.write(str(srcTuple[0]) + "    " + srcTuple[1] + '\n')
        convert_source(reportF, dbConnection, srcTuple[0], newTemplateID,
                       field_mapping_source, field_mapping_citation, config)
    return


# ===================================================DIV60==
def convert_source(reportF, dbConnection, srcID, newTemplateID,
                   field_mapping_source, field_mapping_citation, config):

    root_element = get_root_element(dbConnection, SourceID=srcID)

    adjust_xml_fields(field_mapping_source, root_element)

    if G_DEBUG:
        print("source XML NEW START ============================")
        ET.indent(root_element)
        ET.dump(root_element)
        print("source XML NEW END ==============================")

    # deal with this source's citations
    for citationTuple in get_citations_of_source(dbConnection, srcID):
        reportF.write(
            F'   "{citationTuple[0]}"    {citationTuple[1][:70]}\n')
        convert_citation(
            citationTuple[0], field_mapping_citation, config, dbConnection)
        # end loop for citations

    # Update the source with new XML and new templateID
    newSrcFields = ET.tostring(root_element, encoding="unicode")
    SqlStmt_src_w = """
UPDATE SourceTable
    SET Fields = ?, TemplateID = ?
WHERE SourceID = ?;
"""
    dbConnection.execute(SqlStmt_src_w, (newSrcFields, newTemplateID, srcID))

    return


# ===================================================DIV60==
def convert_citation(citation_ID, field_mapping_citation, config, dbConnection):

    root_element = get_root_element(dbConnection, None, citation_ID)

    if G_DEBUG:
        print("citation XML OLD START ============================")
        ET.indent(root_element)
        ET.dump(root_element)
        print("citation XML OLD END ==============================")

    adjust_xml_fields(field_mapping_citation, root_element)

    if G_DEBUG:
        print("citation XML NEW START ============================")
        ET.indent(root_element)
        ET.dump(root_element)
        print("citation XML NEW END ==============================")

    newCitFields = ET.tostring(root_element, encoding="unicode")
    # Update the citation with new XML and new templateID
    SqlStmt = """
UPDATE CitationTable
    SET Fields = ?
WHERE CitationID = ?;
"""
    dbConnection.execute(SqlStmt, (newCitFields, citation_ID))
    return


# ===================================================DIV60==
def adjust_xml_fields(field_mapping, root_element):

    fields_element = root_element.find(".//Fields")
    # change fields in XML as per mapping:
    for transform in field_mapping:
        # transform[0] is the From, transform[1] is the To.
        if transform[0] == transform[1]:
            continue
        if transform[0] == "NULL":
            # check whether transform[1] already exists as a Name
            if root_element.find("Fields/Field[Name='" + transform[1] + "']") == None:
                # if it does not exist, create it
                create_empty_field(transform[1], fields_element)
            else:
                raise RMc.RM_Py_Exception(
                    "Tried to create duplicate Name in XML. NULL on left")
            continue

        # for each existing field in the XML...
        fields_in_xml = fields_element.findall('.//Field')
        for eachField in fields_in_xml:
            current_xml_field_name = eachField.find('Name').text
            if current_xml_field_name != transform[0]:
                # not the relevant XML field, continue with the next
                continue
            # found the xml field for the From field of the transform  under consideration
            # now check if transform 1 (To field) is null (already checked for transform 0 is null)
            if transform[1] == "NULL":
                # delete the field
                root_element.find(".//Fields").remove(eachField)
                break
            # Do the rename, but first check for existing field with that name
            # xpath search Fields/Field[Name='name of transform1']
            field_names_transform1 = root_element.find(
                "Fields/Field[Name='" + transform[1] + "']")
            if field_names_transform1 == None:
                # target doesn't exist, so rename source to the target name
                eachField.find('Name').text = transform[1]
                break
            else:
                raise RMc.RM_Py_Exception(
                    "Tried to create duplicate Name in XML.")
        # end of for eachField loop
    # end of for each transform loop

    # After all transforms done, *now* deal with XML that is missing a name/value element
    # For now, make it a requirement that all fields in new template be
    # included as destinations in field mapping if they are to be fixed
    for transform in field_mapping:
        if transform[1] == "NULL":
            continue
        # check whether transform[1] already exists as a Name
        if root_element.find("Fields/Field[Name='" + transform[1] + "']") == None:
            # if it does not exist, create it
            create_empty_field(transform[1], fields_element)


# ===================================================DIV60==
def create_empty_field(name_to_use, fields):

    # create a new field with name_to_use and empty value, in the fields element.
    newPair = ET.SubElement(fields, "Field")
    ET.SubElement(newPair, "Name").text = name_to_use
    ET.SubElement(newPair, "Value")


# ===================================================DIV60==
def empty_citation_name(CitationID, dbConnection):
    SqlStmt = """
UPDATE CitationTable
    SET CitationName = ''
WHERE CitationID = ?;
"""
    cur=dbConnection.cursor()
    cur.execute(SqlStmt, (CitationID,))


# ===================================================DIV60==
def get_root_element(dbConnection, SourceID=None, CitationID=None):

    # Get the Table.Fields BLOB from the ID to extract its data
    if SourceID is not None:
        ID=SourceID
        SqlStmt= """
SELECT Fields
FROM SourceTable
WHERE SourceID = ?;
"""
    elif CitationID is not None:
        ID=CitationID
        SqlStmt= """
SELECT Fields
FROM CitationTable
WHERE CitationID = ?;
"""
    else:
        raise RMc.RM_Py_Exception("ERROR internal: both inputs None")

    cur=dbConnection.cursor()
    cur.execute(SqlStmt, (ID,))
    xml_text=cur.fetchone()[0]
    if type(xml_text) is not str:
        xml_text=xml_text.decode('utf-8')

    # test for and "fix" old style XML no longer used in RMv>=8
    xml_real_start_string="<Root"
    root_location=xml_text.find(xml_real_start_string)
    xml_text=xml_text[root_location::]

    # Extraneous characters are not read into DOM or written back
    # Read into DOM and parse for needed values
    root_element=ET.fromstring(xml_text)
    fields_element=root_element.find(".//Fields")

    # Fix XML that is missing the Fields element
    if fields_element == None:
        ET.SubElement(root_element, "Fields")

    return root_element


# ===================================================DIV60==
def get_citations_of_source(dbConnection, oldSourceID):

    # get citations for oldSourceID
    SqlStmt= """
SELECT CitationID, CitationName
FROM CitationTable
WHERE SourceID = ?;
"""
    cur=dbConnection.cursor()
    cur.execute(SqlStmt, (oldSourceID,))
    return cur.fetchall()


# ===================================================DIV60==
def parse_field_mapping(in_str):

    # convert string to list of lists (of 3 strings)
    in_str=in_str.strip()
    list_of_lines=in_str.splitlines()
    list_of_lists=[]
    for each_line in list_of_lines:
        if not each_line.strip():
            continue
        item_set=list(each_line.split(sep='>'))
        item_set=[x.strip() for x in item_set]
        item_set=[x.strip('"') for x in item_set]
        list_of_lists.append(item_set)
    return list_of_lists


# ===================================================DIV60==
def get_list_of_rows(dbConnection, SqlStmt):

    # SqlStmt should return a set of single values
    cur=dbConnection.cursor()
    cur.execute(SqlStmt)

    result=[]
    for t in cur:
        for x in t:
            result.append(x)
    return result


# ===================================================DIV60==
def check_source_templates(reportF, dbConnection, oldTemplateName, newTemplateName):

    if newTemplateName == oldTemplateName:
        reportF.write("The old and new template names must be different.")
        return False

    IDs=[]
    IDs=get_src_template_IDrows(dbConnection, oldTemplateName)
    if len(IDs) == 0:
        reportF.write(
            F'Could not find a SourceTemplate named: "{oldTemplateName}". '
            "Check TEMPLATE_OLD in [SOURCE_TEMPLATES].")
        return False
    if len(IDs) > 1:
        reportF.write(
            F'"{oldTemplateName}" is not a unique name. Edit the name in '
            "RootsMagic and try again.")
        return False
    reportF.write(F'"{oldTemplateName}" checks out OK\n')

    IDs=get_src_template_IDrows(dbConnection, newTemplateName)
    if len(IDs) == 0:
        reportF.write(
            F'Could not find a SourceTemplate named: "{newTemplateName}". '
            "Check TEMPLATE_NEW in [SOURCE_TEMPLATES].")
        return False
    if len(IDs) > 1:
        reportF.write(
            F'"{newTemplateName}" is not a unique name. Edit the name in '
            "RootsMagic and try again.")
        return False
    if IDs[0][0] == get_src_template_IDrows(
            dbConnection, oldTemplateName)[0][0]:
        reportF.write(
            "TEMPLATE_OLD and TEMPLATE_NEW resolve to the same source template. "
            "Choose two different templates.")
        return False
    reportF.write(F'"{newTemplateName}" checks out OK\n')

    return True


# ===================================================DIV60==
def get_src_template_IDrows(dbConnection, TemplateName):

    SqlStmt= """
SELECT TemplateID
FROM SourceTemplateTable
WHERE Name COLLATE NOCASE = ?;
"""
    cur=dbConnection.execute(SqlStmt, (TemplateName,))
    rows=[]
    rows=cur.fetchall()
    return rows


# ===================================================DIV60==
def get_unique_template_id(dbConnection, template_name):

    template_rows = get_src_template_IDrows(dbConnection, template_name)
    if not template_rows:
        raise RMc.RM_Py_Exception(
            F'Could not find a SourceTemplate named: "{template_name}". '
            "Check [SOURCE_TEMPLATES] in the configuration file.")
    if len(template_rows) > 1:
        raise RMc.RM_Py_Exception(
            F'"{template_name}" is not a unique name. Edit the name in '
            "RootsMagic and try again.")
    return template_rows[0][0]


# ===================================================DIV60==
def dump_src_template_fields(reportF, dbConnection, TemplateID, field_list,
                             location_width, type_width):

    if not field_list:
        row = dbConnection.execute(
            "SELECT Name FROM SourceTemplateTable WHERE TemplateID = ?",
            (TemplateID,)).fetchone()
        template_name = row[0] if row else F"Template ID {TemplateID}"
        reportF.write(F'{template_name}\n(no fields defined)\n\n')
        return
    reportF.write(field_list[0][0] + '\n')
    for item in field_list:
        reportF.write(
            F'{item[1]:<{location_width}}   '
            F'{item[2]:<{type_width}}   "{item[3]}"\n')
    reportF.write('\n\n')

    for item in field_list:
        if item[3].count(" ") != 0:
            reportF.write("NOTE: At least one field name above has leading, trailing"
                          " or embedded whitespace !! See ReadMe file for help.")
            reportF.write('\n\n')
            break
    return


# ===================================================DIV60==
def get_list_src_template_fields(TemplateID, dbConnection):

    SqlStmt= """
SELECT FieldDefs, Name
FROM SourceTemplateTable
WHERE TemplateID = ?;
"""
    cur=dbConnection.cursor()
    cur.execute(SqlStmt, (TemplateID,))
    textTuple=cur.fetchone()
    newRoot=ET.fromstring(textTuple[0].decode())
    st_name=textTuple[1]
    field_list=[]

    fieldItr=newRoot.findall(".Fields/Field")
    for item in fieldItr:
        if "True" == item.find("CitationField").text:
            fieldLoc="citation"
        else:
            fieldLoc="source"
        field_list.append(
            (st_name, fieldLoc, item.find("Type").text, item.find("FieldName").text)
        )

    return field_list


# ===================================================DIV60==
def get_selected_sources(reportF, dbConnection, oldTemplateID, SourceNamesLike):

    SqlStmt= """
SELECT st.SourceID, st.Name
FROM SourceTable st
JOIN SourceTemplateTable stt ON st.TemplateID = stt.TemplateID
WHERE st.TemplateID = ? AND st.Name COLLATE NOCASE LIKE ?;
"""
    cur=dbConnection.cursor()
    cur.execute(SqlStmt, (oldTemplateID, SourceNamesLike))
    srcTuples=cur.fetchall()
    if len(srcTuples) == 0:
        raise RMc.RM_Py_Exception(
            "No sources found with specified search criteria.\n")
    return srcTuples


# ===================================================DIV60==
# Call the "main" function
if __name__ == '__main__':
    main()

# ===================================================DIV60==
