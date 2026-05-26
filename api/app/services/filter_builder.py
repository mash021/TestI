"""Build parameterised SQL from structured ``FilterRule`` lists.

Design goals (in order):
  1. **Safety.** All field names are validated against a strict identifier
     regex. Values are *always* bound as Postgres parameters — no value ever
     gets interpolated into the SQL string.
  2. **Index-friendliness.** Equality filters are folded into a single
     ``payload @> jsonb`` containment, which Postgres can satisfy with the
     GIN ``payload`` index (O(log n) lookups even on 10M+ rows). Substring
     filters use the trigram index on ``payload::text``.
  3. **Predictability.** The builder returns the SQL fragment, parameter list,
     and a *preview* string the API can echo back to clients for debugging.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.schemas.search import FilterRule, MatchMode, SortRule

# A "field" is a dotted path of bare identifiers: a, a.b, address.city, etc.
_FIELD_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")


def is_valid_field(field_path: str) -> bool:
    return bool(_FIELD_RE.match(field_path))


def _path_parts(field_path: str) -> list[str]:
    if not is_valid_field(field_path):
        raise ValueError(f"invalid field path: {field_path!r}")
    return field_path.split(".")


def _jsonb_extract_text(field_path: str) -> str:
    """Return SQL that extracts a leaf as ``text`` from ``payload``.

    For ``a.b.c`` this produces ``payload->'a'->'b'->>'c'``. Bare identifiers
    are already validated, so they can safely be embedded.
    """
    parts = _path_parts(field_path)
    if len(parts) == 1:
        return f"(payload->>'{parts[0]}')"
    prefix = "->".join(f"'{p}'" for p in parts[:-1])
    return f"(payload->{prefix}->>'{parts[-1]}')"


def _jsonb_object(field_path: str, value: Any) -> dict:
    """Build a nested dict mirroring ``field_path`` so we can do ``payload @>``."""
    parts = _path_parts(field_path)
    obj: Any = value
    for p in reversed(parts):
        obj = {p: obj}
    return obj


@dataclass
class BuiltQuery:
    where: str
    params: list[Any]
    order_by: str = "ORDER BY created_at DESC, id DESC"

    @property
    def preview(self) -> str:
        """Render a human-readable preview with parameter markers expanded."""
        out = self.where
        for i, p in enumerate(self.params, start=1):
            out = out.replace(f"${i}", repr(p))
        return out


def build_query(
    *,
    dataset_id: str | None,
    filters: list[FilterRule],
    match: MatchMode,
    sort: list[SortRule],
) -> BuiltQuery:
    params: list[Any] = []
    clauses: list[str] = []

    def add_param(value: Any) -> str:
        params.append(value)
        return f"${len(params)}"

    if dataset_id:
        clauses.append(f"dataset_id = {add_param(dataset_id)}::uuid")

    # Fold consecutive ``eq`` filters into one ``payload @> jsonb`` containment.
    # This single check uses the GIN payload index for any number of fields.
    eq_object: dict[str, Any] = {}
    other_clauses: list[str] = []

    for rule in filters:
        op = rule.op
        if op == "eq" and match == "all":
            # @> only makes sense for AND-matching, so we fold here.
            eq_object.update(_jsonb_object(rule.field, rule.value))
            continue

        extract = _jsonb_extract_text(rule.field)

        if op == "eq":
            other_clauses.append(f"{extract} = {add_param(_stringify(rule.value))}")
        elif op == "ne":
            other_clauses.append(
                f"({extract} IS NULL OR {extract} <> {add_param(_stringify(rule.value))})"
            )
        elif op in ("gt", "gte", "lt", "lte"):
            sql_op = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[op]
            other_clauses.append(
                f"({extract})::numeric {sql_op} {add_param(_to_numeric(rule.value))}"
            )
        elif op == "contains":
            # Re-use the trigram index by also scanning payload::text. The
            # field-level extract narrows the result to matches inside that
            # specific JSON field after the index has shrunk the candidate set.
            pat = f"%{rule.value}%"
            other_clauses.append(
                f"(payload::text ILIKE {add_param(pat)} "
                f"AND {extract} ILIKE {add_param(pat)})"
            )
        elif op == "starts_with":
            other_clauses.append(f"{extract} ILIKE {add_param(f'{rule.value}%')}")
        elif op == "ends_with":
            other_clauses.append(f"{extract} ILIKE {add_param(f'%{rule.value}')}")
        elif op == "in":
            vs = rule.values or []
            if not vs:
                other_clauses.append("FALSE")
            else:
                placeholders = ", ".join(add_param(_stringify(v)) for v in vs)
                other_clauses.append(f"{extract} IN ({placeholders})")
        elif op == "between":
            vs = rule.values or []
            if len(vs) != 2:
                raise ValueError("'between' requires exactly two values")
            lo, hi = vs
            other_clauses.append(
                f"({extract})::numeric BETWEEN {add_param(_to_numeric(lo))} "
                f"AND {add_param(_to_numeric(hi))}"
            )
        elif op == "exists":
            parts = _path_parts(rule.field)
            if len(parts) == 1:
                other_clauses.append(f"payload ? {add_param(parts[0])}")
            else:
                # nested: check the parent contains the key
                parent_extract = "->".join(f"'{p}'" for p in parts[:-1])
                other_clauses.append(
                    f"(payload->{parent_extract}) ? {add_param(parts[-1])}"
                )
        elif op == "not_exists":
            parts = _path_parts(rule.field)
            if len(parts) == 1:
                other_clauses.append(f"NOT (payload ? {add_param(parts[0])})")
            else:
                parent_extract = "->".join(f"'{p}'" for p in parts[:-1])
                other_clauses.append(
                    f"NOT ((payload->{parent_extract}) ? {add_param(parts[-1])})"
                )
        elif op == "is_null":
            other_clauses.append(f"{extract} IS NULL")
        else:
            raise ValueError(f"unsupported op: {op}")

    if eq_object:
        clauses.append(f"payload @> {add_param(json.dumps(eq_object))}::jsonb")

    if other_clauses:
        joiner = " AND " if match == "all" else " OR "
        # If the eq containment is already in `clauses`, OR mode should still
        # join all of them — fold the eq containment into other_clauses.
        if match == "any" and eq_object:
            eq_clause = clauses.pop()  # the @> one we just added
            other_clauses.insert(0, eq_clause)
        if match == "any":
            clauses.append("(" + " OR ".join(other_clauses) + ")")
        else:
            clauses.extend(other_clauses)

    where = "WHERE " + " AND ".join(clauses) if clauses else ""

    order_parts: list[str] = []
    for s in sort:
        extract = _jsonb_extract_text(s.field)
        order_parts.append(f"{extract} {s.dir.upper()}")
    order_parts.append("created_at DESC")
    order_parts.append("id DESC")
    order_by = "ORDER BY " + ", ".join(order_parts)

    return BuiltQuery(where=where, params=params, order_by=order_by)


def _stringify(value: Any) -> str:
    """JSON values are stored as text inside ``->>``; coerce booleans/numbers."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    return str(value)


def _to_numeric(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"value {value!r} is not numeric") from exc
