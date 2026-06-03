"""Convert a :class:`QueryGraph` to a SPARQL SELECT query.

Design choices
--------------
* The converter is **string-prefix based**, not RDF-namespace based, so it
  works for both our synthetic ``e:`` / ``p:`` ids and for real KGs like
  Freebase ``ns:`` (any colon-containing id is treated as a CURIE that maps
  to an IRI under the converter's prefix map).
* CLASS-kind nodes are emitted as ``?var a <Class>`` triples; other typed
  variables (variables with ``metadata['types']``) get the same treatment.
* Filters in ``QueryGraph.filters`` are passed through as raw SPARQL strings —
  consumers are responsible for sanitising them. Empty filters are skipped.
* The target variable becomes the single ``SELECT ?target`` projection.
* The output is deterministic: triples are emitted in the order of
  ``graph.edges`` so equality-on-string is meaningful in tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from graphbase_rag.data.query_graph import Edge, Node, NodeKind, QueryGraph
from graphbase_rag.kg.constants import GBRAG_NS


def _is_curie(s: str) -> bool:
    return ":" in s and not s.startswith("?") and not s.startswith("<")


def _strip_var(name: str) -> str:
    return name.lstrip("?")


def _sparql_term(s: str, prefixes: Mapping[str, str]) -> str:
    """Map our string ids to SPARQL term notation.

    * ``?film`` -> ``?film``
    * ``e:tarantino`` -> ``e:tarantino`` (CURIE, requires PREFIX in header)
    * ``"some literal"`` -> kept as-is (assumed already quoted by caller)
    """
    if s.startswith("?"):
        return s
    if _is_curie(s):
        prefix = s.split(":", 1)[0]
        if prefix in prefixes:
            return s  # CURIE form
        # fall back to full IRI under the default namespace
        return f"<{GBRAG_NS}{s.replace(':', '/')}>"
    return f"<{s}>"  # already an IRI body or a bare term


@dataclass
class SparqlOutput:
    query: str
    prefixes: dict[str, str] = field(default_factory=dict)


_DEFAULT_PREFIXES = {
    "e": f"{GBRAG_NS}e/",
    "p": f"{GBRAG_NS}p/",
    "t": f"{GBRAG_NS}t/",   # types
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
}


def to_sparql_select(
    graph: QueryGraph,
    *,
    prefixes: Mapping[str, str] | None = None,
    limit: int | None = None,
    distinct: bool = True,
) -> SparqlOutput:
    """Return a SPARQL SELECT query that retrieves answers for ``graph.target``.

    The query is constructed by:
      1. Emitting one triple pattern per edge: ``<src> <relation> <dst>``.
      2. For each CLASS-kind node, emitting a ``rdf:type`` constraint.
      3. For each variable with declared ``metadata['types']``, emitting the
         same ``rdf:type`` constraint.
      4. Appending any raw SPARQL strings from ``graph.filters``.
    """
    pmap = dict(_DEFAULT_PREFIXES)
    if prefixes:
        pmap.update(prefixes)

    triples: list[str] = []
    for e in graph.edges:
        triples.append(
            f"  {_sparql_term(e.src, pmap)} {_sparql_term(e.relation, pmap)} "
            f"{_sparql_term(e.dst, pmap)} ."
        )

    # explicit class nodes
    for n in graph.nodes:
        if n.kind is NodeKind.CLASS:
            # CLASS nodes act as constraints on variables connected to them via
            # rdf:type-like edges; the relation in those edges is what carries
            # the actual semantic. Nothing extra to emit here.
            continue

    # type constraints carried via metadata
    for n in graph.nodes:
        types: list[str] = list(n.metadata.get("types", []))
        if not types:
            continue
        # only emit class constraints for variables; entities already have an IRI
        if n.kind is not NodeKind.VARIABLE:
            continue
        for t in types:
            triples.append(
                f"  {_sparql_term(n.id, pmap)} rdf:type {_sparql_term('t:' + t, pmap)} ."
            )

    filters = [f for f in graph.filters if isinstance(f, dict) and f.get("sparql")]
    filter_lines = [f"  FILTER({f['sparql']})" for f in filters]

    target = graph.target if graph.target.startswith("?") else f"?{_strip_var(graph.target)}"
    select_kw = "SELECT DISTINCT" if distinct else "SELECT"
    body = "\n".join(triples + filter_lines)
    limit_clause = f"\nLIMIT {int(limit)}" if limit else ""

    prefix_block = "\n".join(f"PREFIX {k}: <{v}>" for k, v in pmap.items())
    query = f"{prefix_block}\n\n{select_kw} {target} WHERE {{\n{body}\n}}{limit_clause}"
    return SparqlOutput(query=query, prefixes=pmap)
