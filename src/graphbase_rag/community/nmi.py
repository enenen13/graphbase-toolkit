"""Normalised mutual information between two node partitions.

Typical use:

    NMI( {entity -> community}, {entity -> node-type} )

NMI ≤ 0.5 ⇒ the community partition is meaningfully different from the
type partition (good for downstream tasks that want non-trivial regions).
NMI > 0.7 ⇒ communities ≈ node types — usually a sign the community
algorithm collapsed onto kind boundaries; rerun with a different
resolution or algorithm.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sklearn.metrics import normalized_mutual_info_score


@dataclass
class GateResult:
    nmi: float
    verdict: Literal["pass", "borderline", "fail"]
    threshold_pass: float
    threshold_fail: float

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"NMI={self.nmi:.3f} verdict={self.verdict}"


def compute_nmi(
    partition_a: dict[str, str], partition_b: dict[str, str]
) -> float:
    """Both partitions are dicts ``entity_id -> label``.

    The intersection of the two key sets is used; any entity present in only
    one partition is silently dropped. We use ``arithmetic`` averaging so the
    value lies in [0, 1] and matches sklearn defaults.
    """
    keys = sorted(set(partition_a) & set(partition_b))
    if not keys:
        return 0.0
    a = [partition_a[k] for k in keys]
    b = [partition_b[k] for k in keys]
    return float(normalized_mutual_info_score(a, b, average_method="arithmetic"))


def gate_check(
    nmi: float, *, threshold_pass: float = 0.5, threshold_fail: float = 0.7
) -> GateResult:
    if nmi <= threshold_pass:
        verdict: Literal["pass", "borderline", "fail"] = "pass"
    elif nmi >= threshold_fail:
        verdict = "fail"
    else:
        verdict = "borderline"
    return GateResult(
        nmi=nmi,
        verdict=verdict,
        threshold_pass=threshold_pass,
        threshold_fail=threshold_fail,
    )
