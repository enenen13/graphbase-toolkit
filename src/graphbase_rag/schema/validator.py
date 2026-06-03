"""Schema validator.

Given an :class:`Ontology` and a :class:`QueryGraph`, returns a structured
:class:`ViolationReport`. Severities are tuned so that hard structural defects
(unknown relation, disconnected target) dominate softer ones (untyped variable).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from graphbase_rag.data.query_graph import Edge, NodeKind, QueryGraph
from graphbase_rag.schema.constraints import ConstraintViolation, ViolationKind
from graphbase_rag.schema.ontology import Ontology

# Severity weights — exposed for tuning.
SEVERITY = {
    ViolationKind.UNKNOWN_RELATION: 2.0,
    ViolationKind.UNKNOWN_TYPE: 1.0,
    ViolationKind.DOMAIN_MISMATCH: 1.5,
    ViolationKind.RANGE_MISMATCH: 1.5,
    ViolationKind.FUNCTIONAL_VIOLATION: 1.0,
    ViolationKind.DISCONNECTED_TARGET: 3.0,
    ViolationKind.DANGLING_VARIABLE: 1.5,
    ViolationKind.UNTYPED_VARIABLE: 0.5,
}


@dataclass
class ViolationReport:
    violations: list[ConstraintViolation] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        return not self.violations

    def by_element(self) -> dict[str, list[ConstraintViolation]]:
        out: dict[str, list[ConstraintViolation]] = {}
        for v in self.violations:
            out.setdefault(v.element_id, []).append(v)
        return out

    def total_severity(self) -> float:
        return sum(v.severity for v in self.violations)


class SchemaValidator:
    def __init__(self, ontology: Ontology) -> None:
        self.ontology = ontology

    # -- public --------------------------------------------------------------

    def validate(self, graph: QueryGraph) -> ViolationReport:
        violations: list[ConstraintViolation] = []
        violations.extend(self._check_node_types(graph))
        violations.extend(self._check_edges(graph))
        violations.extend(self._check_functional(graph))
        violations.extend(self._check_target_reachability(graph))
        violations.extend(self._check_variables(graph))
        return ViolationReport(violations=violations)

    # -- checks --------------------------------------------------------------

    def _check_node_types(self, graph: QueryGraph) -> list[ConstraintViolation]:
        out: list[ConstraintViolation] = []
        for n in graph.nodes:
            if n.kind is NodeKind.CLASS and n.id not in self.ontology.types:
                out.append(self._mk(ViolationKind.UNKNOWN_TYPE, n.id, f"class {n.id!r} not in ontology"))
            if n.kind is NodeKind.ENTITY:
                for t in n.metadata.get("types", []):
                    if t not in self.ontology.types:
                        out.append(self._mk(ViolationKind.UNKNOWN_TYPE, n.id, f"entity type {t!r} unknown"))
        return out

    def _check_edges(self, graph: QueryGraph) -> list[ConstraintViolation]:
        out: list[ConstraintViolation] = []
        for e in graph.edges:
            prop = self.ontology.properties.get(e.relation)
            if prop is None:
                out.append(self._mk(ViolationKind.UNKNOWN_RELATION, e.id, f"relation {e.relation!r} unknown"))
                continue
            src = graph.node(e.src) if graph.has_node(e.src) else None
            dst = graph.node(e.dst) if graph.has_node(e.dst) else None
            if src is not None and src.kind is NodeKind.ENTITY:
                src_types = src.metadata.get("types", [])
                if src_types and prop.domain and not self._any_subtype(src_types, prop.domain):
                    out.append(
                        self._mk(
                            ViolationKind.DOMAIN_MISMATCH,
                            e.id,
                            f"{src.id} types {src_types} not in domain {list(prop.domain)}",
                        )
                    )
            if dst is not None and dst.kind is NodeKind.ENTITY:
                dst_types = dst.metadata.get("types", [])
                if dst_types and prop.range and not self._any_subtype(dst_types, prop.range):
                    out.append(
                        self._mk(
                            ViolationKind.RANGE_MISMATCH,
                            e.id,
                            f"{dst.id} types {dst_types} not in range {list(prop.range)}",
                        )
                    )
        return out

    def _check_functional(self, graph: QueryGraph) -> list[ConstraintViolation]:
        out: list[ConstraintViolation] = []
        groups: dict[tuple[str, str], list[Edge]] = defaultdict(list)
        for e in graph.edges:
            prop = self.ontology.properties.get(e.relation)
            if prop is None or not prop.functional:
                continue
            groups[(e.src, e.relation)].append(e)
        for (_src, _rel), edges in groups.items():
            if len(edges) > 1:
                for e in edges:
                    out.append(
                        self._mk(
                            ViolationKind.FUNCTIONAL_VIOLATION,
                            e.id,
                            f"{len(edges)} outgoing edges with functional relation {e.relation!r}",
                        )
                    )
        return out

    def _check_target_reachability(self, graph: QueryGraph) -> list[ConstraintViolation]:
        if not graph.has_node(graph.target):
            return [self._mk(ViolationKind.DISCONNECTED_TARGET, graph.target, "target node missing")]
        if graph.degree(graph.target) == 0:
            return [self._mk(ViolationKind.DISCONNECTED_TARGET, graph.target, "target has no incident edges")]
        # connected component containing the target
        adj: dict[str, list[str]] = defaultdict(list)
        for e in graph.edges:
            adj[e.src].append(e.dst)
            adj[e.dst].append(e.src)
        seen = {graph.target}
        stack = [graph.target]
        while stack:
            cur = stack.pop()
            for nxt in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        grounded = {n.id for n in graph.nodes if n.kind is NodeKind.ENTITY}
        if grounded and not (grounded & seen):
            return [
                self._mk(
                    ViolationKind.DISCONNECTED_TARGET,
                    graph.target,
                    "no grounded entity reachable from target",
                )
            ]
        return []

    def _check_variables(self, graph: QueryGraph) -> list[ConstraintViolation]:
        out: list[ConstraintViolation] = []
        for n in graph.nodes:
            if n.kind is not NodeKind.VARIABLE:
                continue
            incident = graph.neighbors(n.id)
            if not incident:
                out.append(self._mk(ViolationKind.DANGLING_VARIABLE, n.id, "variable with no incident edge"))
                continue
            if n.id != graph.target and len(incident) < 2:
                # a non-target variable touched by exactly one edge can't be resolved
                out.append(self._mk(ViolationKind.DANGLING_VARIABLE, n.id, "non-target variable with degree 1"))
            if not self._variable_has_inferable_type(graph, n.id, incident):
                out.append(self._mk(ViolationKind.UNTYPED_VARIABLE, n.id, "no class constraint and no typed relation"))
        return out

    # -- helpers -------------------------------------------------------------

    def _variable_has_inferable_type(
        self, graph: QueryGraph, var_id: str, incident: list[Edge]
    ) -> bool:
        # explicit type constraint via a CLASS-kind neighbour
        for e in incident:
            other_id = e.dst if e.src == var_id else e.src
            if not graph.has_node(other_id):
                continue
            if graph.node(other_id).kind is NodeKind.CLASS:
                return True
        # or some incident edge whose property has a non-empty domain/range in the ontology
        for e in incident:
            prop = self.ontology.properties.get(e.relation)
            if prop is None:
                continue
            if (e.src == var_id and prop.domain) or (e.dst == var_id and prop.range):
                return True
        return False

    def _any_subtype(self, candidate_types: list[str], allowed: tuple[str, ...]) -> bool:
        for c in candidate_types:
            for a in allowed:
                if self.ontology.is_subtype(c, a):
                    return True
        return False

    def _mk(self, kind: ViolationKind, element_id: str, detail: str) -> ConstraintViolation:
        return ConstraintViolation(
            kind=kind, element_id=element_id, severity=SEVERITY[kind], detail=detail
        )
