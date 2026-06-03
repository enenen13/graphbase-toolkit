"""Hetionet v1.0 in-memory KG loader.

Reads ``nodes.tsv`` + ``edges.sif.gz`` from the Hetionet release into Python
objects that downstream consumers (community detection, NMI gate, query
synthesis) can iterate over. For SPARQL access use :class:`SPARQLWrapperEndpoint`
pointed at the Virtuoso instance the TTL is loaded into.

Hetionet identifiers look like ``Compound::DB00316``. We preserve them
verbatim in :attr:`HetionetEntity.id` so they round-trip cleanly with the
TSV release; the Turtle / SPARQL side stores URL-encoded versions of the
same string (see ``scripts/ingest/convert_hetionet_to_ttl.py``).
"""
from __future__ import annotations

import csv
import gzip
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


# Hetionet v1.0 metaedge abbrev -> (source_kind, relation_name, target_kind).
# Mirrors the table in ``scripts/ingest/convert_hetionet_to_ttl.py`` so this
# module stays self-contained — keep the two in sync if Hetionet ever ships a
# new metaedge.
HETIONET_METAEDGES: dict[str, tuple[str, str, str]] = {
    "AdG":   ("Anatomy",             "downregulates", "Gene"),
    "AeG":   ("Anatomy",             "expresses",     "Gene"),
    "AuG":   ("Anatomy",             "upregulates",   "Gene"),
    "CbG":   ("Compound",            "binds",         "Gene"),
    "CcSE":  ("Compound",            "causes",        "Side Effect"),
    "CdG":   ("Compound",            "downregulates", "Gene"),
    "CpD":   ("Compound",            "palliates",     "Disease"),
    "CrC":   ("Compound",            "resembles",     "Compound"),
    "CtD":   ("Compound",            "treats",        "Disease"),
    "CuG":   ("Compound",            "upregulates",   "Gene"),
    "DaG":   ("Disease",             "associates",    "Gene"),
    "DdG":   ("Disease",             "downregulates", "Gene"),
    "DlA":   ("Disease",             "localizes",     "Anatomy"),
    "DpS":   ("Disease",             "presents",      "Symptom"),
    "DrD":   ("Disease",             "resembles",     "Disease"),
    "DuG":   ("Disease",             "upregulates",   "Gene"),
    "GcG":   ("Gene",                "covaries",      "Gene"),
    "GiG":   ("Gene",                "interacts",     "Gene"),
    "GpBP":  ("Gene",                "participates",  "Biological Process"),
    "GpCC":  ("Gene",                "participates",  "Cellular Component"),
    "GpMF":  ("Gene",                "participates",  "Molecular Function"),
    "GpPW":  ("Gene",                "participates",  "Pathway"),
    "Gr>G":  ("Gene",                "regulates",     "Gene"),
    "PCiC":  ("Pharmacologic Class", "includes",      "Compound"),
}


@dataclass(frozen=True)
class HetionetEntity:
    id: str        # original Hetionet id, e.g. "Compound::DB00316"
    name: str
    kind: str      # one of the 11 Hetionet node types (Anatomy / Compound / ...)


@dataclass(frozen=True)
class HetionetTriple:
    src: str       # Hetionet entity id
    relation: str  # canonical name from HETIONET_METAEDGES (e.g. "treats")
    dst: str
    metaedge: str  # abbreviation as recorded in edges.sif


class HetionetKG:
    """Lazy reader over a Hetionet v1.0 TSV release.

    Construction is cheap (just paths); iteration loads on demand. Two passes
    over the edge file are required if both :meth:`entities` and :meth:`triples`
    are consumed, but the file is ~25 MB compressed so this is acceptable for
    Stage-1 work. For the full ``2.25 M edges`` use SPARQL via Virtuoso.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.nodes_path = self.root / "nodes.tsv"
        self.edges_path = self.root / "edges.sif.gz"
        if not self.nodes_path.exists():
            raise FileNotFoundError(
                f"missing {self.nodes_path}; run scripts/ingest/fetch_hetionet.py"
            )
        if not self.edges_path.exists():
            raise FileNotFoundError(
                f"missing {self.edges_path}; run scripts/ingest/fetch_hetionet.py"
            )

    def entities(self) -> Iterator[HetionetEntity]:
        with self.nodes_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                yield HetionetEntity(id=row["id"], name=row["name"], kind=row["kind"])

    def triples(self) -> Iterator[HetionetTriple]:
        with gzip.open(self.edges_path, "rt", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                meta = HETIONET_METAEDGES.get(row["metaedge"])
                if meta is None:
                    continue
                _, rel, _ = meta
                yield HetionetTriple(
                    src=row["source"], relation=rel, dst=row["target"],
                    metaedge=row["metaedge"],
                )

    # -- partitions (used by the NMI gate + region label assignment) ---------

    def entity_to_kind(self) -> dict[str, str]:
        return {e.id: e.kind for e in self.entities()}

    def kind_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in self.entities():
            counts[e.kind] = counts.get(e.kind, 0) + 1
        return counts

    def metaedge_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for t in self.triples():
            counts[t.metaedge] = counts.get(t.metaedge, 0) + 1
        return counts

    # -- summary (for sanity checking) ---------------------------------------

    def summary(self) -> dict[str, int | dict[str, int]]:
        kinds = self.kind_counts()
        edges = self.metaedge_counts()
        return {
            "n_entities":  sum(kinds.values()),
            "n_kinds":     len(kinds),
            "n_triples":   sum(edges.values()),
            "n_metaedges": len(edges),
            "per_kind":    kinds,
            "per_metaedge": edges,
        }
