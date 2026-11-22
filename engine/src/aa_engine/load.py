"""Open an uploaded file safely: inspect it, load it as raw text, and join two tables."""
from __future__ import annotations

import csv
import io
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
_SUFFIX = {".csv": "csv", ".xlsx": "xlsx", ".xls": "xls"}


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
    from msoffcrypto.exceptions import FileFormatError
    try:
        with open(path, "rb") as f:
            locked = msoffcrypto.OfficeFile(f).is_encrypted()
    except FileFormatError:
        return   # not an encrypted container (e.g. a plain .xls); the reader decides if it is damaged
    except Exception:
        raise LoadError("corrupt", "We could not open this Excel file. It may be damaged. Please re-save it from Excel and upload again.")
    if locked:
        raise LoadError("password_protected", "This file is password-protected. Please remove the password in Excel (File > Info > Protect Workbook) and upload it again.")


def _text(v, st: dict | None = None) -> str:
    st = st if st is not None else {}
    if v is None:
        return ""
    if isinstance(v, datetime):
        st["dates"] = st.get("dates", 0) + 1
        return v.isoformat(sep=" ") if (v.hour or v.minute or v.second) else v.date().isoformat()
    if isinstance(v, date):
        st["dates"] = st.get("dates", 0) + 1
        return v.isoformat()
    if isinstance(v, time):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        st["ints"] = st.get("ints", 0) + 1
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


def _read_rows(path: Path, kind: str, sheet: str | None, encoding: str | None, delimiter: str | None,
               st: dict | None = None) -> list[list[str]]:
    st = st if st is not None else {}
    if kind == "csv":
        raw = path.read_bytes()
        try:
            text = raw.decode(encoding or "utf-8")
        except UnicodeDecodeError:
            text = raw.decode(encoding or "utf-8", errors="replace")
            st["replaced"] = text.count("\ufffd")
        # newline="" lets the csv module keep line breaks inside quoted cells (str.splitlines would cut them).
        return [list(r) for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter or ",")]
    try:
        if kind == "xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(path, read_only=True, data_only=True)
            try:
                ws = wb[sheet] if sheet else wb.worksheets[0]
                ws.reset_dimensions()
                return [[_text(c, st) for c in row] for row in ws.iter_rows(values_only=True)]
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
                    row.append(_text(xlrd.xldate.xldate_as_datetime(cell.value, wb.datemode), st))
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    row.append("")
                else:
                    row.append(_text(cell.value, st))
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


def _is_year(s: str) -> bool:
    return s.strip().isdigit() and 1900 <= int(s) <= 2100


def _is_junk(row: list[str]) -> bool:
    """Empty row, or a total/notes row: first cell matches and everything else is empty or a number."""
    cells = _nonempty(row)
    if not cells:
        return True
    return bool(_JUNK.match(cells[0])) and all(_is_number(c) for c in cells[1:])


def _header_cell_ok(c: str) -> bool:
    return len(c) <= 60 and (not _is_number(c) or _is_year(c))


def _find_header(rows: list[list[str]]) -> int:
    window = rows[:50]
    widest = max((len(_nonempty(r)) for r in window if not _is_junk(r)), default=0)

    def has_data_after(i: int) -> bool:
        return any(not _is_junk(x) for x in rows[i + 1:])

    for i, r in enumerate(window):
        cells = _nonempty(r)
        if not cells or _is_junk(r) or len(cells) < 0.6 * widest:
            continue
        if sum(1 for c in cells if _header_cell_ok(c)) >= 0.8 * len(cells) and has_data_after(i):
            return i
    for i, r in enumerate(window):   # fallback: first row of maximal width
        if widest and not _is_junk(r) and len(_nonempty(r)) == widest and has_data_after(i):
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
            raise LoadError("sheet_not_found", f"We could not find a sheet called '{sheet}' in this file. Please pick one of: {', '.join(sheets)}.")
    if kind != "csv" and sheet is None:
        # Default: the first sheet that has any values in it.
        rows = []
        for name in sheets:
            rows = _read_rows(path, kind, name, encoding, delimiter)
            if any(_nonempty(r) for r in rows):
                sheet = name
                break
        sheet = sheet or (sheets[0] if sheets else None)
    else:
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
    used: set[str] = set()
    trimmed = 0
    for n, raw in enumerate(header, start=1):
        name = raw.strip()
        if name != raw:
            trimmed += 1
        if not name:
            new = f"column_{n}"
            k = 2
            while new in used:
                new = f"column_{n}_{k}"
                k += 1
            changes.append(Change(stage="upload", kind="fix", text=f"Column {n} had no name, so we called it '{new}'.", column=new))
            name = new
        elif name in used:
            k = 2
            while f"{name}_{k}" in used:
                k += 1
            new = f"{name}_{k}"
            changes.append(Change(stage="upload", kind="fix", text=f"The name '{name}' was used twice, so the later one is now '{new}'.", column=new))
            name = new
        used.add(name)
        out.append(name)
    if trimmed:
        changes.append(Change(stage="upload", kind="fix", text=f"Removed extra spaces around {trimmed} column name(s)."))
    return out, changes


def _describe_dropped(rows: list[list[str]], idx: list[int]) -> str:
    shown = []
    for i in idx[:5]:
        cells = _nonempty(rows[i])
        shown.append(f"row {i + 1} ({cells[0][:30]!r})" if cells else f"row {i + 1} (empty)")
    more = f" and {len(idx) - 5} more" if len(idx) > 5 else ""
    return ", ".join(shown) + more


def load_table(path: Path, sheet: str | None = None, header_row: int | None = None,
               drop_junk: bool = True) -> tuple[pd.DataFrame, list[Change]]:
    path = Path(path)
    info = inspect_file(path, sheet)
    st: dict = {}
    rows = _read_rows(path, info.kind, info.sheet, info.encoding, info.delimiter, st)
    h = info.header_row if header_row is None else header_row
    if not 0 <= h < len(rows):
        raise ValueError(f"The column names were expected in row {h + 1}, but this file has only "
                         f"{len(rows)} rows, so that row cannot be used.")
    changes: list[Change] = []
    if h > 0:
        changes.append(Change(stage="upload", kind="fix", text=f"Skipped {h} title line(s) above the column names."))
    if st.get("replaced"):
        changes.append(Change(stage="upload", kind="flag",
                              text=f"{st['replaced']} unreadable character(s) in the file were replaced with a placeholder mark."))
    if st.get("dates"):
        changes.append(Change(stage="upload", kind="fix",
                              text=f"Read {st['dates']:,} Excel date cell(s) as dates and wrote them as YYYY-MM-DD text."))
    if st.get("ints"):
        changes.append(Change(stage="upload", kind="fix",
                              text=f"Wrote {st['ints']:,} whole-number Excel cell(s) without a trailing .0."))
    body_idx = list(range(h + 1, len(rows)))
    if drop_junk:
        gone = [i for i in body_idx if _is_junk(rows[i])]
        if gone:
            changes.append(Change(stage="upload", kind="drop", rows_removed=len(gone),
                                  text=f"Removed {len(gone)} empty or total/notes row(s) that are not real data: {_describe_dropped(rows, gone)}."))
        gone_set = set(gone)
        body_idx = [i for i in body_idx if i not in gone_set]
    body = [rows[i] for i in body_idx]
    width = max([len(rows[h])] + [len(r) for r in body if _nonempty(r)])
    if width > len(rows[h]):
        changes.append(Change(stage="upload", kind="fix",
                              text=f"Some rows had extra cells beyond the column names, so {width - len(rows[h])} unnamed column(s) were added."))
    short = sum(1 for r in body if len(r) < width and _nonempty(r))
    if short:
        changes.append(Change(stage="upload", kind="fix", text=f"{short} row(s) were short of cells, so empty cells were padded in."))
    header = list(rows[h]) + [""] * (width - len(rows[h]))
    names, ch = _clean_headers(header)
    changes += ch
    data = [(r + [""] * width)[:width] for r in body]
    return pd.DataFrame(data, columns=names, dtype=str), changes


# ---------- joining ----------

def _norm_key(s: pd.Series) -> pd.Series:
    t = s.astype(str).str.strip().str.casefold()
    digits = t.str.fullmatch(r"\d+")
    return t.where(~digits, t.str.lstrip("0").replace("", "0"))


def join_tables(left: pd.DataFrame, right: pd.DataFrame, on: list[str],
                how: Literal["left", "inner"] = "left") -> tuple[pd.DataFrame, list[Change], dict]:
    lk, rk = left.copy(), right.copy()

    def keys(df: pd.DataFrame, side: str) -> tuple[list, int]:
        # A blank key says nothing about which row it belongs to, so it never matches anything:
        # each blank-key row gets its own key that the other file cannot have.
        parts = [_norm_key(df[c]) for c in on]
        blank = pd.concat([p.str.strip() == "" for p in parts], axis=1).any(axis=1).to_numpy()
        out = [(side, i) if b else k for i, (k, b) in enumerate(zip(zip(*parts), blank))]
        return out, int(blank.sum())

    lk["__k"], blank_left = keys(left, "\x00left")
    rk["__k"], _ = keys(right, "\x00right")
    rcount = rk["__k"].value_counts()
    per_left = lk["__k"].map(rcount).fillna(0).astype(int)
    unmatched = int((per_left == 0).sum())
    multiplied = int((per_left - 1).clip(lower=0).sum())
    match_rate = float((per_left > 0).mean()) if len(left) else 0.0
    merged = lk.merge(rk.drop(columns=on), on="__k", how=how, suffixes=("", "_right"))
    out = merged.drop(columns="__k").reset_index(drop=True)
    stats = {"match_rate": match_rate, "unmatched": unmatched, "rows_multiplied": multiplied}
    rraw = set(zip(*[right[c].astype(str) for c in on]))
    lraw = list(zip(*[left[c].astype(str) for c in on]))
    tidied = int(sum(1 for r, m in zip(lraw, per_left > 0) if m and r not in rraw))
    changes = [Change(stage="upload", kind="find",
                      text=f"{match_rate:.0%} of the rows in the first file found a match in the second file.")]
    if blank_left:
        changes.append(Change(stage="upload", kind="flag",
                              text=f"{blank_left} row(s) in the first file have a blank {', '.join(on)}, so they were not matched."))
    if tidied:
        changes.append(Change(stage="upload", kind="flag",
                              text=f"{tidied} row(s) matched only after the keys were normalised (extra spaces, capitals and leading zeros ignored, so '001' matches '1')."))
    if multiplied > 0:
        changes.append(Change(stage="upload", kind="flag",
                              text=f"Some keys appear more than once in the second file, so {multiplied} rows were repeated."))
    return out, changes, stats
