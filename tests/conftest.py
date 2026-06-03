from __future__ import annotations

import pytest

from graphbase_rag.data.query_graph import Edge, Node, NodeKind, QueryGraph


@pytest.fixture
def tiny_graph() -> QueryGraph:
    """A two-edge graph: Tarantino --directed--> ?film --starring--> Uma."""
    nodes = [
        Node(id="e:tarantino", kind=NodeKind.ENTITY, label="Quentin Tarantino"),
        Node(id="?film", kind=NodeKind.VARIABLE),
        Node(id="e:uma", kind=NodeKind.ENTITY, label="Uma Thurman"),
    ]
    edges = [
        Edge(src="e:tarantino", dst="?film", relation="film.director.films_directed"),
        Edge(src="?film", dst="e:uma", relation="film.film.starring"),
    ]
    return QueryGraph(nodes=nodes, edges=edges, target="?film")
