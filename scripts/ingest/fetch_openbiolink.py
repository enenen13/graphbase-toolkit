"""Fetch OpenBioLink HQ_DIR (Breit+ Bioinformatics 2020) into ``data/raw/openbiolink/``.

OpenBioLink distributes its high-quality biomedical KG as ``HQ_DIR.zip``
(~150 MB) on Zenodo. We unzip to a flat ``data/raw/openbiolink/`` layout:

    data/raw/openbiolink/
        nodes.tsv  (entity_id  type)
        edges.tsv  (head  edge_type  tail  quality  source)

Source: https://zenodo.org/records/3834052 (DOI 10.5281/zenodo.3834052).
Paper:  Breit et al., Bioinformatics 36 (Suppl 2), 2020.

If the Zenodo URL is rate-limited or 404, the script prints manual-download
instructions and exits non-zero.

Usage::

    python scripts/ingest/fetch_openbiolink.py
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("fetch_openbiolink")


_OPENBIOLINK_URL = "https://zenodo.org/records/3834052/files/HQ_DIR.zip"
_OPENBIOLINK_SHA256: str | None = None  # pin on first verified download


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
    try:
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
    except urllib.error.HTTPError as e:
        log.error("HTTP %s while fetching %s", e.code, url)
        log.error("manual fallback: download HQ_DIR.zip from")
        log.error("  https://zenodo.org/records/3834052")
        log.error("and save to %s", dest)
        sys.exit(1)


def _flatten_extract(archive: Path, out: Path) -> None:
    """Unzip HQ_DIR.zip and flatten ``nodes.csv`` / ``edges.csv`` to ``out/``.

    The zip ships either ``HQ_DIR/graph_files/{nodes,edges}.csv`` or just
    ``graph_files/{nodes,edges}.csv`` depending on release. We find the
    files by basename so both layouts work.
    """
    log.info("extracting %s ...", archive.name)
    targets = {"nodes.csv": "nodes.tsv", "edges.csv": "edges.tsv"}
    found: dict[str, bool] = {k: False for k in targets}
    with zipfile.ZipFile(archive, "r") as zf:
        for member in zf.namelist():
            name = Path(member).name
            if name in targets and not found[name]:
                with zf.open(member) as src, (out / targets[name]).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                found[name] = True
                log.info("  extracted %s -> %s", member, out / targets[name])
    missing = [k for k, ok in found.items() if not ok]
    if missing:
        log.error("missing files in archive: %s", missing)
        log.error("OpenBioLink release layout may have changed; inspect %s manually", archive)
        sys.exit(2)


@app.command()
def main(
    out_dir: str = "data/raw/openbiolink",
    force: bool = typer.Option(False, help="re-download even if files exist"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "HQ_DIR.zip"

    if archive.exists() and not force:
        log.info("exists, skipping download: %s", archive)
    else:
        _download(_OPENBIOLINK_URL, archive)

    actual = _sha256(archive)
    if _OPENBIOLINK_SHA256 is None:
        log.info("  sha256 = %s  (pin in fetch_openbiolink.py once verified)", actual)
    elif actual != _OPENBIOLINK_SHA256:
        log.error("  sha256 mismatch! expected %s got %s", _OPENBIOLINK_SHA256, actual)
        sys.exit(1)
    else:
        log.info("  sha256 ok")

    nodes_tsv = out / "nodes.tsv"
    edges_tsv = out / "edges.tsv"
    if (nodes_tsv.exists() and edges_tsv.exists()) and not force:
        log.info("exists, skipping extract: %s, %s", nodes_tsv, edges_tsv)
    else:
        _flatten_extract(archive, out)
    log.info("done. files in %s", out.resolve())


if __name__ == "__main__":
    app()
