from __future__ import annotations

from graphbase_rag.data.query_graph import NodeKind, QueryGraph


def test_basic_shape(tiny_graph: QueryGraph) -> None:
    assert tiny_graph.num_nodes == 3
    assert tiny_graph.num_edges == 2
    assert tiny_graph.target == "?film"


def test_node_lookup(tiny_graph: QueryGraph) -> None:
    n = tiny_graph.node("?film")
    assert n.kind is NodeKind.VARIABLE


def test_neighbors(tiny_graph: QueryGraph) -> None:
    nbrs = tiny_graph.neighbors("?film")
    assert len(nbrs) == 2
