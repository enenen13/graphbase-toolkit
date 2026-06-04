"""Fetch Monarch KG (Monarch Initiative) into ``data/raw/monarch/``.

Monarch KG is the de-facto successor to KG-COVID-19 (same KG-Hub group,
same KGX format). Distributed at:

    https://data.monarchinitiative.org/monarch-kg/latest/monarch-kg.tar.gz

After extraction:
    data/raw/monarch/
        nodes.tsv   KGX node table (id, category, name, ...)
        edges.tsv   KGX edge table (subject, predicate, object, ...)

Size: ~200-400 MB compressed; covers gene / disease / phenotype / pathway /
anatomy / drug / publication and more (20+ Biolink categories).

License: BSD-3.

Usage::

    python scripts/ingest/fetch_monarch.py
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
log = get_logger("fetch_monarch")


_MONARCH_URLS: list[str] = [
    "https://data.monarchinitiative.org/monarch-kg/latest/monarch-kg.tar.gz",
]
_MONARCH_SHA256: str | None = None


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
        with urllib.request.urlopen(req, timeout=600) as resp, dest.open("wb") as out:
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
    """Extract ``*_nodes.tsv`` and ``*_edges.tsv`` into ``out/``.

    Monarch tarballs nest under ``monarch-kg/`` or ``monarch-kg-<ver>/``;
    we strip the leading dir and standardise filenames so downstream
    code only needs to look at ``nodes.tsv`` / ``edges.tsv``.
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
    out_dir: str = "data/raw/monarch",
    force: bool = typer.Option(False, help="re-download even if files exist"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "monarch-kg.tar.gz"

    if archive.exists() and not force:
        log.info("exists, skipping download: %s", archive)
    else:
        downloaded = False
        for url in _MONARCH_URLS:
            if _try_download(url, archive):
                downloaded = True
                break
        if not downloaded:
            log.error("all mirrors failed.")
            log.error("manual fallback: visit https://monarchinitiative.org/kg/downloads")
            log.error("download the latest monarch-kg.tar.gz and save to %s", archive)
            sys.exit(1)

    actual = _sha256(archive)
    if _MONARCH_SHA256 is None:
        log.info("  sha256 = %s  (pin in fetch_monarch.py once verified)", actual)
    elif actual != _MONARCH_SHA256:
        log.error("  sha256 mismatch! expected %s got %s", _MONARCH_SHA256, actual)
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
