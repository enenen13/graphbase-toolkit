"""Tests for the PharmKG CSV loader (3 known column layouts)."""
from __future__ import annotations

from pathlib import Path

import pytest

from graphbase_rag.kg.pharmkg import (
    PharmKGEntity,
    PharmKGLoader,
    PharmKGTriple,
    _detect_columns,
)


def _write(p: Path, content: str) -> None:
    p.write_text(content, encoding="utf-8")


# canonical 5-col: head, head_type, relation, tail_type, tail
_CANONICAL = (
    "head,head_type,relation,tail_type,tail\n"
    "DB00001,Chemical,C-G,Gene,GENE_1\n"
    "GENE_1,Gene,G-D,Disease,DOID_1\n"
    "DB00002,Chemical,C-D,Disease,DOID_2\n"
)

# alt 5-col layout: head, relation, tail, head_type, tail_type
_ALT5 = (
    "head,relation,tail,head_type,tail_type\n"
    "DB00001,C-G,GENE_1,Chemical,Gene\n"
)

# minimal 3-col
_MIN = (
    "head,relation,tail\n"
    "DB00001,C-G,GENE_1\n"
    "GENE_1,G-D,DOID_1\n"
)


def test_detect_columns_canonical() -> None:
    cols = _detect_columns(["head", "head_type", "relation", "tail_type", "tail"])
    assert cols == {"head": 0, "head_type": 1, "relation": 2, "tail_type": 3, "tail": 4}


def test_detect_columns_alt() -> None:
    cols = _detect_columns(["head", "relation", "tail", "head_type", "tail_type"])
    assert cols == {"head": 0, "relation": 1, "tail": 2, "head_type": 3, "tail_type": 4}


def test_detect_columns_minimal() -> None:
    cols = _detect_columns(["head", "relation", "tail"])
    assert cols == {"head": 0, "relation": 1, "tail": 2}


def test_detect_columns_unknown_raises() -> None:
    with pytest.raises(ValueError):
        _detect_columns(["src", "rel", "dst"])


def test_loader_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        PharmKGLoader(tmp_path / "nope.csv")


def test_triples_canonical(tmp_path: Path) -> None:
    p = tmp_path / "pharmkg.csv"
    _write(p, _CANONICAL)
    loader = PharmKGLoader(p)
    ts = list(loader.triples())
    assert len(ts) == 3
    assert ts[0] == PharmKGTriple(src="DB00001", relation="C-G", dst="GENE_1")


def test_entities_canonical_extracts_kinds(tmp_path: Path) -> None:
    p = tmp_path / "pharmkg.csv"
    _write(p, _CANONICAL)
    loader = PharmKGLoader(p)
    es = list(loader.entities())
    e2k = {e.id: e.kind for e in es}
    assert e2k["DB00001"] == "Chemical"
    assert e2k["GENE_1"] == "Gene"
    assert e2k["DOID_1"] == "Disease"
    assert e2k["DB00002"] == "Chemical"


def test_triples_alt5(tmp_path: Path) -> None:
    p = tmp_path / "pharmkg.csv"
    _write(p, _ALT5)
    loader = PharmKGLoader(p)
    ts = list(loader.triples())
    assert ts == [PharmKGTriple(src="DB00001", relation="C-G", dst="GENE_1")]


def test_triples_minimal_layout_yields_unknown_kinds(tmp_path: Path) -> None:
    p = tmp_path / "pharmkg.csv"
    _write(p, _MIN)
    loader = PharmKGLoader(p)
    es = list(loader.entities())
    assert all(e.kind == "Unknown" for e in es)


def test_summary_counts(tmp_path: Path) -> None:
    p = tmp_path / "pharmkg.csv"
    _write(p, _CANONICAL)
    loader = PharmKGLoader(p)
    s = loader.summary()
    assert s["n_entities"] == 5  # DB00001, DB00002, GENE_1, DOID_1, DOID_2
    assert s["n_kinds"] == 3
    assert s["n_triples"] == 3
    assert s["n_relations"] == 3
    assert s["per_kind"]["Chemical"] == 2
    assert s["per_kind"]["Gene"] == 1
    assert s["per_kind"]["Disease"] == 2
