"""Tests for the KG-COVID-19 KGX loader."""
from __future__ import annotations

from pathlib import Path

import pytest

from graphbase_rag.kg.kg_covid19 import (
    KGCOVIDEntity,
    KGCOVIDLoader,
    KGCOVIDTriple,
    _detect,
    _most_specific_kind,
)


def _write(p: Path, content: str) -> None:
    p.write_text(content, encoding="utf-8")


def test_most_specific_kind_picks_first() -> None:
    assert _most_specific_kind("biolink:Gene;biolink:NamedThing") == "biolink:Gene"
    assert _most_specific_kind("biolink:Disease") == "biolink:Disease"
    assert _most_specific_kind("") == "Unknown"
    assert _most_specific_kind(";;") == "Unknown"


def test_detect_finds_columns() -> None:
    cols = _detect(["id", "category", "name"])
    assert cols == {"id": 0, "category": 1}
    cols = _detect(["subject", "predicate", "object", "relation"])
    assert cols == {"subject": 0, "predicate": 1, "object": 2}


def test_loader_missing_files(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        KGCOVIDLoader(tmp_path)


@pytest.fixture
def kgc_root(tmp_path: Path) -> Path:
    _write(tmp_path / "nodes.tsv",
        "id\tcategory\tname\n"
        "NCBIGENE:1\tbiolink:Gene;biolink:NamedThing\tA1BG\n"
        "DOID:9352\tbiolink:Disease\ttype 2 diabetes\n"
        "CHEBI:15365\tbiolink:ChemicalEntity;biolink:NamedThing\taspirin\n"
    )
    _write(tmp_path / "edges.tsv",
        "subject\tpredicate\tobject\trelation\tknowledge_source\n"
        "NCBIGENE:1\tbiolink:interacts_with\tNCBIGENE:2\tRO:0002434\tINTACT\n"
        "CHEBI:15365\tbiolink:treats\tDOID:9352\tRO:0002606\tDRUGBANK\n"
    )
    return tmp_path


def test_entities_with_multiple_categories(kgc_root: Path) -> None:
    loader = KGCOVIDLoader(kgc_root)
    es = list(loader.entities())
    e2k = {e.id: e.kind for e in es}
    assert e2k["NCBIGENE:1"] == "biolink:Gene"  # first of two
    assert e2k["DOID:9352"] == "biolink:Disease"
    assert e2k["CHEBI:15365"] == "biolink:ChemicalEntity"


def test_triples_use_predicate_col(kgc_root: Path) -> None:
    loader = KGCOVIDLoader(kgc_root)
    ts = list(loader.triples())
    assert len(ts) == 2
    assert ts[0] == KGCOVIDTriple(
        src="NCBIGENE:1", relation="biolink:interacts_with", dst="NCBIGENE:2",
    )
    assert ts[1] == KGCOVIDTriple(
        src="CHEBI:15365", relation="biolink:treats", dst="DOID:9352",
    )


def test_summary_counts(kgc_root: Path) -> None:
    loader = KGCOVIDLoader(kgc_root)
    s = loader.summary()
    assert s["n_entities"] == 3
    assert s["n_kinds"] == 3
    assert s["n_triples"] == 2
    assert s["n_relations"] == 2


def test_loader_raises_on_missing_id_column(tmp_path: Path) -> None:
    _write(tmp_path / "nodes.tsv", "name\tcategory\nA\tbiolink:Gene\n")
    _write(tmp_path / "edges.tsv", "subject\tpredicate\tobject\nA\tp\tB\n")
    loader = KGCOVIDLoader(tmp_path)
    with pytest.raises(ValueError, match="id"):
        list(loader.entities())


def test_loader_raises_on_missing_predicate_column(tmp_path: Path) -> None:
    _write(tmp_path / "nodes.tsv", "id\tcategory\nA\tbiolink:Gene\n")
    _write(tmp_path / "edges.tsv", "subject\tobject\nA\tB\n")
    loader = KGCOVIDLoader(tmp_path)
    with pytest.raises(ValueError, match="predicate"):
        list(loader.triples())
