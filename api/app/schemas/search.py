"""Schemas for the advanced filter API.

The filter API is intentionally structured (not free-form SQL) so we can:
  * validate every field name with a strict regex (no SQL injection),
  * map operators to **index-friendly** SQL — equality filters are folded
    into a single ``payload @> jsonb`` containment that uses the GIN
    ``payload`` index, and substring filters use the trigram index.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

# Operators we accept on the request side. Each one maps to a small,
# parameterised SQL fragment in ``app.services.filter_builder``.
FilterOp = Literal[
    "eq",          # equals
    "ne",          # not equals
    "gt",          # >
    "gte",         # >=
    "lt",          # <
    "lte",         # <=
    "contains",    # case-insensitive substring (trigram-accelerated)
    "starts_with", # case-insensitive prefix
    "ends_with",   # case-insensitive suffix
    "in",          # value IN (...)
    "between",     # value BETWEEN x AND y (numeric/date)
    "exists",      # key is present in payload
    "not_exists",  # key is absent
    "is_null",     # key present but value is null
]

MatchMode = Literal["all", "any"]
SortDir = Literal["asc", "desc"]


class FilterRule(BaseModel):
    field: str = Field(..., description="JSON path inside payload, eg. 'status' or 'address.city'")
    op: FilterOp = "eq"
    value: Any = None
    values: list[Any] | None = None

    @field_validator("field")
    @classmethod
    def _check_field(cls, v: str) -> str:
        from app.services.filter_builder import is_valid_field

        if not is_valid_field(v):
            raise ValueError(
                "field must be a dotted path of identifiers (a, a.b, a.b.c)"
            )
        return v


class SortRule(BaseModel):
    field: str
    dir: SortDir = "desc"

    @field_validator("field")
    @classmethod
    def _check_field(cls, v: str) -> str:
        from app.services.filter_builder import is_valid_field

        if not is_valid_field(v):
            raise ValueError("invalid sort field")
        return v


class AdvancedSearchRequest(BaseModel):
    dataset_id: str | None = None
    filters: list[FilterRule] = Field(default_factory=list)
    match: MatchMode = "all"
    sort: list[SortRule] = Field(default_factory=list)
    limit: int = Field(25, ge=1, le=200)
    offset: int = Field(0, ge=0)
    include_total: bool = False


class FilterHit(BaseModel):
    id: str
    dataset_id: str
    dataset_name: str
    external_id: str | None = None
    payload: dict
    created_at: str | None = None


class AdvancedSearchResponse(BaseModel):
    items: list[FilterHit]
    total: int | None = None
    took_ms: int
    sql_preview: str | None = None
