from __future__ import annotations

from pathlib import Path

from graphbase_rag.data.loaders import JsonlQueryGraphLoader, write_jsonl_graphs
from graphbase_rag.data.query_graph import Edge, Node, NodeKind, QueryGraph


def _make_graphs(n: int) -> list[tuple[str, QueryGraph]]:
    pairs: list[tuple[str, QueryGraph]] = []
    for i in range(n):
        nodes = [
            Node(id=f"e:p{i}", kind=NodeKind.ENTITY, label=f"Person {i}"),
            Node(id="?film", kind=NodeKind.VARIABLE),
        ]
        edges = [Edge(src=f"e:p{i}", dst="?film", relation="p:directed")]
        pairs.append((
            f"What films did Person {i} direct?",
            QueryGraph(nodes=nodes, edges=edges, target="?film"),
        ))
    return pairs


def test_jsonl_round_trip(tmp_path: Path) -> None:
    pairs = _make_graphs(5)
    path = tmp_path / "x.jsonl"
    n = write_jsonl_graphs(path, pairs)
    assert n == 5
    loaded = list(JsonlQueryGraphLoader(path))
    assert len(loaded) == 5
    for (u1, g1), (u2, g2) in zip(pairs, loaded, strict=True):
        assert u1 == u2
        assert g1.target == g2.target
        assert g1.num_nodes == g2.num_nodes
        assert g1.num_edges == g2.num_edges
