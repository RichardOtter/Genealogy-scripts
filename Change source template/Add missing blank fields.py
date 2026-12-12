import sqlite3
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path


DATABASE_PATH = Path(__file__).resolve().parent / "DB" / "TEST-One-off.rmtree"
RMNOCASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "SQLite extensions" / "RMNOCASE" / "RMNOCASE_surrogate.dll"
)
SOURCE_NAMES = [
    "RR Endres, Herbert -e1993",
    "RR Familien und Generationen Stammbuch Simonsberg",
    "RR Felton, Halemoon S   Felton Family -e1993",
    "RR Gesellschaft für Familienforschung in Franken ++fix",
    "RR Saito, Ethel 2003-06-19",
]
#OR
#SOURCE_NAMES = []
# to repair all sources



def template_citation_field_names(field_defs_xml) -> list[str]:
    if not field_defs_xml:
        return []
    root = ET.fromstring(field_defs_xml)
    names = []
    for field in root.findall("./Fields/Field"):
        name = field.findtext("FieldName")
        if name and (field.findtext("CitationField") or "").casefold() in ("true", "1"):
            names.append(name)
    return names


def add_missing_fields(connection: sqlite3.Connection) -> None:
    total_updated = 0
    sources = []
    if SOURCE_NAMES:
        for source_name in SOURCE_NAMES:
            source_rows = connection.execute(
                "SELECT s.SourceID, st.FieldDefs FROM SourceTable s "
                "JOIN SourceTemplateTable st ON st.TemplateID = s.TemplateID "
                "WHERE s.Name COLLATE BINARY = ?",
                (source_name,),
            ).fetchall()
            if len(source_rows) != 1:
                print(f"SKIPPED source {source_name!r}: found {len(source_rows)} template-based match(es).")
                continue
            sources.append((source_name, *source_rows[0]))
    else:
        # Empty SOURCE_NAMES: check every template-based source
        sources = connection.execute(
            "SELECT s.Name, s.SourceID, st.FieldDefs FROM SourceTable s "
            "JOIN SourceTemplateTable st ON st.TemplateID = s.TemplateID "
            "ORDER BY s.Name COLLATE BINARY"
        ).fetchall()

    for source_name, source_id, field_defs_xml in sources:
        field_names = template_citation_field_names(field_defs_xml)

        citations = connection.execute(
            "SELECT CitationID, Fields FROM CitationTable WHERE SourceID = ?",
            (source_id,),
        ).fetchall()

        source_updated = 0
        for citation_id, fields_xml in citations:
            root = ET.fromstring(fields_xml) if fields_xml else ET.Element("Root")
            fields = root.find("Fields")
            if fields is None:
                fields = ET.SubElement(root, "Fields")

            existing = {}
            for field in fields.findall("Field"):
                name = field.findtext("Name")
                if name:
                    existing[name.casefold()] = field

            added = []
            for name in field_names:
                field = existing.get(name.casefold())
                if field is None:
                    field = ET.SubElement(fields, "Field")
                    ET.SubElement(field, "Name").text = name
                    ET.SubElement(field, "Value")
                    added.append(name)
                elif field.find("Value") is None:
                    ET.SubElement(field, "Value")
                    added.append(name)

            if added:
                connection.execute(
                    "UPDATE CitationTable SET Fields = ? WHERE CitationID = ?",
                    (ET.tostring(root, encoding="utf-8"), citation_id),
                )
                source_updated += 1
                print(f"  Citation {citation_id}: added {', '.join(added)}")

        if source_updated or SOURCE_NAMES:
            print(f"{source_name}: updated {source_updated} of {len(citations)} citation(s).")
        total_updated += source_updated
    print(f"Total citations updated: {total_updated}.")


def main() -> None:
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        connection.enable_load_extension(True)
        connection.load_extension(str(RMNOCASE_PATH))
        connection.enable_load_extension(False)
        with connection:
            add_missing_fields(connection)


if __name__ == "__main__":
    main()
