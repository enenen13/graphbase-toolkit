"""Convert merged BIOSNAP TSV → Turtle for Virtuoso bulk-load."""
from __future__ import annotations

import sys
import urllib.parse
from pathlib import Path

import typer

from graphbase_rag.kg.biosnap import BioSNAPLoader
from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("convert_biosnap")


NS = "http://gbrag/biosnap/"
RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"


def _safe(s: str) -> str:
    return urllib.parse.quote(s, safe="")


@app.command()
def main(
    in_file: str = "data/raw/biosnap/biosnap.tsv",
    out_file: str = "data/raw/biosnap/biosnap.ttl",
) -> None:
    try:
        loader = BioSNAPLoader(in_file)
    except FileNotFoundError as e:
        log.error("%s", e); sys.exit(1)

    out = Path(out_file)
    out.parent.mkdir(parents=True, exist_ok=True)
    n_nodes = 0; n_edges = 0
    with out.open("w", encoding="utf-8") as f:
        f.write(
            "@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
            f"@prefix gbrag: <{NS}> .\n\n"
        )
        for e in loader.entities():
            f.write(f"<{NS}entity/{_safe(e.id)}> {RDF_TYPE} <{NS}kind/{_safe(e.kind)}> .\n")
            n_nodes += 1
        for t in loader.triples():
            f.write(
                f"<{NS}entity/{_safe(t.src)}> "
                f"<{NS}rel/{_safe(t.relation)}> "
                f"<{NS}entity/{_safe(t.dst)}> .\n"
            )
            n_edges += 1
    log.info("done: %d nodes, %d edges -> %s", n_nodes, n_edges, out)


if __name__ == "__main__":
    app()
