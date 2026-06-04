"""Fetch PharmKG-8k (Zheng+ Brief. Bioinform. 2020) into ``data/raw/pharmkg/``.

We use the **8k benchmark split** distributed in the official biomed-AI
GitHub repo (the canonical 180k zip on Zenodo is 804 MB and frequently
truncates mid-download; the 8k split is identical in spirit but tiny —
~500 k triples across 8 k entities, train/valid/test pre-split TSVs).

URLs (HTTP 200 verified, 2026-06-04):
* ``https://raw.githubusercontent.com/biomed-AI/PharmKG/master/data/PharmKG-8k/train.tsv``
* ``https://raw.githubusercontent.com/biomed-AI/PharmKG/master/data/PharmKG-8k/valid.tsv``
* ``https://raw.githubusercontent.com/biomed-AI/PharmKG/master/data/PharmKG-8k/test.tsv``

Each TSV is ``head<TAB>relation<TAB>tail`` (no header).

We concatenate them into a single ``pharmkg.csv`` with a header so the
existing :class:`PharmKGLoader` (which auto-detects column layouts)
can read it without changes.

Output layout::

    data/raw/pharmkg/
        pharmkg.csv  (head, relation, tail; with header)

Usage::

    python scripts/ingest/fetch_pharmkg.py
"""
from __future__ import annotations

import hashlib
import shutil
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import typer

from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("fetch_pharmkg")


# PharmKG-8k split — 3 TSV files in the canonical biomed-AI GitHub repo.
# HTTP 200 verified 2026-06-04. The 180k zip on Zenodo is 804 MB and routinely
# truncates mid-download; the 8k split is the canonical benchmark used by
# pykeen and most downstream papers.
_PHARMKG_8K_FILES: dict[str, str] = {
    "train.tsv": "https://raw.githubusercontent.com/biomed-AI/PharmKG/master/data/PharmKG-8k/train.tsv",
    "valid.tsv": "https://raw.githubusercontent.com/biomed-AI/PharmKG/master/data/PharmKG-8k/valid.tsv",
    "test.tsv":  "https://raw.githubusercontent.com/biomed-AI/PharmKG/master/data/PharmKG-8k/test.tsv",
}
_PHARMKG_SHA256: str | None = None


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
        log.warning("  HTTP %s; trying next mirror", e.code)
        if dest.exists():
            dest.unlink()
        return False


def _extract_if_archive(archive: Path, out: Path) -> Path:
    """If ``archive`` is a tarball/zip, extract pharmkg-180k.csv; else passthrough.

    Returns the path to the resulting ``pharmkg.csv``.
    """
    final = out / "pharmkg.csv"
    name = archive.name.lower()
    if name.endswith(".csv"):
        if archive != final:
            shutil.copy2(archive, final)
        return final
    if name.endswith(".tar.gz") or name.endswith(".tgz"):
        log.info("extracting %s ...", archive.name)
        with tarfile.open(archive, "r:gz") as tar:
            for m in tar.getmembers():
                if m.name.lower().endswith(".csv"):
                    m.name = "pharmkg.csv"
                    tar.extract(m, path=out)
                    return final
        raise RuntimeError(f"no .csv inside {archive}")
    if name.endswith(".zip"):
        log.info("extracting %s ...", archive.name)
        with zipfile.ZipFile(archive, "r") as zf:
            for member in zf.namelist():
                if member.lower().endswith(".csv"):
                    with zf.open(member) as src, final.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    return final
        raise RuntimeError(f"no .csv inside {archive}")
    raise RuntimeError(f"unsupported archive format: {archive}")


def _concat_tsvs_to_csv(tsv_paths: list[Path], out_csv: Path) -> int:
    """Concatenate raw 3-col TSVs (head\\trel\\ttail) into ``pharmkg.csv``.

    Adds a header row so PharmKGLoader's header-sniffing picks the minimal
    3-col layout. Returns the total triple count.
    """
    n = 0
    with out_csv.open("w", encoding="utf-8", newline="") as out:
        out.write("head,relation,tail\n")
        for tsv in tsv_paths:
            with tsv.open("r", encoding="utf-8", newline="") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) != 3:
                        continue
                    h, r, t = (p.strip() for p in parts)
                    if not h or not r or not t:
                        continue
                    out.write(f"{h},{r},{t}\n")
                    n += 1
    return n


@app.command()
def main(
    out_dir: str = "data/raw/pharmkg",
    force: bool = typer.Option(False, help="re-download even if files exist"),
) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    final = out / "pharmkg.csv"
    if final.exists() and not force:
        log.info("exists, skipping: %s", final)
        return

    tsv_paths: list[Path] = []
    for name, url in _PHARMKG_8K_FILES.items():
        dest = out / name
        if dest.exists() and not force:
            log.info("exists, skipping: %s", dest)
            tsv_paths.append(dest)
            continue
        if not _try_download(url, dest):
            log.error("failed to fetch %s; aborting", name)
            log.error("manual fallback: clone https://github.com/biomed-AI/PharmKG")
            log.error("and copy data/PharmKG-8k/{train,valid,test}.tsv to %s/", out)
            sys.exit(1)
        tsv_paths.append(dest)

    n = _concat_tsvs_to_csv(tsv_paths, final)
    log.info("merged %d triples from %d TSVs -> %s", n, len(tsv_paths), final)
    log.info("done. file at %s", final.resolve())


if __name__ == "__main__":
    app()
