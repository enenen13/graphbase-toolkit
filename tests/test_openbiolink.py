"""Tests for the OpenBioLink TSV loader (with header / no-header / extra cols)."""
from __future__ import annotations

from pathlib import Path

import pytest

from graphbase_rag.kg.openbiolink import (
    OpenBioLinkEntity,
    OpenBioLinkLoader,
    OpenBioLinkTriple,
)


def _write(p: Path, content: str) -> None:
    p.write_text(content, encoding="utf-8")


@pytest.fixture
def obl_root_no_header(tmp_path: Path) -> Path:
    _write(tmp_path / "nodes.tsv",
        "NCBIGENE:1\tGENE\n"
        "NCBIGENE:2\tGENE\n"
        "DOID:9352\tDIS\n"
        "PUBCHEM.COMPOUND:5957\tDRUG\n"
    )
    _write(tmp_path / "edges.tsv",
        "NCBIGENE:1\tGENE_GENE\tNCBIGENE:2\t1.0\tINTACT\n"
        "PUBCHEM.COMPOUND:5957\tDRUG_DIS\tDOID:9352\t0.85\tDRUGBANK\n"
        "NCBIGENE:1\tGENE_DIS\tDOID:9352\t0.7\tDISGENET\n"
    )
    return tmp_path


@pytest.fixture
def obl_root_with_header(tmp_path: Path) -> Path:
    _write(tmp_path / "nodes.tsv",
        "id\ttype\n"
        "NCBIGENE:1\tGENE\n"
        "DOID:9352\tDIS\n"
    )
    _write(tmp_path / "edges.tsv",
        "id1\tedgeType\tid2\tquality\tsource\n"
        "NCBIGENE:1\tGENE_DIS\tDOID:9352\t0.9\tDISGENET\n"
    )
    return tmp_path


@pytest.fixture
def obl_root_minimal_cols(tmp_path: Path) -> Path:
    """Some releases ship only id<TAB>type and head<TAB>rel<TAB>tail."""
    _write(tmp_path / "nodes.tsv",
        "NCBIGENE:1\tGENE\n"
        "DOID:9352\tDIS\n"
    )
    _write(tmp_path / "edges.tsv",
        "NCBIGENE:1\tGENE_DIS\tDOID:9352\n"
    )
    return tmp_path


def test_loader_raises_on_missing_files(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        OpenBioLinkLoader(tmp_path)


def test_entities_without_header(obl_root_no_header: Path) -> None:
    loader = OpenBioLinkLoader(obl_root_no_header)
    es = list(loader.entities())
    assert len(es) == 4
    assert es[0] == OpenBioLinkEntity(id="NCBIGENE:1", kind="GENE")
    assert {e.kind for e in es} == {"GENE", "DIS", "DRUG"}


def test_entities_with_header_skipped(obl_root_with_header: Path) -> None:
    loader = OpenBioLinkLoader(obl_root_with_header)
    es = list(loader.entities())
    assert [e.id for e in es] == ["NCBIGENE:1", "DOID:9352"]


def test_triples_without_header(obl_root_no_header: Path) -> None:
    loader = OpenBioLinkLoader(obl_root_no_header)
    ts = list(loader.triples())
    assert len(ts) == 3
    assert ts[0] == OpenBioLinkTriple(
        src="NCBIGENE:1", relation="GENE_GENE", dst="NCBIGENE:2",
        quality=1.0, source="INTACT",
    )


def test_triples_with_header_skipped(obl_root_with_header: Path) -> None:
    loader = OpenBioLinkLoader(obl_root_with_header)
    ts = list(loader.triples())
    assert len(ts) == 1
    assert ts[0].quality == 0.9
    assert ts[0].source == "DISGENET"


def test_triples_minimal_cols(obl_root_minimal_cols: Path) -> None:
    """Loader should not crash on 3-column edges (no quality / source)."""
    loader = OpenBioLinkLoader(obl_root_minimal_cols)
    ts = list(loader.triples())
    assert len(ts) == 1
    assert ts[0].quality is None
    assert ts[0].source is None


def test_summary_counts(obl_root_no_header: Path) -> None:
    loader = OpenBioLinkLoader(obl_root_no_header)
    s = loader.summary()
    assert s["n_entities"] == 4
    assert s["n_kinds"] == 3
    assert s["n_triples"] == 3
    assert s["n_relations"] == 3
    assert s["per_kind"]["GENE"] == 2


def test_entity_to_kind(obl_root_no_header: Path) -> None:
    loader = OpenBioLinkLoader(obl_root_no_header)
    e2k = loader.entity_to_kind()
    assert e2k["NCBIGENE:1"] == "GENE"
    assert e2k["DOID:9352"] == "DIS"
