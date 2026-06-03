from __future__ import annotations

from graphbase_rag.data.query_graph import Edge, Node, NodeKind, QueryGraph
from graphbase_rag.schema.constraints import ViolationKind
from graphbase_rag.schema.ontology import Ontology, PropertyDef, TypeDef
from graphbase_rag.schema.validator import SchemaValidator


def _onto() -> Ontology:
    return Ontology(
        types={
            "Person": TypeDef(iri="Person"),
            "Film":   TypeDef(iri="Film"),
            "City":   TypeDef(iri="City"),
        },
        properties={
            "p:directed": PropertyDef(iri="p:directed", domain=("Person",), range=("Film",)),
            "p:born_in": PropertyDef(iri="p:born_in", domain=("Person",), range=("City",), functional=True),
        },
    )


def _wf_graph() -> QueryGraph:
    director = Node(id="e:t", kind=NodeKind.ENTITY, metadata={"types": ["Person"]})
    film_var = Node(id="?film", kind=NodeKind.VARIABLE)
    return QueryGraph(
        nodes=[film_var, director],
        edges=[Edge(src=director.id, dst=film_var.id, relation="p:directed")],
        target=film_var.id,
    )


def test_well_formed_graph_passes() -> None:
    rep = SchemaValidator(_onto()).validate(_wf_graph())
    assert rep.is_clean, rep.violations


def test_unknown_relation_detected() -> None:
    g = _wf_graph()
    g.edges = [Edge(src="e:t", dst="?film", relation="p:bogus")]
    rep = SchemaValidator(_onto()).validate(g)
    kinds = {v.kind for v in rep.violations}
    assert ViolationKind.UNKNOWN_RELATION in kinds


def test_domain_mismatch_detected() -> None:
    onto = _onto()
    g = _wf_graph()
    # mark director as a Film, breaking p:directed.domain={Person}
    g.nodes = [
        Node(id="e:t", kind=NodeKind.ENTITY, metadata={"types": ["Film"]})
        if n.id == "e:t" else n
        for n in g.nodes
    ]
    rep = SchemaValidator(onto).validate(g)
    assert any(v.kind is ViolationKind.DOMAIN_MISMATCH for v in rep.violations)


def test_functional_violation_detected() -> None:
    onto = _onto()
    person = Node(id="e:p", kind=NodeKind.ENTITY, metadata={"types": ["Person"]})
    city1 = Node(id="e:c1", kind=NodeKind.ENTITY, metadata={"types": ["City"]})
    city2 = Node(id="e:c2", kind=NodeKind.ENTITY, metadata={"types": ["City"]})
    g = QueryGraph(
        nodes=[person, city1, city2],
        edges=[
            Edge(src=person.id, dst=city1.id, relation="p:born_in"),
            Edge(src=person.id, dst=city2.id, relation="p:born_in"),
        ],
        target=person.id,
    )
    rep = SchemaValidator(onto).validate(g)
    assert sum(1 for v in rep.violations if v.kind is ViolationKind.FUNCTIONAL_VIOLATION) == 2


def test_disconnected_target_flagged() -> None:
    onto = _onto()
    g = QueryGraph(
        nodes=[Node(id="?film", kind=NodeKind.VARIABLE)],
        edges=[],
        target="?film",
    )
    rep = SchemaValidator(onto).validate(g)
    assert any(v.kind is ViolationKind.DISCONNECTED_TARGET for v in rep.violations)


def test_dangling_variable_flagged() -> None:
    onto = _onto()
    g = _wf_graph()
    g.nodes = [*g.nodes, Node(id="?orphan", kind=NodeKind.VARIABLE)]
    rep = SchemaValidator(onto).validate(g)
    assert any(
        v.kind is ViolationKind.DANGLING_VARIABLE and v.element_id == "?orphan"
        for v in rep.violations
    )
