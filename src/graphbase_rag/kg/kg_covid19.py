"""KG-COVID-19 (Reese+ Patterns 2021) loader.

KG-COVID-19 ships in KGX format — two TSV files with header rows:

* ``nodes.tsv``  ::

    id  category  name  ...

  Where ``category`` is a semicolon-separated list of Biolink categories
  (e.g. ``biolink:Gene;biolink:NamedThing``). We use the most specific
  Biolink category as the canonical kind.

* ``edges.tsv``  ::

    subject  predicate  object  relation  knowledge_source  ...

  We use ``predicate`` (Biolink CURIE) as the relation name.

KGX is the de-facto standard for KG-Hub graphs, so the same loader can
be reused for any KG-Hub release with minor column-name adjustments.
"""
from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class KGCOVIDEntity:
    id: str
    kind: str       # most specific Biolink category, e.g. "biolink:Gene"


@dataclass(frozen=True)
class KGCOVIDTriple:
    src: str
    relation: str   # Biolink predicate, e.g. "biolink:interacts_with"
    dst: str


def _most_specific_kind(category_field: str) -> str:
    """KGX ``category`` is a ``;``-separated list ordered specific → general.

    The Biolink convention puts the most specific category first, so we
    return the head of the list. Falls back to "Unknown" on empty input.
    """
    parts = [p.strip() for p in category_field.split(";") if p.strip()]
    return parts[0] if parts else "Unknown"


def _detect(header: list[str]) -> dict[str, int]:
    """Map KGX role names to their column indices.

    Required for nodes: ``id``, ``category``.
    Required for edges: ``subject``, ``predicate``, ``object``.
    """
    lo = [c.strip().lower() for c in header]
    out: dict[str, int] = {}
    for name in ("id", "category", "subject", "predicate", "object"):
        if name in lo:
            out[name] = lo.index(name)
    return out


class KGCOVIDLoader:
    """Lazy KGX-format reader for KG-COVID-19 (or any KG-Hub release)."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.nodes_path = self.root / "nodes.tsv"
        self.edges_path = self.root / "edges.tsv"
        if not self.nodes_path.exists():
            raise FileNotFoundError(
                f"missing {self.nodes_path}; run scripts/ingest/fetch_kg_covid19.py"
            )
        if not self.edges_path.exists():
            raise FileNotFoundError(
                f"missing {self.edges_path}; run scripts/ingest/fetch_kg_covid19.py"
            )

    def entities(self) -> Iterator[KGCOVIDEntity]:
        with self.nodes_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            header = next(reader, None)
            if header is None:
                return
            cols = _detect(header)
            if "id" not in cols or "category" not in cols:
                raise ValueError(
                    f"KG-COVID-19 nodes.tsv header must include 'id' and 'category'; got {header}"
                )
            max_col = max(cols["id"], cols["category"])
            for row in reader:
                if len(row) <= max_col:
                    continue
                eid = row[cols["id"]].strip()
                if not eid:
                    continue
                yield KGCOVIDEntity(
                    id=eid,
                    kind=_most_specific_kind(row[cols["category"]]),
                )

    def triples(self) -> Iterator[KGCOVIDTriple]:
        with self.edges_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            header = next(reader, None)
            if header is None:
                return
            cols = _detect(header)
            for required in ("subject", "predicate", "object"):
                if required not in cols:
                    raise ValueError(
                        f"KG-COVID-19 edges.tsv header must include {required!r}; got {header}"
                    )
            max_col = max(cols["subject"], cols["predicate"], cols["object"])
            for row in reader:
                if len(row) <= max_col:
                    continue
                src = row[cols["subject"]].strip()
                dst = row[cols["object"]].strip()
                if not src or not dst:
                    continue
                yield KGCOVIDTriple(
                    src=src,
                    relation=row[cols["predicate"]].strip() or "biolink:related_to",
                    dst=dst,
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
