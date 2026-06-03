"""Fetch PrimeKG v2.1 into ``data/raw/primekg/``.

PrimeKG is distributed via Harvard Dataverse:

    https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/IXA7BM

Schema (Chandak+ Sci Data 2023): 10 node types, 30 relation types, ~129 K
nodes, ~4 M edges. The main file is ``kg.csv`` (~500 MB).

Harvard Dataverse direct download requires either:
* the file's numeric ``persistentId`` resolved via the dataset API, or
* a manual download from the web UI (the file IDs change when the dataset
  is re-versioned).

We attempt the direct download with a pinned file id, then fall back to
printing an instruction to manually download. The actual file id of the
current version (``v2.1``) is **6180620** for ``kg.csv`` at the time of
writing; if the API call returns 404 the file has been re-versioned and the
user needs to look up the new id on the Dataverse page.

Usage::

    python scripts/ingest/fetch_primekg.py
"""
from __future__ import annotations

import hashlib
import sys
import urllib.error
import urllib.request
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("fetch_primekg")


PRIMEKG_DATASET_PAGE = (
    "https://dataverse.harvard.edu/dataset.xhtml?"
    "persistentId=doi:10.7910/DVN/IXA7BM"
)
PRIMEKG_FILE_ID = 6180620   # kg.csv, v2.1 as of 2024 — update if upstream re-versions
PRIMEKG_DIRECT_URL = f"https://dataverse.harvard.edu/api/access/datafile/{PRIMEKG_FILE_ID}"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: Path) -> bool:
    log.info("downloading %s -> %s", url, dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "graphbase-rag/0.1"})
        with urllib.request.urlopen(req, timeout=300) as resp, dest.open("wb") as out:
            total = 0
            last_log = 0
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
                mb = total // (1024 * 1024)
                if mb >= last_log + 50:
                    log.info("    %d MB...", mb)
                    last_log = mb
        log.info("  wrote %.1f MB", total / 1024 / 1024)
        return True
    except urllib.error.HTTPError as e:
        log.error("  HTTP %d: %s", e.code, e.reason)
        return False
    except urllib.error.URLError as e:
        log.error("  download failed: %s", e.reason)
        return False


def _print_manual_instructions(dest_dir: Path) -> None:
    print()
    print("=" * 72)
    print("MANUAL DOWNLOAD REQUIRED")
    print("=" * 72)
    print(f"Direct download via API failed (file id {PRIMEKG_FILE_ID} may have")
    print("been re-versioned by upstream). Please:")
    print()
    print(f"  1. Open: {PRIMEKG_DATASET_PAGE}")
    print(f"  2. Download ``kg.csv`` to: {dest_dir.resolve() / 'kg.csv'}")
    print(f"  3. Re-run this script to verify the file and print sha256.")
    print()


@app.command()
def main(
    out_dir: str = "data/raw/primekg",
    force: bool = typer.Option(False, help="re-download even if file exists"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "kg.csv"

    if dest.exists() and not force:
        log.info("exists, skipping: %s", dest)
    else:
        ok = _download(PRIMEKG_DIRECT_URL, dest)
        if not ok:
            _print_manual_instructions(out)
            sys.exit(1)

    actual_sha = _sha256(dest)
    log.info("sha256 = %s  (pin in fetch_primekg.py once verified)", actual_sha)
    log.info("file size: %.1f MB", dest.stat().st_size / 1024 / 1024)
    log.info("done. file in %s", out.resolve())


if __name__ == "__main__":
    app()
