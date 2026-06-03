"""Schema constraint enums and violation records."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Cardinality(str, Enum):
    ONE = "one"
    MANY = "many"


class ViolationKind(str, Enum):
    DOMAIN_MISMATCH = "domain_mismatch"
    RANGE_MISMATCH = "range_mismatch"
    UNKNOWN_RELATION = "unknown_relation"
    UNKNOWN_TYPE = "unknown_type"
    FUNCTIONAL_VIOLATION = "functional_violation"
    DISCONNECTED_TARGET = "disconnected_target"   # answer var not reachable
    DANGLING_VARIABLE = "dangling_variable"        # variable used in 0 or 1 triples
    UNTYPED_VARIABLE = "untyped_variable"          # variable with no class / relation typing


@dataclass(frozen=True)
class ConstraintViolation:
    kind: ViolationKind
    element_id: str       # node or edge id this is attributable to
    severity: float = 1.0  # 0..1 — used by the composite score
    detail: str | None = None
