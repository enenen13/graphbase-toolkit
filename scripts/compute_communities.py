"""Run community detection on a Hetionet (or any heterogeneous) KG.

Orchestrates two community-detection backends:

* **weighted_leiden** — Leiden on a node-projected undirected graph with edge
  weights set per metaedge type. Cheap (seconds), good first pass for the NMI
  gate.
* **metapath2vec** (optional, separate script) — meta-path random-walk skip-gram
  → cosine-kNN → Leiden. Heavier, runs on GPU. Wire up later.

Outputs to ``data/processed/<kg>/``:

* ``communities.json``  — ``{entity_to_community: {...}, entity_to_type: {...}}``
* ``communities_summary.json`` — size histogram + algorithm metadata
* the NMI(community, type) gate verdict is logged but the gate-check itself
  is reused from ``scripts/check_nmi_gate.py``

Usage::

    python scripts/compute_communities.py hetionet --algo weighted_leiden
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import typer

from graphbase_rag.community.detection import leiden_partition
from graphbase_rag.community.metapath2vec import (
    Metapath2VecConfig,
    detect_communities_metapath2vec,
)
from graphbase_rag.community.nmi import compute_nmi, gate_check
from graphbase_rag.kg.hetionet import HETIONET_METAEDGES, HetionetKG
from graphbase_rag.kg.primekg import PrimeKGCSV
from graphbase_rag.utils.logging import get_logger
from graphbase_rag.utils.seed import seed_everything

app = typer.Typer(add_completion=False)
log = get_logger("compute_communities")


# Per-metaedge edge weight for the weighted Leiden projection. The defaults
# follow Hetionet's "metaedge informativeness" intuition: same-kind self-edges
# (GiG, CrC, DrD) are downweighted because they correlate strongly with
# node-kind and would otherwise pull the partition toward the kind boundary
# — which would fail the NMI gate. Cross-kind edges that carry the most
# domain-meaningful information (CtD, DaG, GpPW) are upweighted.
# Per-relation Leiden edge weights for PrimeKG. Same-kind relations are
# downweighted so the projection-graph Leiden doesn't collapse community ≈
# node kind. Cross-kind relations carrying domain-meaningful information
# (treats / indication / contraindication / target / etc.) keep weight 1.0+.
PRIMEKG_DEFAULT_WEIGHTS: dict[str, float] = {
    # same-kind: heavily down-weighted to break the "community ⇔ kind" alignment
    "ppi":                                0.3,   # gene-gene
    "drug_drug":                          0.3,
    "disease_disease":                    0.3,
    "phenotype_phenotype":                0.3,
    "pathway_pathway":                    0.3,
    "bioprocess_bioprocess":              0.3,
    "molfunc_molfunc":                    0.3,
    "cellcomp_cellcomp":                  0.3,
    "exposure_exposure":                  0.3,
    "anatomy_anatomy":                    0.3,
    # cross-kind drug-mechanism — keep prominent
    "drug_protein":                       2.0,
    "drug_effect":                        2.0,
    "contraindication":                   2.5,
    "indication":                         2.5,
    "off-label use":                      2.0,
    "phenotype_protein":                  1.5,
    "phenotype_present":                  1.5,
    "phenotype_absent":                   1.5,
    "disease_protein":                    2.0,
    "disease_phenotype_positive":         1.5,
    "disease_phenotype_negative":         1.5,
    "pathway_protein":                    1.5,
    "bioprocess_protein":                 1.5,
    "molfunc_protein":                    1.5,
    "cellcomp_protein":                   1.5,
    "anatomy_protein_present":            1.5,
    "anatomy_protein_absent":             1.5,
    "exposure_bioprocess":                1.0,
    "exposure_cellcomp":                  1.0,
    "exposure_molfunc":                   1.0,
    "exposure_protein":                   1.0,
    "exposure_disease":                   1.0,
}


HETIONET_DEFAULT_WEIGHTS: dict[str, float] = {
    "CtD":   3.0,  # Compound treats Disease
    "CpD":   3.0,
    "DaG":   2.5,
    "GpPW":  2.5,
    "DpS":   2.5,
    "CbG":   2.0,
    "DlA":   2.0,
    "AeG":   1.5,
    "GpBP":  1.5,
    "GpCC":  1.5,
    "GpMF":  1.5,
    "PCiC":  2.5,
    "CcSE":  2.0,
    # same-kind / regulatory edges (down-weighted)
    "GiG":   0.5,
    "GcG":   0.5,
    "Gr>G":  0.5,
    "CrC":   0.5,
    "DrD":   0.5,
    "CuG":   0.7,
    "CdG":   0.7,
    "AuG":   0.7,
    "AdG":   0.7,
    "DuG":   0.7,
    "DdG":   0.7,
}


def _weighted_edges_generic(
    triples_iter,
    weight_lookup,
    weights: dict[str, float],
) -> list[tuple[str, str]]:
    """Project a KG to an undirected weighted edge list (Leiden input).

    ``weight_lookup(triple) -> str`` extracts the key (metaedge / relation)
    used to look up the weight. We emit each (src, dst) ``round(weight)``
    times (capped to [1, 5]) — leidenalg supports explicit edge multiplicity
    through python-igraph but the expansion stays pure-Python which is fine
    at PrimeKG's 4 M scale.

    For weights < 1 we use a probabilistic acceptance to retain fractional
    information: weight 0.3 keeps the edge with probability 0.3 (deterministic
    rounding would collapse to weight 0). This is implemented with a fixed
    seed so the partition is reproducible.
    """
    import random as _r
    rng = _r.Random(0)
    edges: list[tuple[str, str]] = []
    for t in triples_iter:
        w = weights.get(weight_lookup(t), 1.0)
        if w >= 1.0:
            copies = max(1, min(int(round(w)), 5))
            for _ in range(copies):
                edges.append((t.src, t.dst))
        else:
            # fractional weights below 1: stochastic edge inclusion
            if rng.random() < w:
                edges.append((t.src, t.dst))
    return edges


def _weighted_edges(
    kg: HetionetKG, weights: dict[str, float]
) -> list[tuple[str, str]]:
    """Hetionet-specific wrapper retained for backwards compatibility."""
    return _weighted_edges_generic(
        kg.triples(), weight_lookup=lambda t: t.metaedge, weights=weights,
    )


@app.command()
def main(
    kg: str = typer.Argument("hetionet"),
    algo: str = typer.Option("weighted_leiden", help="weighted_leiden | uniform_leiden"),
    raw_dir: str = "data/raw",
    out_dir: str = "data/processed",
    resolution: float = 1.0,
    seed: int = 0,
    nmi_threshold_pass: float = 0.5,
    nmi_threshold_fail: float = 0.7,
) -> None:
    seed_everything(seed)
    raw = Path(raw_dir) / kg
    out = Path(out_dir) / kg
    out.mkdir(parents=True, exist_ok=True)

    if kg not in {"hetionet", "primekg"}:
        raise typer.BadParameter(
            f"unknown kg {kg!r}; expected 'hetionet' or 'primekg'"
        )

    log.info("loading %s from %s", kg, raw)
    if kg == "hetionet":
        loader = HetionetKG(raw)
        summary = loader.summary()
        log.info(
            "  %d entities (%d kinds), %d triples (%d metaedges)",
            summary["n_entities"], summary["n_kinds"],
            summary["n_triples"], summary["n_metaedges"],
        )
        default_weights = HETIONET_DEFAULT_WEIGHTS
        weight_lookup = lambda t: t.metaedge  # noqa: E731
    else:  # primekg
        loader = PrimeKGCSV(raw / "kg.csv")
        summary = loader.summary()
        log.info(
            "  %d entities (%d kinds), %d triples (%d relations)",
            summary["n_entities"], summary["n_kinds"],
            summary["n_triples"], summary["n_relations"],
        )
        default_weights = PRIMEKG_DEFAULT_WEIGHTS
        weight_lookup = lambda t: t.relation  # noqa: E731

    if algo == "weighted_leiden":
        log.info("projecting weighted %s edges (per-relation weights)", kg)
        edges = _weighted_edges_generic(
            loader.triples(), weight_lookup=weight_lookup, weights=default_weights,
        )
        log.info("running Leiden on %d edges, resolution=%.2f",
                 len(edges), resolution)
        partition = leiden_partition(edges, resolution=resolution, seed=seed)
    elif algo == "uniform_leiden":
        log.info("projecting unweighted %s edges", kg)
        edges = [(t.src, t.dst) for t in loader.triples()]
        log.info("running Leiden on %d edges, resolution=%.2f",
                 len(edges), resolution)
        partition = leiden_partition(edges, resolution=resolution, seed=seed)
    elif algo == "metapath2vec":
        log.info("running metapath2vec (walks -> skip-gram -> kNN -> Leiden)")
        triples = [(t.src, t.relation, t.dst) for t in loader.triples()]
        cfg = Metapath2VecConfig(resolution=resolution, seed=seed)
        log.info(
            "  metapath2vec cfg: walks=%d/node len=%d, dim=%d, kNN=%d, epochs=%d",
            cfg.num_walks_per_node, cfg.walk_length, cfg.embed_dim,
            cfg.knn_k, cfg.epochs,
        )
        partition = detect_communities_metapath2vec(triples, cfg=cfg)
    else:
        raise typer.BadParameter(f"unknown algo {algo!r}")
    log.info("got %d communities", len(set(partition.values())))

    # Size histogram
    sizes = Counter(partition.values())
    top10 = sizes.most_common(10)
    log.info("top-10 community sizes: %s", [(c, sz) for c, sz in top10])

    # NMI gate
    entity_to_kind = loader.entity_to_kind()
    nmi = compute_nmi(partition, entity_to_kind)
    gate = gate_check(nmi, threshold_pass=nmi_threshold_pass, threshold_fail=nmi_threshold_fail)
    log.info("NMI(community, kind) = %.3f  verdict=%s", nmi, gate.verdict)
    if gate.verdict == "fail":
        log.warning(
            "NMI ≥ %.2f — communities ≈ kinds. Try a different resolution "
            "or algorithm to get a non-trivial partition.",
            nmi_threshold_fail,
        )

    # Write outputs. We always update communities.json (the "active" partition
    # used by downstream pilots) AND keep an archival per-algorithm copy so
    # later runs can compare partitions without re-running training.
    partition_payload = json.dumps({
        "entity_to_community": partition,
        "entity_to_type":      entity_to_kind,
    }, indent=2)
    (out / "communities.json").write_text(partition_payload, encoding="utf-8")
    (out / f"communities_{algo}.json").write_text(partition_payload, encoding="utf-8")
    log.info("wrote %s and communities_%s.json", out / "communities.json", algo)

    summary_path = out / f"communities_summary_{algo}.json"
    summary_path.write_text(json.dumps({
        "algorithm": algo,
        "resolution": resolution,
        "seed": seed,
        "n_entities": summary["n_entities"],
        "n_triples":  summary["n_triples"],
        "n_communities": len(set(partition.values())),
        "size_histogram_top10": top10,
        "nmi_community_vs_kind": nmi,
        "nmi_verdict": gate.verdict,
        "nmi_threshold_pass": nmi_threshold_pass,
        "nmi_threshold_fail": nmi_threshold_fail,
        "kg_summary": {
            "per_kind":      summary["per_kind"],
            # Hetionet exposes ``per_metaedge``; PrimeKG ``per_relation``.
            "per_relation":  summary.get("per_metaedge")
                              or summary.get("per_relation"),
        },
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("wrote %s", summary_path)


if __name__ == "__main__":
    app()
