"""PharmKG-180k (Zheng+ Briefings in Bioinformatics 2020) loader.

PharmKG ships as a single CSV file with the rows::

    head_id    head_type    relation    tail_type    tail_id

Three entity kinds (``Chemical``, ``Gene``, ``Disease``) and ~28
relation types describing drug-gene-disease interactions.

We treat ``head_type`` and ``tail_type`` as the canonical kind labels
for the NMI gate, since PharmKG does not ship a separate entity-type
file. Some downstream releases reorder the columns; the loader
auto-detects ``head, relation, tail`` (3-col), ``head, rel, tail, h_type,
t_type`` (5-col), and the canonical layout via header sniffing.
"""
from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PharmKGEntity:
    id: str        # original PharmKG id
    kind: str      # "Chemical" | "Gene" | "Disease"


@dataclass(frozen=True)
class PharmKGTriple:
    src: str
    relation: str  # e.g. "C-G", "G-D", "Stimulate", ...
    dst: str


def _detect_columns(header: list[str]) -> dict[str, int]:
    """Map canonical roles → 0-based column index.

    Supports two known layouts:
      * full:    ``head, head_type, relation, tail_type, tail``
      * minimal: ``head, relation, tail``
    Returns a dict with keys ``head, relation, tail`` and optionally
    ``head_type, tail_type``. Raises if the header is unrecognised.
    """
    lo = [c.strip().lower() for c in header]
    # canonical 5-col layout
    if lo == ["head", "head_type", "relation", "tail_type", "tail"]:
        return {
            "head": 0, "head_type": 1, "relation": 2, "tail_type": 3, "tail": 4,
        }
    # alt 5-col layouts seen in the wild
    if lo == ["head", "relation", "tail", "head_type", "tail_type"]:
        return {
            "head": 0, "relation": 1, "tail": 2, "head_type": 3, "tail_type": 4,
        }
    # PharmKG.csv (22.8 MB full version) — Entity1_ID, Entity1_type,
    # Entity2_ID, Entity2_type, relation
    if lo == ["entity1_id", "entity1_type", "entity2_id", "entity2_type", "relation"]:
        return {
            "head": 0, "head_type": 1, "tail": 2, "tail_type": 3, "relation": 4,
        }
    # minimal 3-col layout
    if lo == ["head", "relation", "tail"]:
        return {"head": 0, "relation": 1, "tail": 2}
    raise ValueError(f"unrecognised PharmKG header: {header}")


class PharmKGLoader:
    """Lazy CSV reader over PharmKG-180k.

    A header row is required (the loader sniffs it to find the column
    layout). For releases without a header, callers can pre-prepend one
    or modify the auto-detection.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(
                f"missing {self.path}; run scripts/ingest/fetch_pharmkg.py"
            )

    def _columns(self) -> dict[str, int]:
        with self.path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
        return _detect_columns(header)

    def triples(self) -> Iterator[PharmKGTriple]:
        cols = self._columns()
        with self.path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            next(reader, None)  # skip header
            for row in reader:
                if len(row) <= max(cols["head"], cols["relation"], cols["tail"]):
                    continue
                yield PharmKGTriple(
                    src=row[cols["head"]].strip(),
                    relation=row[cols["relation"]].strip(),
                    dst=row[cols["tail"]].strip(),
                )

    def entities(self) -> Iterator[PharmKGEntity]:
        cols = self._columns()
        if "head_type" not in cols or "tail_type" not in cols:
            # 3-col layout: kind unknown. Yield Unknown for every node.
            seen: set[str] = set()
            for t in self.triples():
                for nid in (t.src, t.dst):
                    if nid not in seen:
                        seen.add(nid)
                        yield PharmKGEntity(id=nid, kind="Unknown")
            return
        with self.path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            next(reader, None)
            seen: set[str] = set()
            max_col = max(cols["head"], cols["tail"], cols["head_type"], cols["tail_type"])
            for row in reader:
                if len(row) <= max_col:
                    continue
                pairs = [
                    (row[cols["head"]].strip(), row[cols["head_type"]].strip()),
                    (row[cols["tail"]].strip(), row[cols["tail_type"]].strip()),
                ]
                for nid, kind in pairs:
                    if nid and nid not in seen:
                        seen.add(nid)
                        yield PharmKGEntity(id=nid, kind=kind or "Unknown")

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
