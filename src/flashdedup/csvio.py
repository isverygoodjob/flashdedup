"""CSV input/output for news items.

Many wires and spreadsheets export flashes as CSV rather than JSONL.
:func:`parse_csv` turns CSV text (first row = header, e.g.
``title,time,source,url``) into the same item dicts the rest of the
package uses; :func:`dump_csv` writes items back out, taking the
union of keys across items (in first-seen order) as the header.

All parsed values are strings, exactly as they appear in the file;
timestamp conversion and deduplication work on them unchanged.
Malformed input raises :class:`ValueError` with the offending line
number instead of silently dropping or inventing fields.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable, Mapping
from typing import Any

__all__ = ["dump_csv", "parse_csv"]


def parse_csv(text: str) -> list[dict[str, Any]]:
    """Parse CSV *text* with a header row into a list of item dicts.

    Raises :class:`ValueError` if the input is empty, the header row
    has blank or duplicate column names, or a data row has more
    fields than the header.  Rows with fewer fields get empty
    strings for the missing columns, and fully blank lines are
    skipped.
    """
    if text.startswith("\ufeff"):  # tolerate a UTF-8 BOM from Excel
        text = text[1:]
    reader = csv.DictReader(io.StringIO(text))
    fieldnames = reader.fieldnames
    if not fieldnames:
        raise ValueError("CSV input is empty: expected a header row")
    if any(not name or not name.strip() for name in fieldnames):
        raise ValueError("CSV header contains a blank column name")
    if len(set(fieldnames)) != len(fieldnames):
        raise ValueError("CSV header contains duplicate column names")

    items: list[dict[str, Any]] = []
    for row in reader:
        if None in row:  # more fields than the header declares
            raise ValueError(
                f"line {reader.line_num}: expected {len(fieldnames)} "
                f"fields, got more"
            )
        if all(value in (None, "") for value in row.values()):
            continue  # blank line
        items.append(
            {name: (row[name] if row[name] is not None else "")
             for name in fieldnames}
        )
    return items


def dump_csv(items: Iterable[Mapping[str, Any]]) -> str:
    """Serialise *items* to CSV text with a header row.

    The header is the union of item keys in first-seen order, so an
    added field such as ``time_local`` appears as its own column.
    ``None`` becomes an empty cell; nested lists/dicts are written
    as JSON so no data is silently lost.  An empty *items* yields
    an empty string (there is no header to write).
    """
    rows = list(items)
    if not rows:
        return ""
    fieldnames: list[str] = []
    for row in rows:
        for name in row:
            if name not in fieldnames:
                fieldnames.append(name)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {name: _cell(row.get(name)) for name in fieldnames}
        )
    return buffer.getvalue()


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)
