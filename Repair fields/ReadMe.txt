RepairFields

Back up the RootsMagic database before making changes and close RootsMagic
while running this utility. Consider testing on a copy of the database first.

Edit RM-Python-config.ini and set DB_PATH to the database and configure the
report path and display app. No SQLite extensions are required.
Paths are relative to the app folder. An alternative configuration file can
be supplied as the sole command-line argument, as with CitationNameUpdater.
REPORT_FILENAME_TIMESTAMP is optional and defaults to off when omitted.
When off, each run overwrites the report at REPORT_FILE_PATH; set it to on
to append a timestamp to the report filename.

All sources with a matching template and their citations are checked.
Free-form sources are also checked: their source fields must include Footnote,
ShortFootnote, and Bibliography, and their citations must have a Page field.
Any other source or citation fields are reported.

Run RepairFields.py with MAKE_CHANGES = off to preview the repairs in the
report. Set MAKE_CHANGES = on and run it again to apply them. The utility
adds missing source and citation fields defined by the source template and
adds missing Value elements, leaving existing values intact. Fields not
defined for that record type in its template are listed in the report, but
not removed. Field names are compared without regard to case. Disallowed
literal XML control characters in source or citation fields are replaced
with Unicode control pictures (for example U+000C becomes U+240C, shown as
an FF symbol). Disallowed characters without a control picture are replaced
with labels such as [U+FFFE]. The report lists each replacement; preview
does not change the database. Some fonts may not display control pictures.
Other invalid XML, including invalid character references or encodings,
is written to the report with its source template and source or citation
details. Processing stops at the first remaining invalid XML, and no database
changes are committed. Report entries identify
the template, source and citation by their IDs and are ordered by source
template name, source name, and citation ID. Free-form sources use
TemplateID 0.

XML formatting

When a missing Field or Value is added, the XML is rewritten in UTF-8
without a byte-order mark (BOM), XML declaration, or trailing line feed.
If only invalid characters are replaced, the original format is generally
retained; an encoding may be changed to UTF-8 if needed for the replacement
characters. XML requiring no repairs is left unchanged.
