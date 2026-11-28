"""CSV building that is safe to open in a spreadsheet.

Free text (borrower names, notes) is typed by users, and a cell that starts with = + - @ or a control character can
run as a formula when the file is opened in Excel or Sheets. Text cells like that are prefixed with an apostrophe.
Numbers and dates are written as they are, so a negative amount stays a number.
"""
import csv
import io
from datetime import date, datetime
from decimal import Decimal

DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r", "\n")
BOM = "﻿"  # lets Excel read UTF-8 (names with å, ä, ö) correctly


def safe_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return "'" + value if value.startswith(DANGEROUS_START) else value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def to_csv(header: list[str], rows: list[list]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(header)
    for row in rows:
        w.writerow([safe_cell(c) for c in row])
    return BOM + out.getvalue()
