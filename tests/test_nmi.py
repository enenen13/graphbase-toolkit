from __future__ import annotations

from graphbase_rag.community import compute_nmi, gate_check


def test_nmi_identical_partitions_is_one() -> None:
    p = {"a": "x", "b": "y", "c": "x"}
    assert compute_nmi(p, p) == 1.0


def test_nmi_orthogonal_partitions_is_low() -> None:
    # 6 entities; community has 2 groups of 3, type has 3 groups of 2 — orthogonal
    community = {"a": "X", "b": "X", "c": "X", "d": "Y", "e": "Y", "f": "Y"}
    typ       = {"a": "P", "b": "Q", "c": "R", "d": "P", "e": "Q", "f": "R"}
    assert compute_nmi(community, typ) < 0.2


def test_gate_check_verdict_thresholds() -> None:
    assert gate_check(0.3).verdict == "pass"
    assert gate_check(0.6).verdict == "borderline"
    assert gate_check(0.8).verdict == "fail"


def test_gate_check_at_exact_thresholds() -> None:
    assert gate_check(0.5).verdict == "pass"     # inclusive
    assert gate_check(0.7).verdict == "fail"     # inclusive


def test_nmi_handles_disjoint_keys_gracefully() -> None:
    a = {"x": "1"}
    b = {"y": "2"}
    assert compute_nmi(a, b) == 0.0
