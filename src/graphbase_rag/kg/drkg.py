"""DRKG (Drug Repurposing Knowledge Graph) in-memory loader.

DRKG ships as a single TSV file (``drkg.tsv``) with the format::

    node1\\trelation\\tnode2

where ``node1`` and ``node2`` are ``<Kind>::<ID>`` (e.g.
``Compound::DB00001``, ``Gene::1``) and ``relation`` is a full triple-typed
key encoding the source database and edge type, e.g.
``DRUGBANK::treats::Compound:Disease`` or ``GNBR::E+::Gene:Disease``.

DRKG draws from 6 source databases (DrugBank, GNBR, Hetionet, IntAct,
DGIdb, STRING) and unifies their edges. There are 13 entity kinds and 107
relation types — large enough that we resolve "kind from id prefix" only,
without an external ontology file.

Source: Ioannidis et al., 2020 (https://github.com/gnn4dr/DRKG).
"""
from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DRKGEntity:
    id: str        # original DRKG id, e.g. "Compound::DB00001"
    kind: str      # parsed prefix, e.g. "Compound"


@dataclass(frozen=True)
class DRKGTriple:
    src: str       # full DRKG id (with kind prefix)
    relation: str  # full relation key, e.g. "DRUGBANK::treats::Compound:Disease"
    dst: str


def _parse_kind(node_id: str) -> str:
    """Pull the ``Kind`` prefix from ``Kind::ID``.

    Falls back to ``"Unknown"`` if the separator is missing (defensive — DRKG
    is meant to always use ``::``, but a future release might drift).
    """
    if "::" in node_id:
        return node_id.split("::", 1)[0]
    return "Unknown"


class DRKGLoader:
    """Lazy TSV reader over DRKG.

    Iterating either ``entities`` or ``triples`` re-opens the file. For
    repeated full passes (e.g. community detection + summary in one script)
    callers should materialise the iterator once.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.tsv_path = self.root / "drkg.tsv"
        if not self.tsv_path.exists():
            raise FileNotFoundError(
                f"missing {self.tsv_path}; run scripts/ingest/fetch_drkg.py"
            )

    def triples(self) -> Iterator[DRKGTriple]:
        with self.tsv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            for row in reader:
                if len(row) != 3:
                    continue
                src, relation, dst = row
                yield DRKGTriple(src=src, relation=relation, dst=dst)

    def entities(self) -> Iterator[DRKGEntity]:
        """Stream unique entities by deduping on first occurrence in ``triples()``.

        DRKG doesn't ship a separate nodes file, so we recover the entity set
        from the edges. Memory cost: one set of ~97 k ids.
        """
        seen: set[str] = set()
        for t in self.triples():
            for nid in (t.src, t.dst):
                if nid not in seen:
                    seen.add(nid)
                    yield DRKGEntity(id=nid, kind=_parse_kind(nid))

    # -- partitions ----------------------------------------------------------

    def entity_to_kind(self) -> dict[str, str]:
        return {e.id: e.kind for e in self.entities()}

    def kind_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in self.entities():
            counts[e.kind] = counts.get(e.kind, 0) + 1
        return counts

    def relation_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for t in self.triples():
            counts[t.relation] = counts.get(t.relation, 0) + 1
        return counts

    # -- summary -------------------------------------------------------------

    def summary(self) -> dict[str, int | dict[str, int]]:
        kinds: dict[str, int] = {}
        relations: dict[str, int] = {}
        n_triples = 0
        seen: set[str] = set()
        for t in self.triples():
            n_triples += 1
            relations[t.relation] = relations.get(t.relation, 0) + 1
            for nid in (t.src, t.dst):
                if nid not in seen:
                    seen.add(nid)
                    k = _parse_kind(nid)
                    kinds[k] = kinds.get(k, 0) + 1
        return {
            "n_entities":  len(seen),
            "n_kinds":     len(kinds),
            "n_triples":   n_triples,
            "n_relations": len(relations),
            "per_kind":    kinds,
            "per_relation": relations,
        }
