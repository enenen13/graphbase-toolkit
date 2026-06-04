"""Tests for the DRKG (Drug Repurposing KG) TSV loader."""
from __future__ import annotations

from pathlib import Path

import pytest

from graphbase_rag.kg.drkg import DRKGEntity, DRKGLoader, DRKGTriple, _parse_kind


_SAMPLE_TSV = (
    "Compound::DB00001\tDRUGBANK::treats::Compound:Disease\tDisease::DOID:9352\n"
    "Compound::DB00001\tGNBR::E+::Compound:Gene\tGene::1\n"
    "Gene::1\tINTACT::interacts_with::Gene:Gene\tGene::2\n"
    "Compound::DB00002\tDRUGBANK::treats::Compound:Disease\tDisease::DOID:9352\n"
    "MalformedRow\tno-second-tab\n"  # malformed; should be silently skipped
)


@pytest.fixture
def drkg_root(tmp_path: Path) -> Path:
    (tmp_path / "drkg.tsv").write_text(_SAMPLE_TSV, encoding="utf-8")
    return tmp_path


def test_parse_kind_extracts_prefix() -> None:
    assert _parse_kind("Compound::DB00001") == "Compound"
    assert _parse_kind("Gene::1") == "Gene"
    assert _parse_kind("NoSeparator") == "Unknown"


def test_loader_raises_on_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        DRKGLoader(tmp_path)


def test_triples_skips_malformed_rows(drkg_root: Path) -> None:
    loader = DRKGLoader(drkg_root)
    triples = list(loader.triples())
    assert len(triples) == 4  # malformed row filtered
    assert all(isinstance(t, DRKGTriple) for t in triples)


def test_entities_deduplicate_by_id(drkg_root: Path) -> None:
    loader = DRKGLoader(drkg_root)
    entities = list(loader.entities())
    ids = {e.id for e in entities}
    assert ids == {
        "Compound::DB00001",
        "Compound::DB00002",
        "Disease::DOID:9352",
        "Gene::1",
        "Gene::2",
    }
    assert all(isinstance(e, DRKGEntity) for e in entities)


def test_entity_to_kind_uses_prefix(drkg_root: Path) -> None:
    loader = DRKGLoader(drkg_root)
    e2k = loader.entity_to_kind()
    assert e2k["Compound::DB00001"] == "Compound"
    assert e2k["Disease::DOID:9352"] == "Disease"
    assert e2k["Gene::1"] == "Gene"


def test_summary_reports_counts(drkg_root: Path) -> None:
    loader = DRKGLoader(drkg_root)
    s = loader.summary()
    assert s["n_entities"] == 5
    assert s["n_kinds"] == 3  # Compound, Disease, Gene
    assert s["n_triples"] == 4
    assert s["n_relations"] == 3  # DRUGBANK::treats, GNBR::E+, INTACT::interacts_with
    assert s["per_kind"]["Compound"] == 2
