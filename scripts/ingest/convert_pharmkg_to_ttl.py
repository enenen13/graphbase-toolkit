"""Convert PharmKG-180k CSV → RDF Turtle for Virtuoso bulk-load.

Streams ``pharmkg.csv`` (one of the layouts auto-detected by
:class:`graphbase_rag.kg.pharmkg.PharmKGLoader`) and emits a single
Turtle file under ``data/raw/pharmkg/pharmkg.ttl``.

Triples:
  * ``<entity>  rdf:type        <pkg:Kind>``
  * ``<src>     <pkg:relation>  <dst>``

Namespace: ``http://gbrag/pharmkg/``.

Usage::

    python scripts/ingest/convert_pharmkg_to_ttl.py
"""
from __future__ import annotations

import sys
import urllib.parse
from pathlib import Path

import typer

from graphbase_rag.kg.pharmkg import PharmKGLoader
from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("convert_pharmkg")


PKG_NS = "http://gbrag/pharmkg/"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"


def _safe(local: str) -> str:
    return urllib.parse.quote(local, safe="")


def _entity_iri(eid: str) -> str:
    return f"<{PKG_NS}entity/{_safe(eid)}>"


def _kind_iri(kind: str) -> str:
    return f"<{PKG_NS}kind/{_safe(kind)}>"


def _relation_iri(relation: str) -> str:
    return f"<{PKG_NS}rel/{_safe(relation)}>"


@app.command()
def main(
    in_file: str = "data/raw/pharmkg/pharmkg.csv",
    out_file: str = "data/raw/pharmkg/pharmkg.ttl",
) -> None:
    in_path = Path(in_file)
    try:
        loader = PharmKGLoader(in_path)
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
            f"@prefix gbrag: <{PKG_NS}> .\n\n"
        )

        log.info("writing node triples...")
        for e in loader.entities():
            out.write(f"{_entity_iri(e.id)} {RDF_TYPE} {_kind_iri(e.kind)} .\n")
            n_nodes += 1
        log.info("  %d nodes", n_nodes)

        log.info("writing edge triples...")
        for t in loader.triples():
            s = _entity_iri(t.src)
            p = _relation_iri(t.relation)
            d = _entity_iri(t.dst)
            out.write(f"{s} {p} {d} .\n")
            n_edges += 1
            if n_edges % 50_000 == 0:
                log.info("    %d edges...", n_edges)

    log.info("done: %d nodes, %d edges -> %s", n_nodes, n_edges, out_path)
    log.info("file size: %.1f MB", out_path.stat().st_size / 1024 / 1024)


if __name__ == "__main__":
    app()
