"""Convert KG-COVID-19 KGX TSVs → RDF Turtle for Virtuoso bulk-load.

Streams ``nodes.tsv`` and ``edges.tsv`` via
:class:`graphbase_rag.kg.kg_covid19.KGCOVIDLoader` and writes
``kg_covid19.ttl`` under ``data/raw/kg_covid19/``.

Triples:
  * ``<entity>  rdf:type        <kgc:Category>``
  * ``<src>     <kgc:predicate>  <dst>``

Namespace: ``http://gbrag/kg_covid19/``.

Usage::

    python scripts/ingest/convert_kg_covid19_to_ttl.py
"""
from __future__ import annotations

import sys
import urllib.parse
from pathlib import Path

import typer

from graphbase_rag.kg.kg_covid19 import KGCOVIDLoader
from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("convert_kg_covid19")


KGC_NS = "http://gbrag/kg_covid19/"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"


def _safe(local: str) -> str:
    return urllib.parse.quote(local, safe="")


def _entity_iri(eid: str) -> str:
    return f"<{KGC_NS}entity/{_safe(eid)}>"


def _kind_iri(kind: str) -> str:
    return f"<{KGC_NS}kind/{_safe(kind)}>"


def _relation_iri(relation: str) -> str:
    return f"<{KGC_NS}rel/{_safe(relation)}>"


@app.command()
def main(
    in_dir: str = "data/raw/kg_covid19",
    out_file: str = "data/raw/kg_covid19/kg_covid19.ttl",
) -> None:
    in_path = Path(in_dir)
    try:
        loader = KGCOVIDLoader(in_path)
    except FileNotFoundError as e:
        log.error("%s", e)
        sys.exit(1)

    out_path = Path(out_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    n_nodes = 0
    n_edges = 0

    with out_path.open("w", encoding="utf-8") as out:
        out.write(
            "@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            f"@prefix gbrag: <{KGC_NS}> .\n\n"
        )

        log.info("writing node triples...")
        for e in loader.entities():
            out.write(f"{_entity_iri(e.id)} {RDF_TYPE} {_kind_iri(e.kind)} .\n")
            n_nodes += 1
            if n_nodes % 250_000 == 0:
                log.info("    %d nodes...", n_nodes)
        log.info("  total %d nodes", n_nodes)

        log.info("writing edge triples...")
        for t in loader.triples():
            s = _entity_iri(t.src)
            p = _relation_iri(t.relation)
            d = _entity_iri(t.dst)
            out.write(f"{s} {p} {d} .\n")
            n_edges += 1
            if n_edges % 1_000_000 == 0:
                log.info("    %d edges...", n_edges)

    log.info("done: %d nodes, %d edges -> %s", n_nodes, n_edges, out_path)
    log.info("file size: %.1f MB", out_path.stat().st_size / 1024 / 1024)


if __name__ == "__main__":
    app()
