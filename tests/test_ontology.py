from __future__ import annotations

from graphbase_rag.schema.ontology import Ontology, TypeDef


def test_subtype_transitive() -> None:
    onto = Ontology(
        types={
            "Film":     TypeDef(iri="Film",     parents=("CreativeWork",)),
            "CreativeWork": TypeDef(iri="CreativeWork", parents=("Thing",)),
            "Thing":    TypeDef(iri="Thing"),
            "Person":   TypeDef(iri="Person",   parents=("Thing",)),
        }
    )
    assert onto.is_subtype("Film", "Film")
    assert onto.is_subtype("Film", "CreativeWork")
    assert onto.is_subtype("Film", "Thing")
    assert not onto.is_subtype("Film", "Person")
