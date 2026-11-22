"""Use-case packs: YAML data that sets defaults and suggestions per kind of data. No per-pack code."""
from __future__ import annotations

import re
from importlib import resources
from typing import Literal

import yaml
from pydantic import BaseModel

from ..profile import Profile
from ..types import RowFilter, RuleSpec

PACK_ORDER = ["sales", "marketing", "churn", "hr", "finance", "survey", "ops"]


class Pack(BaseModel):
    id: str
    name: str
    short: str
    detect_columns: list[str] = []
    blank_tokens: dict[str, bool] = {}
    # Column-name patterns where "0" means "no value" (ops: csat 0 = not rated). Empty = nowhere.
    zero_is_blank: list[str] = []
    # Optional: limit a blank token to columns matching these patterns, e.g. {"-": ["^tax$"]}.
    blank_token_columns: dict[str, list[str]] = {}
    # Date columns whose times the time-zone choice moves (patterns); empty = every date column.
    time_columns: list[str] = []
    duplicate_key: list[str] | None = None
    duplicate_default: Literal["exact", "key"] = "exact"
    duplicate_window_seconds: int | None = None
    keep_default: Literal["first", "last"] = "first"
    blank_means_active: dict[str, str] = {}
    never_fill: list[str] = []
    keep_mostly_empty: list[str] = []
    fill_lookup: dict[str, str] = {}
    exclude_suggestions: list[RowFilter] = []
    rule_suggestions: list[RuleSpec] = []
    calc_suggestions: list[dict] = []  # name, left, op (add|sub|mul|div|days_between), right, label, recommended
    dash_means_zero: bool = False
    timezone_from: str | None = None


def _yaml(name: str) -> dict:
    return yaml.safe_load((resources.files(__package__) / f"{name}.yaml").read_text(encoding="utf-8")) or {}


def _with_defaults(data: dict) -> Pack:
    """Every pack (and "Other data") starts from _defaults.yaml; list settings are added together."""
    defaults = _yaml("_defaults")
    merged = dict(data)
    for k, v in defaults.items():
        merged[k] = list(v) + [x for x in data.get(k, []) if x not in v] if isinstance(v, list) else data.get(k, v)
    return Pack(**merged)


def load_pack(pack_id: str) -> Pack:
    if pack_id == "generic":
        return _with_defaults({"id": "generic", "name": "Other data", "short": "Other"})
    if pack_id not in PACK_ORDER:
        raise KeyError(f"Unknown pack: {pack_id}")
    return _with_defaults(_yaml(pack_id))


def blank_token_scope(pack: Pack, token: str) -> list[str] | None:
    """Column patterns a blank token is limited to, or None for "every column"."""
    key = token.strip().lower()
    scoped = {k.strip().lower(): v for k, v in pack.blank_token_columns.items()}
    if key in scoped:
        return scoped[key]
    if key == "0" and pack.zero_is_blank:
        return pack.zero_is_blank
    return None


def never_fill_columns(pack: Pack, names, roles: dict[str, str] | None = None) -> set[str]:
    """Columns whose blanks are never guessed: pack never_fill patterns plus free-text columns."""
    roles = roles or {}
    return {n for n in names if any(re.search(p, str(n).lower()) for p in pack.never_fill)
            or roles.get(n) == "text"}


def list_packs() -> list[Pack]:
    return [load_pack(p) for p in PACK_ORDER]


def detect_pack(profile: Profile) -> tuple[str, float]:
    names = [n.lower() for n in profile.columns]
    best, best_score = "generic", 0.0
    for pack in list_packs():
        if not pack.detect_columns:
            continue
        hit = sum(any(re.search(p, n) for n in names) for p in pack.detect_columns)
        score = hit / len(pack.detect_columns)
        if score > best_score:
            best, best_score = pack.id, score
    return (best, best_score) if best_score >= 0.5 else ("generic", best_score)
