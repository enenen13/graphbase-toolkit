"""Report what's inside each community — kind histogram + exemplar entities.

This is a *design-time* tool: before we can write per-community query
templates, we need to know whether community 0 is "Compound-heavy" or
"Pathway-heavy", and which concrete entities (Aspirin / Parkinson's /
TP53 / …) are good seeds for synthesised queries.

Reads ``data/processed/<kg>/communities.json`` (produced by
``scripts/compute_communities.py``) and the raw KG. Writes
``data/processed/<kg>/community_composition.json`` and prints a compact
table to stdout.

Usage::

    python scripts/analyze_communities.py hetionet
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import typer

from graphbase_rag.kg.hetionet import HetionetKG
from graphbase_rag.kg.primekg import PrimeKGCSV
from graphbase_rag.utils.logging import get_logger

app = typer.Typer(add_completion=False)
log = get_logger("analyze_communities")


def _exemplars(
    members: list[str], kind_of: dict[str, str], names: dict[str, str], degree: dict[str, int],
    *, top_per_kind: int = 3,
) -> dict[str, list[tuple[str, str, int]]]:
    """For each kind present in ``members``, return top-degree entities."""
    by_kind: dict[str, list[str]] = defaultdict(list)
    for m in members:
        k = kind_of.get(m)
        if k is not None:
            by_kind[k].append(m)
    out: dict[str, list[tuple[str, str, int]]] = {}
    for k, ents in by_kind.items():
        ents.sort(key=lambda e: degree.get(e, 0), reverse=True)
        out[k] = [
            (e, names.get(e, ""), degree.get(e, 0))
            for e in ents[:top_per_kind]
        ]
    return out


@app.command()
def main(
    kg: str = typer.Argument("hetionet"),
    raw_dir: str = "data/raw",
    out_dir: str = "data/processed",
    top_communities: int = 8,
    top_per_kind: int = 3,
) -> None:
    if kg not in {"hetionet", "primekg"}:
        raise typer.BadParameter(
            f"unknown kg {kg!r}; expected 'hetionet' or 'primekg'"
        )

    raw = Path(raw_dir) / kg
    out = Path(out_dir) / kg
    comm_path = out / "communities.json"
    if not comm_path.exists():
        raise typer.BadParameter(
            f"missing {comm_path}; run scripts/compute_communities.py first"
        )

    log.info("loading communities + KG metadata")
    comm = json.loads(comm_path.read_text(encoding="utf-8"))
    entity_to_community: dict[str, str] = comm["entity_to_community"]
    entity_to_kind: dict[str, str] = comm["entity_to_type"]

    if kg == "hetionet":
        loader = HetionetKG(raw)
    else:  # primekg
        loader = PrimeKGCSV(raw / "kg.csv")
    names = {e.id: e.name for e in loader.entities()}

    # Degree (undirected, all edge types pooled) for exemplar ranking.
    degree: Counter[str] = Counter()
    for t in loader.triples():
        degree[t.src] += 1
        degree[t.dst] += 1

    # Bucket entities by community
    members_by_comm: dict[str, list[str]] = defaultdict(list)
    for ent, c in entity_to_community.items():
        members_by_comm[c].append(ent)

    # Rank communities by size, take top N
    comm_by_size = sorted(members_by_comm.items(), key=lambda kv: len(kv[1]), reverse=True)
    comm_by_size = comm_by_size[:top_communities]

    report: dict[str, object] = {"communities": []}

    print()
    print(f"{'comm':>4} {'size':>6}  kind composition (%)")
    print("-" * 80)
    for c, members in comm_by_size:
        kind_counts = Counter(entity_to_kind.get(m, "?") for m in members)
        total = sum(kind_counts.values()) or 1
        # Show kinds with >= 5% share
        breakdown = [
            (k, n, n / total)
            for k, n in kind_counts.most_common()
            if n / total >= 0.05
        ]
        breakdown_str = "  ".join(
            f"{k}={pct:.0%}" for k, _, pct in breakdown
        )
        print(f"{c:>4} {len(members):>6}  {breakdown_str}")

        report["communities"].append({
            "id": c,
            "size": len(members),
            "kind_histogram": {k: n for k, n in kind_counts.items()},
            "kind_percent": {k: n / total for k, n in kind_counts.items()},
            "exemplars": _exemplars(
                members, entity_to_kind, names, degree, top_per_kind=top_per_kind,
            ),
        })

    print()
    print("Top-degree exemplar entities per (community, kind):")
    print("-" * 80)
    for c_info in report["communities"]:
        print(f"  community {c_info['id']} (n={c_info['size']}):")
        for k, exes in c_info["exemplars"].items():
            sample = ", ".join(f"{name or eid}" for eid, name, _ in exes[:2])
            print(f"    {k:>22}: {sample}")
        print()

    # Also: cross-tab (kind row, community column) for the NMI structure
    print("Cross-tab kind × community (entity counts):")
    print("-" * 80)
    all_kinds = sorted({entity_to_kind.get(m, "?") for c, ms in comm_by_size for m in ms})
    comm_ids = [c for c, _ in comm_by_size]
    header = f"{'kind':>24} " + " ".join(f"{c:>7}" for c in comm_ids)
    print(header)
    for k in all_kinds:
        row = f"{k:>24} "
        for c, ms in comm_by_size:
            cnt = sum(1 for m in ms if entity_to_kind.get(m) == k)
            row += f"{cnt:>7}"
        print(row)
    print()

    out_path = out / "community_composition.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("wrote %s", out_path)


if __name__ == "__main__":
    app()
