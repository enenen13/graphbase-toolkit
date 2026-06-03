"""Core data model: a KGQA query graph.

A query graph is the canonical structural representation of a SPARQL/lambda-DCS
query: typed nodes (entities, variables, literals, classes) connected by typed
edges (relations / properties) with optional aggregation and filter
annotations. The whole pipeline (scoring, attribution, clarification) operates
on this object.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class NodeKind(str, Enum):
    ENTITY = "entity"        # grounded KG entity (e.g. Q42)
    VARIABLE = "variable"    # the answer variable or an intermediate ?x
    LITERAL = "literal"      # string / number / date constant
    CLASS = "class"          # type constraint (?x a :Film)
    AGGREGATE = "aggregate"  # COUNT, MAX, ...


@dataclass(frozen=True)
class Node:
    id: str
    kind: NodeKind
    label: str | None = None
    datatype: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "label": self.label,
            "datatype": self.datatype,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Node:
        return cls(
            id=d["id"],
            kind=NodeKind(d["kind"]),
            label=d.get("label"),
            datatype=d.get("datatype"),
            metadata=dict(d.get("metadata", {})),
        )


@dataclass(frozen=True)
class Variable(Node):
    """Convenience constructor — a variable is just a Node with kind=VARIABLE."""

    def __post_init__(self) -> None:
        if self.kind is not NodeKind.VARIABLE:
            raise ValueError("Variable.kind must be NodeKind.VARIABLE")


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    relation: str
    inverse: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        """Canonical id used by scoring/attribution. Stable under graph edits."""
        return f"edge:{self.src}>{self.relation}>{self.dst}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "src": self.src,
            "dst": self.dst,
            "relation": self.relation,
            "inverse": self.inverse,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Edge:
        return cls(
            src=d["src"],
            dst=d["dst"],
            relation=d["relation"],
            inverse=bool(d.get("inverse", False)),
            metadata=dict(d.get("metadata", {})),
        )


@dataclass
class QueryGraph:
    """Typed, directed multigraph representing a KGQA query."""

    nodes: list[Node]
    edges: list[Edge]
    target: str  # node id of the answer variable
    filters: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def node(self, node_id: str) -> Node:
        for n in self.nodes:
            if n.id == node_id:
                return n
        raise KeyError(node_id)

    def has_node(self, node_id: str) -> bool:
        return any(n.id == node_id for n in self.nodes)

    def neighbors(self, node_id: str) -> list[Edge]:
        return [e for e in self.edges if e.src == node_id or e.dst == node_id]

    def degree(self, node_id: str) -> int:
        return len(self.neighbors(node_id))

    @property
    def num_nodes(self) -> int:
        return len(self.nodes)

    @property
    def num_edges(self) -> int:
        return len(self.edges)

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "target": self.target,
            "filters": list(self.filters),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> QueryGraph:
        return cls(
            nodes=[Node.from_dict(n) for n in d["nodes"]],
            edges=[Edge.from_dict(e) for e in d["edges"]],
            target=d["target"],
            filters=list(d.get("filters", [])),
            metadata=dict(d.get("metadata", {})),
        )
