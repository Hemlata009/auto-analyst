"""Cleaning stage: each function applies one cleaning choice and reports what it changed.

Every function returns (new DataFrame, list[Change]); the input is never modified.
Data is text (blank = ""); number columns are parsed only to compute, text columns stay text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

import pandas as pd
from rapidfuzz import fuzz
from sklearn.impute import KNNImputer

from .parsing import parse_date_series, parse_number_series
from .types import Change


def _change(kind, text, column=None, rows_removed=0) -> Change:
    return Change(stage="clean", kind=kind, text=text, column=column, rows_removed=rows_removed)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _fmt(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _blank_mask(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip() == ""


def _as_object(df: pd.DataFrame, column: str) -> pd.DataFrame:
    # Object dtype lets filled numbers sit next to untouched text without dtype warnings.
    out = df.copy()
    out[column] = out[column].astype(object)
    return out


def apply_blank_tokens(df, tokens: list[str], columns: list[str] | None = None):
    out = df.copy()
    cols = columns if columns is not None else list(out.columns)
    changes: list[Change] = []
    done: set[str] = set()
    for tok in tokens:
        key = tok.strip().lower()
        if not key or key in done:
            continue
        done.add(key)
        total = 0
        where: list[str] = []
        for c in cols:
            s = out[c].astype(object)
            hit = s.fillna("").astype(str).str.strip().str.lower() == key
            n = int(hit.sum())
            if n:
                s[hit] = ""
                out[c] = s
                total += n
                where.append(str(c))
        if total:
            place = f" in {', '.join(where)}" if columns is not None and len(where) <= 3 else ""
            changes.append(_change("fix", f'Treated {total} cells written "{tok}" as blank{place}'))
    return out, changes


def _window_copies(df: pd.DataFrame, key: list[str], keep: str, within_seconds: int) -> pd.Series:
    """True for rows that are copies: same non-time key values and the time within `within_seconds`
    of the row that is kept. The time column is the key column that reads as dates."""
    time_col = None
    for c in key:
        parsed, _ = parse_date_series(df[c])
        if parsed.notna().any() and parsed.notna().sum() >= 0.9 * max(int((~_blank_mask(df[c])).sum()), 1):
            time_col, times = c, parsed
            break
    if time_col is None:
        raise ValueError("Can't find copies within a few seconds: none of the key columns holds dates or times.")
    others = [c for c in key if c != time_col]
    drop = pd.Series(False, index=df.index)
    nat = times.isna()
    if nat.any():  # unreadable times can only match exactly
        drop[nat] = df.loc[nat].duplicated(subset=key, keep=keep)
    frame = df.loc[~nat, others].copy() if others else pd.DataFrame(index=df.index[~nat])
    frame["__t"] = times[~nat]
    if others:
        codes = frame[others].astype(str).agg("\x1f".join, axis=1)  # one text key per row; \x1f keeps parts apart
        groups = [list(ix) for ix in codes.groupby(codes, sort=False).groups.values()]
    else:
        groups = [list(frame.index)]
    for idx in groups:
        part = frame.loc[idx, "__t"].sort_values(kind="stable")
        order = list(part.index)[::-1] if keep == "last" else list(part.index)
        anchor = None
        for i in order:
            t = part[i]
            if anchor is not None and abs((t - anchor).total_seconds()) <= within_seconds:
                drop[i] = True
            else:
                anchor = t
    return drop


def remove_duplicates(df, mode: Literal["exact", "key", "keep"],
                      key: list[str] | None = None, keep: Literal["first", "last"] = "first",
                      within_seconds: int | None = None):
    if mode == "keep":
        return df.copy(), [_change("keep", "Kept all rows, including any repeats")]
    subset = key if mode == "key" else None
    if mode == "key":
        if not key:
            raise ValueError("Can't find copies by key: no key column was chosen.")
        for c in key:
            if c not in df.columns:
                raise ValueError(f"Can't find copies by {c}: that column is not in the data.")
    if mode == "key" and within_seconds is not None:
        out = df[~_window_copies(df, key, keep, within_seconds)].copy()
    else:
        out = df.drop_duplicates(subset=subset, keep=keep).copy()
    n = len(df) - len(out)
    what = ("rows with the same " + ", ".join(key)) if mode == "key" else "rows that were exact copies"
    if mode == "key" and within_seconds is not None:
        what += f" (times up to {within_seconds} seconds apart count as the same)"
    text = f"Removed {n} {what}, keeping the {keep} one" if n else f"Found no {what}"
    return out, [_change("drop" if n else "keep", text, rows_removed=n)]


def _mark(out: pd.DataFrame, column: str, blank: pd.Series, mark: bool) -> None:
    if mark:
        out[f"{column}_was_blank"] = blank.to_numpy()


def _fill_values(out: pd.DataFrame, column: str, mask: pd.Series, values) -> None:
    out.loc[mask, column] = pd.Series(values, index=out.index)[mask].astype(float).astype(object)


def fill_numbers(df, column: str,
                 method: Literal["median", "mean", "similar", "drop", "keep", "zero", "review", "lookup"],
                 group_by: str | None = None, mark: bool = True,
                 lookup: tuple[str, dict[str, float]] | None = None):
    out = _as_object(df, column)
    blank = _blank_mask(out[column])
    n = int(blank.sum())
    nums, _ = parse_number_series(out[column])
    label = f"blank {column} value"
    if method == "keep":
        return out, [_change("keep", f"Left {_plural(n, label)} blank", column)]
    if method == "review":
        if "_review" not in out.columns:
            out["_review"] = False
        out.loc[blank, "_review"] = True
        return out, [_change("flag", f"Marked {_plural(n, 'row')} with a blank {column} for you to review", column)]
    if method == "drop":
        out = out[~blank].copy()
        return out, [_change("drop", f"Removed {_plural(n, 'row')} with a blank {column}", column, rows_removed=n)]
    if n == 0:
        _mark(out, column, blank, mark)
        return out, [_change("keep", f"No blank {column} values to fill", column)]

    if method in ("median", "mean", "similar") and not nums.notna().any():
        return out, [_change("keep", f"Could not fill {_plural(n, label)}: the column has no numbers "
                                     f"to base a fill on; left {n} blank", column)]
    _mark(out, column, blank, mark)
    if method in ("median", "mean"):
        overall = getattr(nums, method)()
        word = "middle value" if method == "median" else "average"
        if group_by:
            fill = nums.groupby(out[group_by]).transform(method).fillna(overall)
            how = f"the {word} for each {group_by}"
        else:
            fill = pd.Series(overall, index=out.index)
            how = f"the {word} ({_fmt(overall)})"
        mask = blank & fill.notna()
        _fill_values(out, column, mask, fill)
        text = f"Filled {_plural(int(mask.sum()), label)} with {how}"
    elif method == "zero":
        _fill_values(out, column, blank, pd.Series(0.0, index=out.index))
        text = f"Filled {_plural(n, label)} with 0"
    elif method == "similar":
        # Other fully numeric columns are the clues for finding similar rows.
        feats = {}
        for c in df.columns:
            if c == column or c.endswith("_was_blank") or c == "_review":
                continue
            s, bad = parse_number_series(df[c])
            if bad == 0 and s.notna().any():
                feats[c] = s
        if feats:
            frame = pd.DataFrame({column: nums, **feats})
            fill = pd.Series(KNNImputer(n_neighbors=5).fit_transform(frame)[:, 0], index=out.index)
        else:
            fill = pd.Series(nums.median(), index=out.index)
        mask = blank & fill.notna()
        _fill_values(out, column, mask, fill)
        if feats:
            text = f"Filled {_plural(int(mask.sum()), label)} using the 5 most similar rows"
        else:
            text = (f"Filled {_plural(int(mask.sum()), label)} with the middle value "
                    f"({_fmt(nums.median())}; no other number columns to compare rows with)")
    elif method == "lookup":
        if lookup is None:
            raise ValueError("lookup method needs lookup=(key column, mapping)")
        key_col, mapping = lookup
        fill = out[key_col].map(mapping)
        mask = blank & fill.notna()
        _fill_values(out, column, mask, fill)
        left = n - int(mask.sum())
        text = f"Filled {_plural(int(mask.sum()), label)} from the {key_col} list"
        if left:
            text += f"; {left} had no match and stay blank"
    else:
        raise ValueError(f"unknown method {method!r}")
    return out, [_change("fix", text, column)]


def fill_categories(df, column: str, method: Literal["frequent", "unknown", "drop", "review", "keep"],
                    unknown_label: str = "Unknown"):
    out = _as_object(df, column)
    blank = _blank_mask(out[column])
    n = int(blank.sum())
    label = f"blank {column} value"
    if method == "keep":
        return out, [_change("keep", f"Left {_plural(n, label)} blank", column)]
    if method == "review":
        if "_review" not in out.columns:
            out["_review"] = False
        out.loc[blank, "_review"] = True
        return out, [_change("flag", f"Marked {_plural(n, 'row')} with a blank {column} for you to review", column)]
    if method == "drop":
        out = out[~blank].copy()
        return out, [_change("drop", f"Removed {_plural(n, 'row')} with a blank {column}", column, rows_removed=n)]
    if n == 0:
        return out, [_change("keep", f"No blank {column} values to fill", column)]
    if method == "frequent":
        modes = out.loc[~blank, column].mode().sort_values()  # sorted so ties are deterministic
        if modes.empty:
            return out, [_change("keep", f"Every {column} value is blank, nothing to copy", column)]
        value = modes.iloc[0]
        text = f'Filled {_plural(n, label)} with the most common one ("{value}")'
    else:
        value = unknown_label
        text = f'Filled {_plural(n, label)} with "{value}"'
    out.loc[blank, column] = value
    return out, [_change("fix", text, column)]


def fill_dates(df, column: str, method: Literal["leave", "ffill", "drop"] = "leave"):
    out = _as_object(df, column)
    blank = _blank_mask(out[column])
    n = int(blank.sum())
    label = f"blank {column} date"
    if method == "drop":
        out = out[~blank].copy()
        return out, [_change("drop", f"Removed {_plural(n, 'row')} with a blank {column}", column, rows_removed=n)]
    if method == "ffill":
        s = out[column]
        filled = s.where(~blank, None).ffill()  # current row order; sorting is the caller's job
        newly = blank & filled.notna()
        s[newly] = filled[newly]
        out[column] = s
        return out, [_change("fix", f"Filled {_plural(int(newly.sum()), label)} with the date above", column)]
    return out, [_change("keep", f"Left {_plural(n, label)} blank", column)]


def drop_mostly_empty(df, threshold: float = 0.6, keep: list[str] | None = None):
    keep = keep or []
    share = {c: _blank_mask(df[c]).mean() for c in df.columns} if len(df) else {}
    drop = [c for c in df.columns if c not in keep and share.get(c, 0) > threshold]   # "more than 60%"
    changes = [_change("drop", f"Dropped column {c}: {share[c]:.0%} of it was empty", c) for c in drop]
    return df.drop(columns=drop), changes


def handle_outliers(df, column: str, action: Literal["flag", "cap", "drop"], k: float = 1.5,
                    group_by: str | None = None):
    out = _as_object(df, column)
    nums, _ = parse_number_series(out[column])
    groups = out[group_by] if group_by else pd.Series("all", index=out.index)
    grouped = nums.groupby(groups)
    q1 = grouped.transform(lambda s: s.quantile(0.25))
    q3 = grouped.transform(lambda s: s.quantile(0.75))
    iqr = q3 - q1
    low, high = q1 - k * iqr, q3 + k * iqr
    unusual = ((nums < low) | (nums > high)).fillna(False).astype(bool)
    n = int(unusual.sum())
    label = f"unusual {column} value"
    if action == "flag":
        out[f"{column}_unusual"] = unusual.to_numpy()
        return out, [_change("flag", f"Marked {_plural(n, label)} (kept as they are)", column)]
    if action == "drop":
        out = out[~unusual].copy()
        return out, [_change("drop", f"Removed {_plural(n, 'row')} with an unusual {column}", column, rows_removed=n)]
    capped = nums.clip(lower=low, upper=high)
    out.loc[unusual, column] = capped[unusual].astype(float).astype(object)
    return out, [_change("fix", f"Pulled {_plural(n, label)} back to the usual range", column)]


def trim_text(df):
    out = df.copy()
    total = 0
    for c in out.columns:
        if not (pd.api.types.is_string_dtype(out[c]) or out[c].dtype == object):
            continue
        s = out[c].astype(object)
        text = s.where(s.notna(), "").astype(str)
        cleaned = text.str.strip().str.replace(r" {2,}", " ", regex=True)
        changed = (cleaned != text) & s.notna()
        if changed.any():
            total += int(changed.sum())
            s[changed] = cleaned[changed]
            out[c] = s
    if total == 0:
        return out, []
    return out, [_change("fix", f"Tidied extra spaces in {_plural(total, 'cell')}")]


@dataclass
class SpellingGroup:
    canonical: str
    variants: list[str]
    cells: int


def _norm_key(v: str) -> str:
    return re.sub(r"[\W_]+", "", v.lower())


def _tidy(v) -> str:
    return re.sub(r"\s{2,}", " ", str(v).strip())


# Prefixes that turn a word into its opposite: "Satisfied" vs "Unsatisfied" are different answers.
_NEGATING = ("un", "in", "dis", "non", "im", "ir", "il")
_SHORT = 5  # keys this short need a closer match: one letter apart is often a different word


def _is_negation(a: str, b: str, threshold: int) -> bool:
    for x, y in ((a, b), (b, a)):
        for p in _NEGATING:
            if x.startswith(p) and not y.startswith(p) and fuzz.ratio(x[len(p):], y) >= threshold:
                return True
    return False


def _fuzzy_score(a: str, b: str, threshold: int) -> float:
    """Similarity of two normalised keys, or 0 when they must never be merged.

    rapidfuzz scores the likeness; the rules below are our own (no library knows them): numbers
    that differ are different things ("Store 12" / "Store 13"), a negating prefix makes an opposite,
    and short keys need a near-exact match."""
    if re.sub(r"\D", "", a) != re.sub(r"\D", "", b) or _is_negation(a, b, threshold):
        return 0.0
    score = fuzz.ratio(a, b)
    if min(len(a), len(b)) <= _SHORT and (abs(len(a) - len(b)) > 1 or score < 90):
        return 0.0
    return score if score >= threshold else 0.0


def suggest_spelling_groups(values: pd.Series, threshold: int = 85) -> list[SpellingGroup]:
    """Groups of values that are the same thing written differently.

    Same text ignoring case, spaces and punctuation always groups. A look-alike spelling joins a
    group only if it is rare next to it (at most half as common), passes `_fuzzy_score` against
    every value already in the group, and the best-scoring group wins. Blank-like tokens are left
    to the blanks step."""
    from .profile import BLANK_LIKE_TOKENS
    blank_like = {t.lower() for t in BLANK_LIKE_TOKENS}
    counts: dict[str, int] = {}
    for v in values.dropna().astype(str):
        if _norm_key(v) and v.strip().lower() not in blank_like:
            counts[v] = counts.get(v, 0) + 1
    # Step 1: same text ignoring case, spaces and punctuation.
    by_key: dict[str, list[str]] = {}
    for v in counts:
        by_key.setdefault(_norm_key(v), []).append(v)
    size = {k: sum(counts[v] for v in vs) for k, vs in by_key.items()}
    # Step 2: join rare look-alike spellings to a bigger group; biggest group first so it leads.
    keys = sorted(by_key, key=lambda k: (-size[k], k))
    clusters: list[list[str]] = []
    for k in keys:
        best, best_score = None, 0.0
        for cl in clusters:
            if size[k] * 2 > size[cl[0]]:
                continue
            scores = [_fuzzy_score(k, m, threshold) for m in cl]
            if all(scores) and scores[0] > best_score:
                best, best_score = cl, scores[0]
        if best is None:
            clusters.append([k])
        else:
            best.append(k)
    result = []
    for cl in clusters:
        raw = [v for k in cl for v in by_key[k]]
        if len(raw) < 2:
            continue
        top = sorted(raw, key=lambda v: (-counts[v], v))[0]
        canonical = _tidy(top)
        variants = sorted(v for v in raw if v != canonical)
        if variants:
            result.append(SpellingGroup(canonical, variants, sum(counts[v] for v in raw)))
    return sorted(result, key=lambda g: (-g.cells, g.canonical))


def spelling_mapping(values: pd.Series) -> dict[str, str]:
    """The exact old -> new mapping the suggestions would apply (saved in RunConfig.spelling)."""
    return {v: g.canonical for g in suggest_spelling_groups(values) for v in g.variants}


def apply_spelling(df, column: str, mapping: dict[str, str]):
    """Apply a saved mapping. Keys match with extra spaces ignored, so the mapping still works after
    the extra-spaces step."""
    out = _as_object(df, column)
    s = out[column]
    tidy_map = {_tidy(k): v for k, v in mapping.items()}
    new = s.map(lambda v: tidy_map.get(_tidy(v)) if isinstance(v, str) else None)
    hit = (new.notna() & (new != s)).astype(bool)
    n = int(hit.sum())
    if not n:
        return out, []
    s[hit] = new[hit]
    out[column] = s
    return out, [_change("fix", f"Corrected the spelling of {_plural(n, 'cell')} in {column}", column)]
