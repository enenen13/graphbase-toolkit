"""SPARQL endpoint abstraction with two backends.

* :class:`InMemoryRdflibEndpoint` — small ``rdflib.Graph`` you populate with
  triples; perfect for tests and the synthetic-KG demo.
* :class:`SPARQLWrapperEndpoint` — talks HTTP to a live triplestore (Virtuoso,
  Blazegraph, Apache Jena Fuseki, or hosted endpoints like Wikidata's).

Both return a uniform :class:`QueryResult` that the retrieval-deviation scorer
consumes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Protocol


@dataclass
class QueryResult:
    bindings: list[dict[str, str]]  # variable name -> bound value
    answers: list[str] = field(default_factory=list)  # convenience: target column

    @property
    def num_answers(self) -> int:
        return len(self.answers)

    @property
    def is_empty(self) -> bool:
        return not self.answers


class KGEndpoint(Protocol):
    def select(self, sparql: str, *, target: str) -> QueryResult: ...


class InMemoryRdflibEndpoint:
    """Thin wrapper over an in-process rdflib.Graph.

    The ``target`` argument is the variable name (with or without leading ``?``)
    whose column we surface as :attr:`QueryResult.answers`.
    """

    def __init__(self) -> None:
        import rdflib

        self._graph = rdflib.Graph()

    def add_triples(self, triples: Iterable[tuple[str, str, str]]) -> int:
        """Add ``(s, p, o)`` triples. Strings become IRIs under the gbrag namespace."""
        import rdflib

        from graphbase_rag.kg.constants import GBRAG_NS

        n = 0
        for s, p, o in triples:
            su = rdflib.URIRef(self._iri(s, GBRAG_NS))
            pu = rdflib.URIRef(self._iri(p, GBRAG_NS))
            ou = rdflib.URIRef(self._iri(o, GBRAG_NS))
            self._graph.add((su, pu, ou))
            n += 1
        return n

    @staticmethod
    def _iri(term: str, ns: str) -> str:
        if term.startswith("http://") or term.startswith("urn:"):
            return term
        # mirror the sparql converter's IRI scheme
        return f"{ns}{term.replace(':', '/')}"

    def select(self, sparql: str, *, target: str) -> QueryResult:
        target_var = target.lstrip("?")
        try:
            qres = self._graph.query(sparql)
        except Exception as e:  # rdflib parser / executor error
            raise RuntimeError(f"rdflib query failed: {e}\n--- sparql ---\n{sparql}") from e
        bindings: list[dict[str, str]] = []
        answers: list[str] = []
        for row in qres:
            mapping = {str(v): str(row[v]) for v in qres.vars or []}  # type: ignore[union-attr]
            bindings.append(mapping)
            if target_var in mapping:
                answers.append(mapping[target_var])
        return QueryResult(bindings=bindings, answers=answers)


class SPARQLWrapperEndpoint:
    """HTTP-backed endpoint, for Virtuoso / Wikidata / Blazegraph / Fuseki."""

    def __init__(self, url: str, *, timeout: int = 30, user_agent: str = "graphbase-rag/0.1") -> None:
        from SPARQLWrapper import JSON, SPARQLWrapper

        self._sw = SPARQLWrapper(url, agent=user_agent)
        self._sw.setReturnFormat(JSON)
        self._sw.setTimeout(timeout)

    def select(self, sparql: str, *, target: str) -> QueryResult:
        target_var = target.lstrip("?")
        self._sw.setQuery(sparql)
        try:
            raw = self._sw.queryAndConvert()
        except Exception as e:
            raise RuntimeError(f"SPARQL HTTP query failed: {e}") from e
        bindings: list[dict[str, str]] = []
        answers: list[str] = []
        for b in raw.get("results", {}).get("bindings", []):  # type: ignore[union-attr]
            mapping = {k: v.get("value", "") for k, v in b.items()}
            bindings.append(mapping)
            if target_var in mapping:
                answers.append(mapping[target_var])
        return QueryResult(bindings=bindings, answers=answers)
