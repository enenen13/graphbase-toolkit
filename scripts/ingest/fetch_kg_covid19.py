"""Fetch KG-COVID-19 (Reese+ Patterns 2021) into ``data/raw/kg_covid19/``.

KG-COVID-19 is distributed via KG-Hub as a single tarball containing
KGX-format TSVs:

    https://kg-hub.berkeleybop.io/kg-covid-19/current/kg-covid-19.tar.gz

Inside the archive:
    merged-kg_nodes.tsv  KGX node table (id, category, name, ...)
    merged-kg_edges.tsv  KGX edge table (subject, predicate, object, ...)

Size: ~500 k entities, ~24 M edges — the largest in our benchmark by
edges, and the most heterogeneous (14 Biolink categories).

If the URL 404s, the script prints manual-download instructions.

Usage::

    python scripts/ingest/fetch_kg_covid19.py
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("fetch_kg_covid19")


_KGCOVID_URLS: list[str] = [
    "https://kg-hub.berkeleybop.io/kg-covid-19/current/kg-covid-19.tar.gz",
    # snapshot fallback (a known-stable build)
    "https://kg-hub.berkeleybop.io/kg-covid-19/20221124/kg-covid-19.tar.gz",
]
_KGCOVID_SHA256: str | None = None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _try_download(url: str, dest: Path) -> bool:
    log.info("trying %s ...", url)
    req = urllib.request.Request(url, headers={"User-Agent": "graphbase-rag/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp, dest.open("wb") as out:
            total = 0
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
                if total % (32 << 20) < (1 << 16):
                    log.info("  downloaded %.0f MB...", total / 1024 / 1024)
            log.info("  wrote %.1f MB", total / 1024 / 1024)
        return True
    except urllib.error.HTTPError as e:
        log.warning("  HTTP %s; trying next mirror", e.code)
        if dest.exists():
            dest.unlink()
        return False


def _extract_kgx(archive: Path, out: Path) -> None:
    """Extract ``*_nodes.tsv`` and ``*_edges.tsv`` from the archive into ``out/``.

    KG-Hub tarballs use a top-level dir named after the KG; we strip it
    and standardise the filenames to ``nodes.tsv`` / ``edges.tsv``.
    """
    log.info("extracting %s ...", archive.name)
    found = {"nodes": False, "edges": False}
    with tarfile.open(archive, "r:gz") as tar:
        for m in tar.getmembers():
            name = Path(m.name).name.lower()
            if name.endswith("_nodes.tsv") and not found["nodes"]:
                with tar.extractfile(m) as src:
                    if src is None:
                        continue
                    with (out / "nodes.tsv").open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                found["nodes"] = True
                log.info("  extracted nodes from %s", m.name)
            elif name.endswith("_edges.tsv") and not found["edges"]:
                with tar.extractfile(m) as src:
                    if src is None:
                        continue
                    with (out / "edges.tsv").open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                found["edges"] = True
                log.info("  extracted edges from %s", m.name)
    missing = [k for k, ok in found.items() if not ok]
    if missing:
        log.error("missing in archive: %s", missing)
        sys.exit(2)


@app.command()
def main(
    out_dir: str = "data/raw/kg_covid19",
    force: bool = typer.Option(False, help="re-download even if files exist"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "kg-covid-19.tar.gz"

    if archive.exists() and not force:
        log.info("exists, skipping download: %s", archive)
    else:
        downloaded = False
        for url in _KGCOVID_URLS:
            if _try_download(url, archive):
                downloaded = True
                break
        if not downloaded:
            log.error("all mirrors failed.")
            log.error("manual fallback: visit https://kg-hub.berkeleybop.io/kg-covid-19/")
            log.error("download the latest kg-covid-19.tar.gz and save to %s", archive)
            sys.exit(1)

    actual = _sha256(archive)
    if _KGCOVID_SHA256 is None:
        log.info("  sha256 = %s  (pin in fetch_kg_covid19.py once verified)", actual)
    elif actual != _KGCOVID_SHA256:
        log.error("  sha256 mismatch! expected %s got %s", _KGCOVID_SHA256, actual)
        sys.exit(1)

    nodes_tsv = out / "nodes.tsv"
    edges_tsv = out / "edges.tsv"
    if (nodes_tsv.exists() and edges_tsv.exists()) and not force:
        log.info("exists, skipping extract: %s, %s", nodes_tsv, edges_tsv)
    else:
        _extract_kgx(archive, out)

    log.info("done. files in %s", out.resolve())


if __name__ == "__main__":
    app()
