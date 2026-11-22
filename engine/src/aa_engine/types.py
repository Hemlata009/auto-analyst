from typing import Literal

from pydantic import BaseModel

StageId = Literal["upload", "columns", "goal", "clean", "rules", "shape"]
Role = Literal["label", "date", "number", "measure", "category", "text", "personal", "sensitive", "ignore"]
ChangeKind = Literal["fix", "flag", "drop", "keep", "find"]


class Change(BaseModel):
    stage: StageId
    kind: ChangeKind
    text: str
    rows_removed: int = 0
    column: str | None = None


class Choice(BaseModel):
    value: str
    label: str
    help: str = ""
    recommended: bool = False
    disabled_reason: str | None = None


class OptionGroup(BaseModel):
    key: str
    stage: StageId
    label: str
    detail: str | None = None
    multi: bool = False
    expert: bool = False
    needs_analysis: str | None = None
    choices: list[Choice]


class RuleSpec(BaseModel):
    key: str
    label: str
    column: str
    op: Literal["gt", "ge", "lt", "le", "between", "not_blank", "not_future", "after_column"]
    value: float | None = None
    value2: float | None = None
    other_column: str | None = None
    action: Literal["mark", "remove", "blank", "ignore"] = "mark"


class RowFilter(BaseModel):
    key: str
    label: str
    column: str
    op: Literal["eq", "in", "startswith", "contains"]
    value: str | list[str]


class RunConfig(BaseModel):
    version: int = 1
    pack: str
    sheet: str | None = None
    header_row: int | None = None
    roles: dict[str, Role] = {}
    choices: dict[str, str | list[str]] = {}
    rules: list[RuleSpec] = []
    exclude: list[RowFilter] = []
    spelling: dict[str, dict[str, str]] = {}
    calculated: list[dict] = []


def recommended_value(group: OptionGroup) -> str | list[str]:
    """Recommended choice value(s): all recommended for multi; else first recommended, else first enabled."""
    if group.multi:
        return [c.value for c in group.choices if c.recommended]
    for c in group.choices:
        if c.recommended:
            return c.value
    for c in group.choices:
        if c.disabled_reason is None:
            return c.value
    return group.choices[0].value
