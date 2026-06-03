"""Dataset loaders that yield :class:`QueryGraph` instances.

Two on-disk formats are supported, both with the same logical schema:

* **jsonl** — one JSON object per line; cheap and grep-friendly; preferred for
  development and small corpora.
* **parquet** — single file with columns ``id``, ``utterance``, ``graph_json``;
  preferred for large corpora and especially for Lustre filesystems (ABCI),
  where many-small-files workloads are metadata-bound.

See [docs/data_format.md](../../../docs/data_format.md) for the canonical
record schema.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Protocol

import jsonlines

from graphbase_rag.data.query_graph import QueryGraph


class QueryGraphLoader(Protocol):
    """Anything that can iterate over (utterance, QueryGraph) pairs."""

    def __iter__(self) -> Iterator[tuple[str, QueryGraph]]: ...


class JsonlQueryGraphLoader:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def __iter__(self) -> Iterator[tuple[str, QueryGraph]]:
        with jsonlines.open(str(self.path)) as reader:
            for item in reader:
                yield item["utterance"], QueryGraph.from_dict(item["graph"])

    def __len__(self) -> int:
        with jsonlines.open(str(self.path)) as reader:
            return sum(1 for _ in reader)


class ParquetQueryGraphLoader:
    """Parquet loader. Requires the ``parquet`` extra: ``pip install -e .[parquet]``.

    Expected columns: ``id`` (str), ``utterance`` (str), ``graph_json`` (str —
    a JSON-encoded :meth:`QueryGraph.to_dict` blob).
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def __iter__(self) -> Iterator[tuple[str, QueryGraph]]:
        import pyarrow.parquet as pq

        table = pq.read_table(str(self.path), columns=["utterance", "graph_json"])
        utterances = table.column("utterance").to_pylist()
        graphs = table.column("graph_json").to_pylist()
        for u, g_json in zip(utterances, graphs, strict=True):
            yield u, QueryGraph.from_dict(json.loads(g_json))

    def __len__(self) -> int:
        import pyarrow.parquet as pq

        return pq.read_metadata(str(self.path)).num_rows


def open_loader(path: str | Path) -> QueryGraphLoader:
    """Pick a loader by file extension."""
    p = Path(path)
    if p.suffix == ".parquet":
        return ParquetQueryGraphLoader(p)
    return JsonlQueryGraphLoader(p)


def iter_batches(
    loader: QueryGraphLoader, batch_size: int
) -> Iterable[list[tuple[str, QueryGraph]]]:
    batch: list[tuple[str, QueryGraph]] = []
    for item in loader:
        batch.append(item)
        if len(batch) == batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def write_jsonl_graphs(
    path: str | Path, items: Iterable[tuple[str, QueryGraph]]
) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with jsonlines.open(str(path), mode="w") as writer:
        for utterance, graph in items:
            writer.write({"utterance": utterance, "graph": graph.to_dict()})
            n += 1
    return n


def write_parquet_graphs(
    path: str | Path,
    items: Iterable[tuple[str, QueryGraph]],
    *,
    ids: Iterable[str] | None = None,
) -> int:
    """Write items to parquet. Requires the ``parquet`` extra."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    items_list = list(items)
    id_list = list(ids) if ids is not None else [f"item_{i}" for i in range(len(items_list))]
    if len(id_list) != len(items_list):
        raise ValueError("ids length must match items length")
    table = pa.table({
        "id": pa.array(id_list, type=pa.string()),
        "utterance": pa.array([u for u, _ in items_list], type=pa.string()),
        "graph_json": pa.array([json.dumps(g.to_dict()) for _, g in items_list], type=pa.string()),
    })
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, str(path))
    return len(items_list)
