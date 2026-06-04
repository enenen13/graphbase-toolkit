"""Convert DRKG TSV → RDF Turtle for Virtuoso bulk-load.

DRKG distributes one TSV file with the format::

    Compound::DB00001    DRUGBANK::treats::Compound:Disease    Disease::DOID:9352
    Gene::1              GNBR::E+::Gene:Disease                Disease::MESH:D000038
    ...

We emit:

* ``<entity>  rdf:type        <drkg:Kind>``
* ``<src>     <drkg:relation>  <dst>``

DRKG entity ids already encode the kind in their prefix (``Compound::``,
``Gene::``, ...), so we don't need a separate nodes file.

Namespace: ``http://gbrag/drkg/``.

Usage::

    python scripts/ingest/convert_drkg_to_ttl.py
"""
from __future__ import annotations

import csv
import sys
import urllib.parse
from pathlib import Path

import typer

from graphbase_rag.kg.drkg import _parse_kind
from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("convert_drkg")


DRKG_NS = "http://gbrag/drkg/"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"


def _safe(local: str) -> str:
    return urllib.parse.quote(local, safe="")


def _entity_iri(drkg_id: str) -> str:
    return f"<{DRKG_NS}entity/{_safe(drkg_id)}>"


def _kind_iri(kind: str) -> str:
    return f"<{DRKG_NS}kind/{_safe(kind)}>"


def _relation_iri(relation: str) -> str:
    return f"<{DRKG_NS}rel/{_safe(relation)}>"


@app.command()
def main(
    in_dir: str = "data/raw/drkg",
    out_file: str = "data/raw/drkg/drkg.ttl",
) -> None:
    in_path = Path(in_dir)
    tsv_path = in_path / "drkg.tsv"
    if not tsv_path.exists():
        log.error("missing %s; run scripts/ingest/fetch_drkg.py first", tsv_path)
        sys.exit(1)

    out_path = Path(out_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    n_edges = 0
    n_type_triples = 0
    seen_entities: set[str] = set()

    with out_path.open("w", encoding="utf-8") as out:
        out.write(
            "@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            f"@prefix gbrag: <{DRKG_NS}> .\n\n"
        )

        log.info("streaming drkg.tsv -> ttl...")
        with tsv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t")
            for row in reader:
                if len(row) != 3:
                    continue
                src, relation, dst = row
                s = _entity_iri(src)
                p = _relation_iri(relation)
                t = _entity_iri(dst)
                out.write(f"{s} {p} {t} .\n")
                n_edges += 1

                # Emit rdf:type for each entity once
                for nid in (src, dst):
                    if nid not in seen_entities:
                        seen_entities.add(nid)
                        out.write(
                            f"{_entity_iri(nid)} {RDF_TYPE} {_kind_iri(_parse_kind(nid))} .\n"
                        )
                        n_type_triples += 1

                if n_edges % 500_000 == 0:
                    log.info("  %d edges...", n_edges)

    log.info(
        "done: %d entities, %d edges, %d rdf:type triples -> %s",
        len(seen_entities), n_edges, n_type_triples, out_path,
    )
    log.info("file size: %.1f MB", out_path.stat().st_size / 1024 / 1024)


if __name__ == "__main__":
    app()
