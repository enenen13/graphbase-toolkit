"""Convert PrimeKG v2.1 CSV → RDF Turtle for Virtuoso bulk-load.

PrimeKG's distributed CSV (``data/raw/primekg/kg.csv``) is edge-list format:

    relation,display_relation,x_id,x_type,x_name,x_source,y_id,y_type,y_name,y_source
    contraindication,contraindication,DB00945,drug,ASPIRIN,DrugBank,55,disease,...

Each row encodes:
* edge ``(x → y)`` with relation type ``relation``
* both endpoints' types and names

We materialise a single TTL with:
* ``<entity_iri>  rdf:type   <kind_iri>``      (one per unique entity)
* ``<entity_iri>  rdfs:label "name"``           (one per unique entity)
* ``<x_iri>       <rel_iri>  <y_iri>``          (one per edge)

Namespace: ``http://gbrag/primekg/``. Entity ids combine ``(source, x_id)``
to avoid collisions across knowledge sources (DrugBank "DB00945" and MONDO
"55" share the small-integer space).

Usage::

    python scripts/ingest/convert_primekg_to_ttl.py
"""
from __future__ import annotations

import csv
import sys
import urllib.parse
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("convert_primekg")


PRIMEKG_NS = "http://gbrag/primekg/"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
RDFS_LABEL = "<http://www.w3.org/2000/01/rdf-schema#label>"


def _safe(local: str) -> str:
    return urllib.parse.quote(local, safe="")


def _entity_iri(kind: str, source: str, eid: str) -> str:
    # ``kind/source::id`` keeps the original PrimeKG identifier scheme
    # round-trippable and disambiguates same-id-different-source collisions.
    return f"<{PRIMEKG_NS}entity/{_safe(kind)}/{_safe(source)}::{_safe(eid)}>"


def _kind_iri(kind: str) -> str:
    return f"<{PRIMEKG_NS}kind/{_safe(kind)}>"


def _relation_iri(relation: str) -> str:
    return f"<{PRIMEKG_NS}rel/{_safe(relation)}>"


def _escape_literal(s: str) -> str:
    return (
        s.replace("\\", "\\\\").replace('"', '\\"')
         .replace("\n", "\\n").replace("\r", "\\r")
    )


@app.command()
def main(
    in_path_str: str = "data/raw/primekg/kg.csv",
    out_file: str = "data/raw/primekg/primekg.ttl",
) -> None:
    in_path = Path(in_path_str)
    out_path = Path(out_file)
    if not in_path.exists():
        log.error("missing %s; run scripts/ingest/fetch_primekg.py first", in_path)
        sys.exit(1)

    out_path.parent.mkdir(parents=True, exist_ok=True)

    # PrimeKG kg.csv is ~4 M rows; we stream it once and emit triples on the
    # fly while tracking which entities we have already labelled.
    entities_seen: dict[str, tuple[str, str]] = {}   # iri -> (kind, name)
    relation_counts: dict[str, int] = {}
    kind_counts: dict[str, int] = {}
    n_edges = 0

    log.info("converting %s -> %s", in_path, out_path)
    with out_path.open("w", encoding="utf-8") as out:
        out.write(
            "@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            f"@prefix gbrag: <{PRIMEKG_NS}> .\n\n"
        )
        with in_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rel = row["relation"].strip()
                x_id, x_type, x_name, x_src = (
                    row["x_id"].strip(), row["x_type"].strip(),
                    row["x_name"].strip(), row["x_source"].strip(),
                )
                y_id, y_type, y_name, y_src = (
                    row["y_id"].strip(), row["y_type"].strip(),
                    row["y_name"].strip(), row["y_source"].strip(),
                )
                if not rel or not x_id or not y_id:
                    continue
                x_iri = _entity_iri(x_type, x_src, x_id)
                y_iri = _entity_iri(y_type, y_src, y_id)

                # emit type + label triple once per entity
                if x_iri not in entities_seen:
                    out.write(f"{x_iri} {RDF_TYPE} {_kind_iri(x_type)} .\n")
                    if x_name:
                        out.write(f'{x_iri} {RDFS_LABEL} "{_escape_literal(x_name)}" .\n')
                    entities_seen[x_iri] = (x_type, x_name)
                    kind_counts[x_type] = kind_counts.get(x_type, 0) + 1
                if y_iri not in entities_seen:
                    out.write(f"{y_iri} {RDF_TYPE} {_kind_iri(y_type)} .\n")
                    if y_name:
                        out.write(f'{y_iri} {RDFS_LABEL} "{_escape_literal(y_name)}" .\n')
                    entities_seen[y_iri] = (y_type, y_name)
                    kind_counts[y_type] = kind_counts.get(y_type, 0) + 1

                out.write(f"{x_iri} {_relation_iri(rel)} {y_iri} .\n")
                relation_counts[rel] = relation_counts.get(rel, 0) + 1
                n_edges += 1
                if n_edges % 500_000 == 0:
                    log.info("    %d edges...", n_edges)

    log.info(
        "done: %d entities (%d kinds), %d edges (%d relations) -> %s",
        len(entities_seen), len(kind_counts), n_edges, len(relation_counts), out_path,
    )
    log.info("file size: %.1f MB", out_path.stat().st_size / 1024 / 1024)
    log.info("kind counts: %s", dict(sorted(kind_counts.items())))
    log.info("relation counts (top-10): %s",
             dict(sorted(relation_counts.items(), key=lambda kv: -kv[1])[:10]))


if __name__ == "__main__":
    app()
