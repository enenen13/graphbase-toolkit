"""BIOSNAP combined-miners loader (Stanford SNAP biodata).

After ``fetch_biosnap.py`` merges the 3 sub-datasets, we have a single
TSV at ``data/raw/biosnap/biosnap.tsv`` with the columns

    head_id  head_kind  tail_id  tail_kind  relation

(plus a header row). 3 kinds (Disease / Chemical / Gene), 3 relations
(treats, associated_with, binds), ~480 k edges total.

We disambiguate entities of different kinds by prefixing the ids with
``<kind>::`` so the same numeric id never collides between, say,
Disease::C0001234 and Gene::C0001234.
"""
from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BioSNAPEntity:
    id: str
    kind: str


@dataclass(frozen=True)
class BioSNAPTriple:
    src: str
    relation: str
    dst: str


def _qualify(eid: str, kind: str) -> str:
    """Avoid collisions between ids that happen to share a number."""
    return f"{kind}::{eid}"


class BioSNAPLoader:
    """Reads ``data/raw/biosnap/biosnap.tsv`` (the merged BIOSNAP miners file)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(
                f"missing {self.path}; run scripts/ingest/fetch_biosnap.py"
            )

    def triples(self) -> Iterator[BioSNAPTriple]:
        with self.path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            header = next(reader, None)
            if header is None or header[0].lower() != "head_id":
                # No header — push back: reopen.
                if header is not None:
                    yield from self._iter_no_header_from(header)
            for row in reader:
                if len(row) < 5:
                    continue
                yield BioSNAPTriple(
                    src=_qualify(row[0], row[1]),
                    relation=row[4],
                    dst=_qualify(row[2], row[3]),
                )

    def _iter_no_header_from(self, first_row: list[str]) -> Iterator[BioSNAPTriple]:
        # Re-open and skip the (likely missing) header — defensive only.
        with self.path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            for row in reader:
                if len(row) < 5:
                    continue
                yield BioSNAPTriple(
                    src=_qualify(row[0], row[1]),
                    relation=row[4],
                    dst=_qualify(row[2], row[3]),
                )

    def entities(self) -> Iterator[BioSNAPEntity]:
        seen: set[str] = set()
        with self.path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            next(reader, None)  # header
            for row in reader:
                if len(row) < 5:
                    continue
                for raw_id, kind in [(row[0], row[1]), (row[2], row[3])]:
                    qid = _qualify(raw_id, kind)
                    if qid not in seen:
                        seen.add(qid)
                        yield BioSNAPEntity(id=qid, kind=kind)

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
