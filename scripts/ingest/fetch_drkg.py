"""Fetch DRKG (Drug Repurposing Knowledge Graph) into ``data/raw/drkg/``.

DRKG is distributed as a single tar.gz from AWS S3:

* ``drkg.tar.gz`` (~200 MB) contains ``drkg.tsv`` (97 k entities, 5.87 M edges)
  plus the official entity / relation type maps.

Source: https://github.com/gnn4dr/DRKG (Ioannidis et al., 2020).

SHA256 is logged on first download. To pin it later, paste the value below
and set ``expected_sha`` so the verification path becomes strict.

Usage::

    python scripts/ingest/fetch_drkg.py
"""
from __future__ import annotations

import hashlib
import sys
import tarfile
import urllib.request
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("fetch_drkg")


_DRKG_URL = "https://dgl-data.s3-us-west-2.amazonaws.com/dataset/DRKG/drkg.tar.gz"
_DRKG_SHA256: str | None = None  # pin on first verified download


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
    with urllib.request.urlopen(req, timeout=300) as resp, dest.open("wb") as out:
        total = 0
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
            total += len(chunk)
            if total % (16 << 20) < (1 << 16):
                log.info("  downloaded %.1f MB...", total / 1024 / 1024)
    log.info("  wrote %.1f MB", total / 1024 / 1024)


@app.command()
def main(
    out_dir: str = "data/raw/drkg",
    force: bool = typer.Option(False, help="re-download even if files exist"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "drkg.tar.gz"

    if archive.exists() and not force:
        log.info("exists, skipping download: %s", archive)
    else:
        _download(_DRKG_URL, archive)

    actual = _sha256(archive)
    if _DRKG_SHA256 is None:
        log.info("  sha256 = %s  (pin in fetch_drkg.py once verified)", actual)
    elif actual != _DRKG_SHA256:
        log.error("  sha256 mismatch! expected %s got %s", _DRKG_SHA256, actual)
        sys.exit(1)
    else:
        log.info("  sha256 ok")

    tsv_path = out / "drkg.tsv"
    if tsv_path.exists() and not force:
        log.info("exists, skipping extract: %s", tsv_path)
    else:
        log.info("extracting drkg.tsv from archive...")
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                name = Path(member.name).name
                if name == "drkg.tsv":
                    member.name = name  # flatten
                    tar.extract(member, path=out)
                    break
            else:
                log.error("drkg.tsv not found in archive — DRKG release layout changed")
                sys.exit(2)
        log.info("  extracted %s (%.1f MB)",
                 tsv_path, tsv_path.stat().st_size / 1024 / 1024)

    log.info("done. files in %s", out.resolve())


if __name__ == "__main__":
    app()
