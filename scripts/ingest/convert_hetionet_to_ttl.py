"""Convert Hetionet v1.0 TSV → RDF Turtle for Virtuoso bulk-load.

Hetionet's distributed TSV format
---------------------------------
``nodes.tsv`` (~47k rows)::

    id                              name                kind
    Compound::DB00316               Acetaminophen       Compound
    Disease::DOID:14330             Parkinson's disease Disease
    Gene::1                         A1BG                Gene
    ...

``edges.sif`` (~2.25M rows, gzipped)::

    source              metaedge    target
    Compound::DB00316   CtD         Disease::DOID:14330
    Compound::DB00316   CcSE        Side Effect::C0000737
    ...

The metaedge column is an *abbreviation* (CtD = Compound treats Disease). The
full mapping has been stable since 2017; we hard-code it here so a transient
upstream typo cannot silently insert a wrong edge type.

Output
------
A single Turtle file ``hetionet.ttl`` under ``data/raw/hetionet/``. Triples:

* ``<entity>  rdf:type        <hetio:Kind>``
* ``<entity>  rdfs:label      "name"``
* ``<src>     <hetio:relation>  <dst>``

Namespace: ``http://gbrag/hetionet/``; entity IRIs are URL-safe encodings of
the original Hetionet identifiers so the original id can be recovered from
the IRI by inverse-encoding.

Usage::

    python scripts/ingest/convert_hetionet_to_ttl.py
"""
from __future__ import annotations

import csv
import gzip
import sys
import urllib.parse
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("convert_hetionet")


HETIO_NS = "http://gbrag/hetionet/"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
RDFS_LABEL = "<http://www.w3.org/2000/01/rdf-schema#label>"


# Hetionet v1.0 — 24 metaedges. Abbrev -> (source_kind, relation_name, target_kind).
# Verified against https://github.com/hetio/hetionet (2017 release, frozen).
_METAEDGES: dict[str, tuple[str, str, str]] = {
    "AdG":   ("Anatomy",            "downregulates",     "Gene"),
    "AeG":   ("Anatomy",            "expresses",         "Gene"),
    "AuG":   ("Anatomy",            "upregulates",       "Gene"),
    "CbG":   ("Compound",           "binds",             "Gene"),
    "CcSE":  ("Compound",           "causes",            "Side Effect"),
    "CdG":   ("Compound",           "downregulates",     "Gene"),
    "CpD":   ("Compound",           "palliates",         "Disease"),
    "CrC":   ("Compound",           "resembles",         "Compound"),
    "CtD":   ("Compound",           "treats",            "Disease"),
    "CuG":   ("Compound",           "upregulates",       "Gene"),
    "DaG":   ("Disease",            "associates",        "Gene"),
    "DdG":   ("Disease",            "downregulates",     "Gene"),
    "DlA":   ("Disease",            "localizes",         "Anatomy"),
    "DpS":   ("Disease",            "presents",          "Symptom"),
    "DrD":   ("Disease",            "resembles",         "Disease"),
    "DuG":   ("Disease",            "upregulates",       "Gene"),
    "GcG":   ("Gene",               "covaries",          "Gene"),
    "GiG":   ("Gene",               "interacts",         "Gene"),
    "GpBP":  ("Gene",               "participates",      "Biological Process"),
    "GpCC":  ("Gene",               "participates",      "Cellular Component"),
    "GpMF":  ("Gene",               "participates",      "Molecular Function"),
    "GpPW":  ("Gene",               "participates",      "Pathway"),
    "Gr>G":  ("Gene",               "regulates",         "Gene"),
    "PCiC":  ("Pharmacologic Class","includes",          "Compound"),
}


def _safe(local: str) -> str:
    """URL-encode a Hetionet id fragment so it's a legal IRI."""
    return urllib.parse.quote(local, safe="")


def _entity_iri(hetio_id: str) -> str:
    # Hetionet ids look like "Compound::DB00316"; we keep the structure but encode
    # the separator so that round-tripping to the source id is unambiguous.
    return f"<{HETIO_NS}entity/{_safe(hetio_id)}>"


def _kind_iri(kind: str) -> str:
    return f"<{HETIO_NS}kind/{_safe(kind)}>"


def _relation_iri(relation: str) -> str:
    return f"<{HETIO_NS}rel/{_safe(relation)}>"


def _escape_literal(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")


@app.command()
def main(
    in_dir: str = "data/raw/hetionet",
    out_file: str = "data/raw/hetionet/hetionet.ttl",
) -> None:
    in_path = Path(in_dir)
    nodes_path = in_path / "nodes.tsv"
    edges_path = in_path / "edges.sif.gz"
    if not nodes_path.exists() or not edges_path.exists():
        log.error("missing files; run `python scripts/ingest/fetch_hetionet.py` first")
        sys.exit(1)

    out_path = Path(out_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_nodes = 0
    n_edges = 0
    n_skipped_edges = 0

    with out_path.open("w", encoding="utf-8") as out:
        # Header (Turtle prefix directives keep the file portable; Virtuoso
        # rdf_loader_run still parses fully qualified IRIs without them, but
        # having them helps human inspection).
        out.write(
            "@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            f"@prefix gbrag: <{HETIO_NS}> .\n\n"
        )

        log.info("writing node triples...")
        with nodes_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                hetio_id = row["id"]
                name = row["name"]
                kind = row["kind"]
                e = _entity_iri(hetio_id)
                k = _kind_iri(kind)
                out.write(f"{e} {RDF_TYPE} {k} .\n")
                if name:
                    out.write(f'{e} {RDFS_LABEL} "{_escape_literal(name)}" .\n')
                n_nodes += 1
        log.info("  %d nodes", n_nodes)

        log.info("writing edge triples...")
        with gzip.open(edges_path, "rt", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                source = row["source"]
                metaedge = row["metaedge"]
                target = row["target"]
                meta = _METAEDGES.get(metaedge)
                if meta is None:
                    n_skipped_edges += 1
                    continue
                _, rel, _ = meta
                s = _entity_iri(source)
                p = _relation_iri(rel)
                t = _entity_iri(target)
                out.write(f"{s} {p} {t} .\n")
                n_edges += 1
                if n_edges % 250_000 == 0:
                    log.info("    %d edges...", n_edges)

    log.info("done: %d nodes, %d edges (skipped %d unknown metaedges) -> %s",
             n_nodes, n_edges, n_skipped_edges, out_path)
    log.info("file size: %.1f MB", out_path.stat().st_size / 1024 / 1024)


if __name__ == "__main__":
    app()
