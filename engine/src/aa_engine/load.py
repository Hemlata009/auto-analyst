"""Open an uploaded file safely: inspect it, load it as raw text, and join two tables."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Literal

import pandas as pd

from .errors import LoadError
from .types import Change

MAX_BYTES = 100 * 1024 * 1024
_SNIFF_BYTES = 64 * 1024
_JUNK = re.compile(r"^\s*(?:(?:grand total|sub-?total|total)\b|notes?:|data as of\b)", re.I)
_SUFFIX = {".csv": "csv", ".txt": "csv", ".tsv": "csv", ".xlsx": "xlsx", ".xlsm": "xlsx", ".xls": "xls"}


@dataclass
class FileInfo:
    path: Path
    kind: Literal["csv", "xlsx", "xls"]
    sheets: list[str]
    sheet: str | None
    encoding: str | None
    delimiter: str | None
    header_row: int
    title_rows: int
    junk_rows: list[int] = field(default_factory=list)
    junk_reason: str | None = None


# ---------- reading raw rows ----------

def _kind(path: Path) -> str:
    kind = _SUFFIX.get(path.suffix.lower())
    if kind is None:
        raise LoadError("unsupported_type", "This file type is not supported. Please upload a CSV or Excel (.xlsx or .xls) file.")
    return kind


def _check_password(path: Path) -> None:
    import msoffcrypto
    try:
        with open(path, "rb") as f:
            locked = msoffcrypto.OfficeFile(f).is_encrypted()
    except Exception:
        raise LoadError("corrupt", "We could not open this Excel file. It may be damaged. Please re-save it from Excel and upload again.")
    if locked:
        raise LoadError("password_protected", "This file is password-protected. Please remove the password in Excel (File > Info > Protect Workbook) and upload it again.")


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.isoformat(sep=" ") if (v.hour or v.minute or v.second) else v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, time):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _detect_encoding(path: Path) -> str | None:
    from charset_normalizer import from_path
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    best = from_path(path).best()
    return best.encoding if best else None


def _detect_delimiter(text: str) -> str:
    import clevercsv
    try:
        d = clevercsv.Sniffer().sniff(text[:_SNIFF_BYTES])
        return d.delimiter or ","
    except Exception:
        return ","


def _sheet_names(path: Path, kind: str) -> list[str]:
    try:
        if kind == "xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True)
            try:
                return list(wb.sheetnames)
            finally:
                wb.close()
        import xlrd
        return xlrd.open_workbook(path).sheet_names()
    except LoadError:
        raise
    except Exception:
        raise LoadError("corrupt", "We could not open this Excel file. It may be damaged. Please re-save it from Excel and upload again.")


def _read_rows(path: Path, kind: str, sheet: str | None, encoding: str | None, delimiter: str | None) -> list[list[str]]:
    if kind == "csv":
        text = path.read_bytes().decode(encoding or "utf-8", errors="replace")
        return [list(r) for r in csv.reader(text.splitlines(), delimiter=delimiter or ",")]
    try:
        if kind == "xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True, data_only=True)
            try:
                ws = wb[sheet] if sheet else wb.worksheets[0]
                return [[_text(c) for c in row] for row in ws.iter_rows(values_only=True)]
            finally:
                wb.close()
        import xlrd
        wb = xlrd.open_workbook(path)
        ws = wb.sheet_by_name(sheet) if sheet else wb.sheet_by_index(0)
        rows = []
        for r in range(ws.nrows):
            row = []
            for c in range(ws.ncols):
                cell = ws.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    row.append(_text(xlrd.xldate.xldate_as_datetime(cell.value, wb.datemode)))
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    row.append("")
                else:
                    row.append(_text(cell.value))
            rows.append(row)
        return rows
    except Exception:
        raise LoadError("corrupt", "We could not read the data in this file. It may be damaged. Please re-save it and upload again.")


# ---------- header / junk detection (our own logic) ----------

def _nonempty(row: list[str]) -> list[str]:
    return [c for c in row if c.strip()]


def _is_number(s: str) -> bool:
    try:
        float(s.replace(",", "").strip())
        return True
    except ValueError:
        return False


def _is_junk(row: list[str]) -> bool:
    cells = _nonempty(row)
    return not cells or bool(_JUNK.match(cells[0]))


def _find_header(rows: list[list[str]]) -> int:
    window = rows[:50]
    widest = max((len(_nonempty(r)) for r in window), default=0)
    for i, r in enumerate(window):
        cells = _nonempty(r)
        if not cells or _is_junk(r) or len(cells) < 0.6 * widest:
            continue
        texty = sum(1 for c in cells if not _is_number(c) and len(c) <= 60)
        if texty < 0.8 * len(cells):
            continue
        if any(not _is_junk(x) for x in rows[i + 1:]):
            return i
    raise LoadError("no_rows", "We found column names but no data rows underneath them. Please check the file has data and upload again.")


def inspect_file(path: Path, sheet: str | None = None) -> FileInfo:
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise LoadError("too_large", "This file is bigger than 100 MB. Please upload a smaller file, for example one month of data at a time.")
    kind = _kind(path)
    if path.stat().st_size == 0:
        raise LoadError("empty", "This file is empty. Please upload a file that has your data in it.")
    sheets: list[str] = []
    encoding = delimiter = None
    if kind == "csv":
        encoding = _detect_encoding(path)
        text = path.read_bytes()[: _SNIFF_BYTES * 2].decode(encoding or "utf-8", errors="replace")
        delimiter = _detect_delimiter(text)
    else:
        _check_password(path)
        sheets = _sheet_names(path, kind)
        if sheet is not None and sheet not in sheets:
            raise LoadError("corrupt", f"We could not find a sheet called '{sheet}' in this file. Please pick one of: {', '.join(sheets)}.")
        sheet = sheet or (sheets[0] if sheets else None)
    rows = _read_rows(path, kind, sheet, encoding, delimiter)
    if not any(_nonempty(r) for r in rows):
        raise LoadError("empty", "This file has no values in it. Please upload a file that has your data in it.")
    h = _find_header(rows)
    junk = [i for i in range(h + 1, len(rows)) if _is_junk(rows[i])]
    reason = "empty rows and total/notes rows" if junk else None
    return FileInfo(path, kind, sheets, sheet, encoding, delimiter, h, h, junk, reason)  # type: ignore[arg-type]


# ---------- loading ----------

def _clean_headers(header: list[str]) -> tuple[list[str], list[Change]]:
    out: list[str] = []
    changes: list[Change] = []
    seen: dict[str, int] = {}
    for n, raw in enumerate(header, start=1):
        name = raw.strip()
        if not name:
            name = f"column_{n}"
            changes.append(Change(stage="upload", kind="fix", text=f"Column {n} had no name, so we called it '{name}'.", column=name))
        elif name in seen:
            seen[name] += 1
            new = f"{name}_{seen[name]}"
            changes.append(Change(stage="upload", kind="fix", text=f"The name '{name}' was used twice, so the second one is now '{new}'.", column=new))
            name = new
        else:
            seen[name] = 1
        out.append(name)
    return out, changes


def load_table(path: Path, sheet: str | None = None, header_row: int | None = None,
               drop_junk: bool = True) -> tuple[pd.DataFrame, list[Change]]:
    path = Path(path)
    info = inspect_file(path, sheet)
    rows = _read_rows(path, info.kind, info.sheet, info.encoding, info.delimiter)
    h = info.header_row if header_row is None else header_row
    changes: list[Change] = []
    if h > 0:
        changes.append(Change(stage="upload", kind="fix", text=f"Skipped {h} title line(s) above the column names."))
    body = rows[h + 1:]
    if drop_junk:
        keep = [r for r in body if not _is_junk(r)]
        dropped = len(body) - len(keep)
        if dropped:
            changes.append(Change(stage="upload", kind="drop", rows_removed=dropped,
                                  text=f"Removed {dropped} empty or total/notes row(s) that are not real data."))
        body = keep
    width = max([len(rows[h])] + [len(r) for r in body if _nonempty(r)])
    header = list(rows[h]) + [""] * (width - len(rows[h]))
    names, ch = _clean_headers(header)
    changes += ch
    data = [(r + [""] * width)[:width] for r in body]
    df = pd.DataFrame(data, columns=names, dtype=str)
    return df, changes


# ---------- joining ----------

def _norm_key(s: pd.Series) -> pd.Series:
    t = s.astype(str).str.strip().str.casefold()
    digits = t.str.fullmatch(r"\d+")
    return t.where(~digits, t.str.lstrip("0").replace("", "0"))


def join_tables(left: pd.DataFrame, right: pd.DataFrame, on: list[str],
                how: Literal["left", "inner"] = "left") -> tuple[pd.DataFrame, list[Change], dict]:
    lk, rk = left.copy(), right.copy()
    lk["__k"] = list(zip(*[_norm_key(left[c]) for c in on]))
    rk["__k"] = list(zip(*[_norm_key(right[c]) for c in on]))
    rcount = rk["__k"].value_counts()
    per_left = lk["__k"].map(rcount).fillna(0).astype(int)
    unmatched = int((per_left == 0).sum())
    multiplied = int((per_left - 1).clip(lower=0).sum())
    match_rate = float((per_left > 0).mean()) if len(left) else 0.0
    merged = lk.merge(rk.drop(columns=on), on="__k", how=how, suffixes=("", "_right"))
    out = merged.drop(columns="__k").reset_index(drop=True)
    stats = {"match_rate": match_rate, "unmatched": unmatched, "rows_multiplied": multiplied}
    changes = [Change(stage="upload", kind="find",
                      text=f"{match_rate:.0%} of the rows in the first file found a match in the second file.")]
    if multiplied > 0:
        changes.append(Change(stage="upload", kind="flag",
                              text=f"Some keys appear more than once in the second file, so {multiplied} rows were repeated."))
    return out, changes, stats
