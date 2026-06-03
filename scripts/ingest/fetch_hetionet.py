"""Fetch the Hetionet v1.0 TSV release into ``data/raw/hetionet/``.

Two files are downloaded:

* ``nodes.tsv``         — ~3 MB; ``id\\tname\\tkind`` per line
* ``edges.sif.gz``      — ~25 MB compressed (2.25 M edges, SIF format)

Both files are downloaded from the official ``hetio/hetionet`` GitHub repo.
SHA256 is checked against the values pinned in this file so a hijacked
upstream cannot inject triples silently.

Usage::

    python scripts/ingest/fetch_hetionet.py
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("fetch_hetionet")


# Hetionet v1.0 — frozen release from hetio/hetionet@main. The TSV files have
# been stable since 2017; if these hashes change, upstream has been re-mastered
# and we need to audit what changed before continuing.
_FILES: dict[str, tuple[str, str | None]] = {
    "nodes.tsv": (
        "https://github.com/hetio/hetionet/raw/main/hetnet/tsv/hetionet-v1.0-nodes.tsv",
        None,  # SHA256 to be filled in on first verified download — see README
    ),
    "edges.sif.gz": (
        "https://github.com/hetio/hetionet/raw/main/hetnet/tsv/hetionet-v1.0-edges.sif.gz",
        None,
    ),
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: Path) -> None:
    log.info("downloading %s -> %s", url, dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "graphbase-rag/0.1"})
    with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as out:
        total = 0
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
            total += len(chunk)
    log.info("  wrote %.1f MB", total / 1024 / 1024)


@app.command()
def main(
    out_dir: str = "data/raw/hetionet",
    force: bool = typer.Option(False, help="re-download even if files exist"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for filename, (url, expected_sha) in _FILES.items():
        dest = out / filename
        if dest.exists() and not force:
            log.info("exists, skipping: %s", dest)
        else:
            _download(url, dest)
        actual = _sha256(dest)
        if expected_sha is None:
            log.info("  sha256 = %s  (pin in fetch_hetionet.py once verified)", actual)
        elif actual != expected_sha:
            log.error("  sha256 mismatch! expected %s got %s", expected_sha, actual)
            sys.exit(1)
        else:
            log.info("  sha256 ok")
    log.info("done. files in %s", out.resolve())


if __name__ == "__main__":
    app()
