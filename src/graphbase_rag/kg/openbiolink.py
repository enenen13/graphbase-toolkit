"""OpenBioLink (Breit+ Bioinformatics 2020) in-memory KG loader.

OpenBioLink HQ_DIR ships two tab-separated files:

* ``nodes.tsv`` — ``id<TAB>type`` per line (with optional header)
* ``edges.tsv`` — ``head<TAB>edge_type<TAB>tail<TAB>quality<TAB>source``

Entity ids are CURIEs like ``NCBIGENE:1``, ``DOID:1240``,
``PUBCHEM.COMPOUND:5957`` — the prefix encodes the namespace. The ``type``
column in ``nodes.tsv`` is the canonical kind (one of 7: GENE, DRUG, DIS,
GO, HPO, ANAT, PATHWAY) that we use as the partition key for the NMI gate.

This loader is defensive against:
 - presence/absence of a header row
 - extra trailing columns (some releases add a provenance column)
 - inconsistent line endings
"""
from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class OpenBioLinkEntity:
    id: str        # CURIE, e.g. "NCBIGENE:1"
    kind: str      # canonical type from nodes.tsv (GENE / DRUG / DIS / ...)


@dataclass(frozen=True)
class OpenBioLinkTriple:
    src: str
    relation: str  # canonical edge_type, e.g. "GENE_DIS"
    dst: str
    quality: float | None = None  # may be missing in some releases
    source: str | None = None


def _looks_like_header(row: list[str], expected: list[str]) -> bool:
    """Heuristic: header rows often equal lowercase column names."""
    if len(row) < len(expected):
        return False
    lo = [c.strip().lower() for c in row[: len(expected)]]
    return lo == [c.lower() for c in expected]


class OpenBioLinkLoader:
    """Lazy reader over OpenBioLink HQ_DIR.

    Construction is cheap; iteration loads on demand. Like
    :class:`HetionetKG`, two passes over the edges file are needed if
    both ``entities`` and ``triples`` are consumed.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.nodes_path = self.root / "nodes.tsv"
        self.edges_path = self.root / "edges.tsv"
        if not self.nodes_path.exists():
            raise FileNotFoundError(
                f"missing {self.nodes_path}; run scripts/ingest/fetch_openbiolink.py"
            )
        if not self.edges_path.exists():
            raise FileNotFoundError(
                f"missing {self.edges_path}; run scripts/ingest/fetch_openbiolink.py"
            )

    def entities(self) -> Iterator[OpenBioLinkEntity]:
        with self.nodes_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            first = True
            for row in reader:
                if not row or len(row) < 2:
                    continue
                if first:
                    first = False
                    if _looks_like_header(row, ["id", "type"]):
                        continue
                yield OpenBioLinkEntity(id=row[0], kind=row[1])

    def triples(self) -> Iterator[OpenBioLinkTriple]:
        with self.edges_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            first = True
            for row in reader:
                if not row or len(row) < 3:
                    continue
                if first:
                    first = False
                    if _looks_like_header(row, ["id1", "edgetype", "id2"]):
                        continue
                src, relation, dst = row[0], row[1], row[2]
                quality = None
                source = None
                if len(row) >= 4:
                    try:
                        quality = float(row[3])
                    except ValueError:
                        quality = None
                if len(row) >= 5:
                    source = row[4] or None
                yield OpenBioLinkTriple(
                    src=src, relation=relation, dst=dst,
                    quality=quality, source=source,
                )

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
        kinds = self.kind_counts()
        relations = self.relation_counts()
        return {
            "n_entities":   sum(kinds.values()),
            "n_kinds":      len(kinds),
            "n_triples":    sum(relations.values()),
            "n_relations":  len(relations),
            "per_kind":     kinds,
            "per_relation": relations,
        }
