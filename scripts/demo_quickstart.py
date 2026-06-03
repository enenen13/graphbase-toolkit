"""Quick-start demo -- no Virtuoso, no Hetionet download required.

Builds a small synthetic heterogeneous KG (3 kinds × 3 hidden communities)
and runs the Leiden + NMI pipeline end-to-end. Useful for verifying the
install and showing the API surface at a glance.

Run:
    python scripts/demo_quickstart.py
"""
from __future__ import annotations

import random

from graphbase_rag.community.detection import leiden_partition
from graphbase_rag.community.nmi import compute_nmi, gate_check


KINDS = ("Disease", "Gene", "Compound")


def build_toy_graph(
    n_communities: int = 3,
    nodes_per_kind_per_community: int = 20,
    intra_edge_density: float = 0.15,
    cross_edge_density: float = 0.01,
    seed: int = 42,
) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Synthetic heterogeneous KG with planted communities.

    Each community contains entities of all 3 kinds.  Within-community pairs
    are densely connected; across-community pairs are sparse.  This mirrors
    the structure we hope Leiden will recover from real bio-KGs.

    Returns
    -------
    edges          list[(src_id, dst_id)]
    entity_to_kind dict[entity_id, kind]
    """
    rng = random.Random(seed)
    nodes_by_community: dict[int, list[str]] = {}
    entity_to_kind: dict[str, str] = {}

    for c in range(n_communities):
        members: list[str] = []
        for kind in KINDS:
            for i in range(nodes_per_kind_per_community):
                nid = f"{kind}::C{c}_{i}"
                members.append(nid)
                entity_to_kind[nid] = kind
        nodes_by_community[c] = members

    edges: list[tuple[str, str]] = []
    all_nodes = [n for nodes in nodes_by_community.values() for n in nodes]

    for c, members in nodes_by_community.items():
        for i, u in enumerate(members):
            for v in members[i + 1 :]:
                if rng.random() < intra_edge_density:
                    edges.append((u, v))

    for u in all_nodes:
        for v in all_nodes:
            if u >= v:
                continue
            if rng.random() < cross_edge_density:
                edges.append((u, v))

    return edges, entity_to_kind


def main() -> None:
    print("== graphbase-toolkit demo ==\n")

    edges, entity_to_kind = build_toy_graph()
    print(f"Built synthetic KG: {len(set(entity_to_kind))} nodes, "
          f"{len(edges)} edges, kinds={KINDS}")

    partition = leiden_partition(edges, resolution=1.0, seed=42)
    n_comms = len(set(partition.values()))
    print(f"Leiden partition: {n_comms} communities found")

    nmi = compute_nmi(partition, entity_to_kind)
    gate = gate_check(nmi)
    print(f"NMI(community, kind) = {nmi:.3f}  verdict={gate.verdict}")

    if gate.verdict == "pass":
        print("\nPASS: partition is non-trivial w.r.t. node type -- communities "
              "captured the planted structure rather than the kind boundary.")
    elif gate.verdict == "borderline":
        print("\nBORDERLINE: partition correlates moderately with node type.")
    else:
        print("\nFAIL: partition aligned with node type -- re-tune weights / "
              "resolution / algorithm.")


if __name__ == "__main__":
    main()
