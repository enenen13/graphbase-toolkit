from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pyarrow", reason="pyarrow extension not loadable in this env")

from graphbase_rag.data.loaders import (  # noqa: E402
    JsonlQueryGraphLoader,
    ParquetQueryGraphLoader,
    open_loader,
    write_jsonl_graphs,
    write_parquet_graphs,
)
from graphbase_rag.data.query_graph import Edge, Node, NodeKind, QueryGraph  # noqa: E402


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


def test_parquet_round_trip(tmp_path: Path) -> None:
    pairs = _make_graphs(5)
    out = tmp_path / "x.parquet"
    n = write_parquet_graphs(out, pairs)
    assert n == 5
    loaded = list(ParquetQueryGraphLoader(out))
    assert len(loaded) == 5
    for (u1, g1), (u2, g2) in zip(pairs, loaded, strict=True):
        assert u1 == u2
        assert g1.target == g2.target
        assert g1.num_nodes == g2.num_nodes
        assert g1.num_edges == g2.num_edges


def test_open_loader_dispatches_by_suffix(tmp_path: Path) -> None:
    pairs = _make_graphs(3)
    jl = tmp_path / "a.jsonl"
    pq = tmp_path / "b.parquet"
    write_jsonl_graphs(jl, pairs)
    write_parquet_graphs(pq, pairs)
    assert isinstance(open_loader(jl), JsonlQueryGraphLoader)
    assert isinstance(open_loader(pq), ParquetQueryGraphLoader)
    assert len(list(open_loader(jl))) == len(list(open_loader(pq))) == 3
