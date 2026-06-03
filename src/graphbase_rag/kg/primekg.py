"""PrimeKG v2.1 in-memory KG loader.

Reads ``kg.csv`` into Python objects mirroring the Hetionet reader's API
(:mod:`graphbase_rag.kg.hetionet`). Entity ids are
``"{source}::{primekg_id}"`` to match the TTL converter's IRI scheme and
avoid id collisions across knowledge sources (DrugBank vs MONDO etc.).
"""
from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


# The 30 relations distributed by PrimeKG v2.1. Each row of kg.csv has
# ``relation`` (canonical) and ``display_relation`` (human-readable); we use
# the canonical form throughout.
#
# NB: PrimeKG ships these relations alongside their canonical types but does
# not always preserve a strict (domain, range) pairing — the same relation
# can appear with different node-type combinations (e.g. ``ppi`` between two
# ``gene/protein`` nodes; ``contraindication`` between drug+disease etc.).
# We don't hard-code a domain/range table for that reason; the ontology
# is reconstructed from the corpus at load time.

@dataclass(frozen=True)
class PrimeKGEntity:
    id: str         # "{source}::{primekg_id}", e.g. "DrugBank::DB00945"
    name: str
    kind: str       # one of the 10 PrimeKG node types


@dataclass(frozen=True)
class PrimeKGTriple:
    src: str        # PrimeKG entity id (with source prefix)
    relation: str   # canonical relation name from kg.csv
    dst: str
    display_relation: str = ""


class PrimeKGCSV:
    """Streaming reader over PrimeKG ``kg.csv``.

    The TSV is ~500 MB; iteration is lazy. For SPARQL queries against the
    full KG use the Virtuoso instance loaded via
    ``scripts/virtuoso/load_primekg.sql``.
    """

    def __init__(self, csv_path: str | Path) -> None:
        self.csv_path = Path(csv_path)
        if not self.csv_path.exists():
            raise FileNotFoundError(
                f"missing {self.csv_path}; "
                f"run scripts/ingest/fetch_primekg.py"
            )

    @staticmethod
    def _entity_id(source: str, prime_id: str) -> str:
        return f"{source}::{prime_id}"

    def rows(self) -> Iterator[dict[str, str]]:
        with self.csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                yield row

    def entities(self) -> Iterator[PrimeKGEntity]:
        """Unique entities discovered while streaming kg.csv (de-duplicated)."""
        seen: set[str] = set()
        for row in self.rows():
            for prefix in ("x", "y"):
                eid = self._entity_id(row[f"{prefix}_source"].strip(),
                                      row[f"{prefix}_id"].strip())
                if eid in seen:
                    continue
                seen.add(eid)
                yield PrimeKGEntity(
                    id=eid,
                    name=row[f"{prefix}_name"].strip(),
                    kind=row[f"{prefix}_type"].strip(),
                )

    def triples(self) -> Iterator[PrimeKGTriple]:
        for row in self.rows():
            src = self._entity_id(row["x_source"].strip(), row["x_id"].strip())
            dst = self._entity_id(row["y_source"].strip(), row["y_id"].strip())
            yield PrimeKGTriple(
                src=src,
                relation=row["relation"].strip(),
                dst=dst,
                display_relation=row.get("display_relation", "").strip(),
            )

    # -- partitions / summaries ---------------------------------------------

    def entity_to_kind(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for e in self.entities():
            out[e.id] = e.kind
        return out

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

    def summary(self) -> dict[str, int | dict[str, int]]:
        kinds = self.kind_counts()
        rels = self.relation_counts()
        return {
            "n_entities":  sum(kinds.values()),
            "n_kinds":     len(kinds),
            "n_triples":   sum(rels.values()),
            "n_relations": len(rels),
            "per_kind":    kinds,
            "per_relation": rels,
        }


# Backwards-compat alias mirroring ``HetionetKG`` for symmetry in callers.
PrimeKG = PrimeKGCSV
