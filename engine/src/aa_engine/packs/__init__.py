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
    zero_is_blank: bool = False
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


_GENERIC = Pack(id="generic", name="Other data", short="Other")


def load_pack(pack_id: str) -> Pack:
    if pack_id == "generic":
        return _GENERIC
    if pack_id not in PACK_ORDER:
        raise KeyError(f"Unknown pack: {pack_id}")
    text = (resources.files(__package__) / f"{pack_id}.yaml").read_text(encoding="utf-8")
    return Pack(**yaml.safe_load(text))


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
