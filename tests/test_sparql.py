from __future__ import annotations

from graphbase_rag.data.query_graph import Edge, Node, NodeKind, QueryGraph
from graphbase_rag.kg.sparql import to_sparql_select


def _g() -> QueryGraph:
    director = Node(id="e:tarantino", kind=NodeKind.ENTITY, metadata={"types": ["Person"]})
    film_var = Node(id="?film", kind=NodeKind.VARIABLE)
    return QueryGraph(
        nodes=[film_var, director],
        edges=[Edge(src=director.id, dst=film_var.id, relation="p:directed")],
        target=film_var.id,
    )


def test_emits_select_target() -> None:
    out = to_sparql_select(_g())
    assert "SELECT DISTINCT ?film" in out.query
    assert "e:tarantino p:directed ?film ." in out.query


def test_includes_default_prefixes() -> None:
    out = to_sparql_select(_g())
    assert "PREFIX e:" in out.query
    assert "PREFIX p:" in out.query
    assert "PREFIX rdf:" in out.query


def test_variable_type_constraint_emitted() -> None:
    g = _g()
    g.nodes = [
        Node(id="?film", kind=NodeKind.VARIABLE, metadata={"types": ["Film"]}),
        Node(id="e:tarantino", kind=NodeKind.ENTITY, metadata={"types": ["Person"]}),
    ]
    out = to_sparql_select(g)
    assert "?film rdf:type t:Film ." in out.query


def test_limit_appended_when_requested() -> None:
    out = to_sparql_select(_g(), limit=10)
    assert "LIMIT 10" in out.query


def test_filter_pass_through() -> None:
    g = _g()
    g.filters = [{"sparql": "?film != e:bogus"}]
    out = to_sparql_select(g)
    assert "FILTER(?film != e:bogus)" in out.query
