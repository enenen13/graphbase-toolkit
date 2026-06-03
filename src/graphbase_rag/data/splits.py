"""Train/val/test split helpers, including compositional-generalisation splits."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from graphbase_rag.data.query_graph import QueryGraph


@dataclass
class Split:
    train: list[tuple[str, QueryGraph]]
    val: list[tuple[str, QueryGraph]]
    test: list[tuple[str, QueryGraph]]


def iid_split(
    items: Sequence[tuple[str, QueryGraph]],
    val_frac: float = 0.1,
    test_frac: float = 0.1,
    seed: int = 0,
) -> Split:
    raise NotImplementedError("TODO: implement seeded i.i.d. split")
