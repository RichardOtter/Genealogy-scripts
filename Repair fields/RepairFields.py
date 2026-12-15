import sys
from pathlib import Path

sys.path.append(str(Path.resolve(Path(__file__).resolve().parent / '../RMpy package')))

import RMpy.common as RMc  # noqa #type: ignore
import RMpy.launcher  # noqa #type: ignore

import re
import xml.etree.ElementTree as ET


def main():
    utility_info = {
        "utility_name": "RepairFields",
        "utility_version": "UTILITY_VERSION_NUMBER_RM_UTILS_OVERRIDE",
        "config_file_name": "RM-Python-config.ini",
        "script_path": Path(__file__).parent,
        "run_features_function": run_repair_fields,
        "allow_db_changes": True,
        "RMNOCASE_required": False,
        "RMNOCASE_optional": False,
        "RegExp_required": False,
        "RegExp_optional": False,
    }
    return RMpy.launcher.launcher(utility_info)


def run_repair_fields(config, db_connection, report_file):
    make_changes = RMc.get_bool_option(config, "REPAIR_FIELDS", "MAKE_CHANGES")
    report_file.write(f"Mode: {'update database' if make_changes else 'preview only'}\n\n")

    sources = db_connection.execute(
        "SELECT CASE WHEN s.TemplateID = 0 THEN 'FREE-FORM SOURCE (No Template)' "
        "ELSE st.Name END AS TemplateName, s.Name, s.SourceID, s.TemplateID, "
        "s.Fields, st.FieldDefs FROM SourceTable s "
        "LEFT JOIN SourceTemplateTable st ON st.TemplateID = s.TemplateID "
        "WHERE s.TemplateID = 0 OR st.TemplateID IS NOT NULL "
        "ORDER BY TemplateName COLLATE BINARY, s.Name COLLATE BINARY, s.SourceID"
    ).fetchall()

    source_count = 0
    citation_count = 0
    current_template = object()
    for template_name, source_name, source_id, template_id, source_xml, field_defs_xml in sources:
        entries = []
        context = (
            f"Source template: {template_name} (TemplateID {template_id})\n"
            f"Source: {source_name} (SourceID {source_id})"
        )
        if template_id == 0:
            citation_fields = ["Page"]
        else:
            source_fields, citation_fields = process_xml(
                template_field_names, field_defs_xml, report_file,
                f"{context}\nXML: source template FieldDefs")
            repaired_xml, added, extra, replacements = process_xml(
                repair_xml_fields, source_xml, report_file,
                f"{context}\nXML: source Fields", source_fields)
            if added or replacements:
                if make_changes:
                    db_connection.execute(
                        "UPDATE SourceTable SET Fields = ? WHERE SourceID = ?",
                        (repaired_xml, source_id),
                    )
                source_count += 1
            if added:
                entries.append(f"  Missing source fields: {', '.join(added)}\n")
            if replacements:
                action = "replaced" if make_changes else "to replace"
                entries.append(
                    f"  Source invalid XML characters {action}: "
                    f"{format_replacements(replacements)}\n")
            if extra:
                entries.append(f"  Extra source fields: {', '.join(extra)}\n")

        citations = db_connection.execute(
            "SELECT CitationID, Fields FROM CitationTable WHERE SourceID = ? "
            "ORDER BY CitationID",
            (source_id,),
        ).fetchall()
        for citation_id, fields_xml in citations:
            repaired_xml, added, extra, replacements = process_xml(
                repair_xml_fields, fields_xml, report_file,
                f"{context}\nCitationID: {citation_id}\nXML: citation Fields", citation_fields)
            if added or replacements:
                if make_changes:
                    db_connection.execute(
                        "UPDATE CitationTable SET Fields = ? WHERE CitationID = ?",
                        (repaired_xml, citation_id),
                    )
                citation_count += 1
            if added:
                entries.append(f"  CitationID {citation_id} missing fields: {', '.join(added)}\n")
            if replacements:
                action = "replaced" if make_changes else "to replace"
                entries.append(
                    f"  CitationID {citation_id} invalid XML characters {action}: "
                    f"{format_replacements(replacements)}\n")
            if extra:
                entries.append(f"  CitationID {citation_id} extra fields: {', '.join(extra)}\n")

        if entries:
            template_key = (template_name, template_id)
            if template_key != current_template:
                report_file.write(
                    f"\n--- Source Template Name: {template_name} (TemplateID {template_id}) ---\n"
                )
                current_template = template_key
            report_file.write(f"\n-- Source Name: {source_name} (SourceID {source_id})\n")
            report_file.writelines(entries)

    action = "updated" if make_changes else "needing repair"
    report_file.write(
        f"\nSources {action}: {source_count}.\n"
        f"Citations {action}: {citation_count}.\n"
    )
    return 0


def process_xml(processor, xml, report_file, context, *args):
    try:
        return processor(xml, *args)
    except (ET.ParseError, UnicodeEncodeError) as exc:
        raw_xml = xml.decode("utf-8", errors="backslashreplace") if isinstance(xml, bytes) else xml
        if isinstance(raw_xml, str):
            raw_xml = raw_xml.encode("utf-8", errors="backslashreplace").decode("utf-8")
        report_file.write(
            f"\nERROR: Malformed XML: {exc}\n{context}\n"
            f"Raw XML:\n{raw_xml}\n"
            "Processing stopped; no database changes will be committed.\n"
        )
        raise


def template_field_names(field_defs_xml):
    source_names = []
    citation_names = []
    if field_defs_xml:
        root = ET.fromstring(field_defs_xml)
        for field in root.findall("./Fields/Field"):
            name = field.findtext("FieldName")
            if name:
                is_citation = (field.findtext("CitationField") or "").casefold() in ("true", "1")
                (citation_names if is_citation else source_names).append(name)
    return source_names, citation_names


def repair_xml_fields(fields_xml, field_names):
    replacements = {}
    try:
        root = ET.fromstring(fields_xml) if fields_xml else ET.Element("Root")
    except (ET.ParseError, UnicodeEncodeError) as original_error:
        try:
            repaired_input, replacements = replace_invalid_xml_characters(fields_xml)
        except UnicodeDecodeError:
            raise original_error
        if not replacements:
            raise
        try:
            root = ET.fromstring(repaired_input)
        except ET.ParseError:
            raise original_error
        fields_xml = repaired_input
    fields = root.find("Fields")
    if fields is None:
        fields = ET.SubElement(root, "Fields")

    defined_names = {name.casefold() for name in field_names}
    existing = {}
    extra = []
    for field in fields.findall("Field"):
        name = field.findtext("Name")
        if name:
            existing[name.casefold()] = field
            if name.casefold() not in defined_names:
                extra.append(repr(name))
        else:
            extra.append("<unnamed>")

    added = []
    for name in field_names:
        field = existing.get(name.casefold())
        if field is None:
            field = ET.SubElement(fields, "Field")
            ET.SubElement(field, "Name").text = name
            ET.SubElement(field, "Value")
            existing[name.casefold()] = field
            added.append(name)
        elif field.find("Value") is None:
            ET.SubElement(field, "Value")
            added.append(name)

    repaired_xml = ET.tostring(root, encoding="utf-8") if added else fields_xml
    return repaired_xml, added, extra, replacements


def replace_invalid_xml_characters(xml):
    encodings = (
        (b"\x00\x00\xfe\xff", "utf-32-be"),
        (b"\xff\xfe\x00\x00", "utf-32-le"),
        (b"\x00\x00\x00<", "utf-32-be"),
        (b"<\x00\x00\x00", "utf-32-le"),
        (b"\xfe\xff", "utf-16-be"),
        (b"\xff\xfe", "utf-16-le"),
        (b"\x00<", "utf-16-be"),
        (b"<\x00", "utf-16-le"),
    )
    encoding = None
    if isinstance(xml, bytes):
        encoding = next((name for prefix, name in encodings if xml.startswith(prefix)), None)
        if encoding is None:
            declaration = re.match(
                br"""(?:\xef\xbb\xbf)?<\?xml\s+[^?]*?\bencoding\s*=\s*(['"])([A-Za-z][A-Za-z0-9._-]*)\1""",
                xml, re.IGNORECASE)
            encoding = declaration.group(2).decode("ascii") if declaration else "utf-8"
        text = xml.decode(encoding)
    else:
        text = xml

    replacements = {}
    result = []
    for char in text:
        code = ord(char)
        if (code < 0x20 and code not in (0x09, 0x0A, 0x0D)
                or 0xD800 <= code <= 0xDFFF or code in (0xFFFE, 0xFFFF)):
            replacements[code] = replacements.get(code, 0) + 1
            result.append(replacement_label(code))
        else:
            result.append(char)
    if not replacements:
        return xml, replacements

    repaired = "".join(result)
    if encoding is None:
        return repaired, replacements
    try:
        return repaired.encode(encoding), replacements
    except UnicodeEncodeError:
        repaired, count = re.subn(
            r"""(<\?xml\s+[^?]*?\bencoding\s*=\s*['"])[A-Za-z][A-Za-z0-9._-]*(['"])""",
            r"\g<1>UTF-8\2", repaired, count=1, flags=re.IGNORECASE)
        if count != 1:
            raise
        return repaired.encode("utf-8"), replacements


def replacement_label(code):
    return chr(0x2400 + code) if code < 0x20 else f"[U+{code:04X}]"


def format_replacements(replacements):
    return ", ".join(
        f"U+{code:04X} -> {replacement_label(code)} ({count})"
        for code, count in sorted(replacements.items()))



if __name__ == "__main__":
    main()
