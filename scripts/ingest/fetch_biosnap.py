"""Fetch a 7th biomedical KG by combining three BIOSNAP miner datasets.

We download three small TSV.gz files from Stanford BioSNAP, each a
2-column edge list, and merge them into a single 3-kind KG:

  * DCh-Miner — disease ↔ chemical
  * DG-Miner  — disease ↔ gene
  * ChG-Miner — chemical ↔ gene

URLs (HTTP 200 verified, 2026-06-04):
  https://snap.stanford.edu/biodata/datasets/10004/files/DCh-Miner_miner-disease-chemical.tsv.gz
  https://snap.stanford.edu/biodata/datasets/10020/files/DG-Miner_miner-disease-gene.tsv.gz
  https://snap.stanford.edu/biodata/datasets/10002/files/ChG-Miner_miner-chem-gene.tsv.gz

The resulting KG has millions of edges across 3 kinds, a different
upstream provenance from Hetionet / PrimeKG / PharmKG.

Output (after fetch+merge):
    data/raw/biosnap/biosnap.tsv  (head_id<TAB>head_kind<TAB>tail_id<TAB>tail_kind<TAB>relation)

Usage::

    python scripts/ingest/fetch_biosnap.py
"""
from __future__ import annotations

import gzip
import hashlib
import sys
import urllib.error
import urllib.request
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("fetch_biosnap")


_BIOSNAP_FILES: list[tuple[str, str, str, str, str]] = [
    # (filename, url, kind_a, kind_b, relation)
    (
        "DCh-Miner_miner-disease-chemical.tsv.gz",
        "https://snap.stanford.edu/biodata/datasets/10004/files/DCh-Miner_miner-disease-chemical.tsv.gz",
        "Disease", "Chemical", "treats",
    ),
    (
        "DG-Miner_miner-disease-gene.tsv.gz",
        "https://snap.stanford.edu/biodata/datasets/10020/files/DG-Miner_miner-disease-gene.tsv.gz",
        "Disease", "Gene", "associated_with",
    ),
    (
        "ChG-Miner_miner-chem-gene.tsv.gz",
        "https://snap.stanford.edu/biodata/datasets/10002/files/ChG-Miner_miner-chem-gene.tsv.gz",
        "Chemical", "Gene", "binds",
    ),
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: Path) -> bool:
    log.info("downloading %s ...", url)
    req = urllib.request.Request(url, headers={"User-Agent": "graphbase-rag/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as out:
            total = 0
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
            log.info("  wrote %.1f MB", total / 1024 / 1024)
        return True
    except urllib.error.HTTPError as e:
        log.error("HTTP %s while fetching %s", e.code, url)
        return False


def _merge_to_tsv(in_files: list[tuple[Path, str, str, str]], out_path: Path) -> int:
    """Concatenate the 3 TSV.gz files into a single 5-column TSV.

    Each input is parsed as (head_id, tail_id) pairs; we emit
    (head_id, head_kind, tail_id, tail_kind, relation).
    A header row is written so downstream loaders can sniff it.
    """
    n = 0
    with out_path.open("w", encoding="utf-8", newline="") as out:
        out.write("head_id\thead_kind\ttail_id\ttail_kind\trelation\n")
        for tsv_gz, kind_a, kind_b, relation in in_files:
            with gzip.open(tsv_gz, "rt", encoding="utf-8", newline="") as f:
                first = True
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if first:
                        first = False
                        # BIOSNAP files have a "# header" line; skip if it
                        # starts with '#' or looks like a header.
                        if parts[0].startswith("#") or parts[0].lower() in {
                            "disease", "drug", "compound", "chemical", "gene",
                            "head", "source",
                        }:
                            continue
                    if len(parts) < 2:
                        continue
                    h, t = parts[0].strip(), parts[1].strip()
                    if not h or not t:
                        continue
                    out.write(f"{h}\t{kind_a}\t{t}\t{kind_b}\t{relation}\n")
                    n += 1
    return n


@app.command()
def main(
    out_dir: str = "data/raw/biosnap",
    force: bool = typer.Option(False, help="re-download even if files exist"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fetched: list[tuple[Path, str, str, str]] = []
    for fname, url, kind_a, kind_b, relation in _BIOSNAP_FILES:
        dest = out / fname
        if dest.exists() and not force:
            log.info("exists, skipping: %s", dest)
        elif not _download(url, dest):
            log.error("failed to fetch %s; aborting", fname)
            sys.exit(1)
        fetched.append((dest, kind_a, kind_b, relation))
        log.info("  sha256 = %s", _sha256(dest))

    merged = out / "biosnap.tsv"
    n = _merge_to_tsv(fetched, merged)
    log.info("merged %d edges from %d files -> %s", n, len(fetched), merged)
    log.info("done.")


if __name__ == "__main__":
    app()
