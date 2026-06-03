"""Community detection helpers (Leiden / Louvain on a projected graph).

For richer recipes (metapath2vec on heterogeneous walks, edge-type-weighted
Leiden) see :mod:`graphbase_rag.community.metapath2vec` and
``scripts/compute_communities.py``.
"""
from __future__ import annotations

from collections.abc import Iterable


def louvain_partition(
    edges: Iterable[tuple[str, str]], *, resolution: float = 1.0, seed: int = 0
) -> dict[str, str]:
    """Run Louvain on an undirected projected graph; returns ``node -> community_id``."""
    import networkx as nx
    try:
        import community as community_louvain  # python-louvain
    except ImportError as e:  # pragma: no cover
        raise ImportError(
            "louvain_partition requires `python-louvain` "
            "(pip install python-louvain)"
        ) from e
    g = nx.Graph()
    g.add_edges_from(edges)
    partition = community_louvain.best_partition(g, resolution=resolution, random_state=seed)
    return {str(k): str(v) for k, v in partition.items()}


def leiden_partition(
    edges: Iterable[tuple[str, str]], *, resolution: float = 1.0, seed: int = 0
) -> dict[str, str]:
    """Run Leiden on an undirected projected graph; returns ``node -> community_id``."""
    try:
        import igraph as ig
        import leidenalg
    except ImportError as e:  # pragma: no cover
        raise ImportError(
            "leiden_partition requires `python-igraph` and `leidenalg` "
            "(pip install python-igraph leidenalg)"
        ) from e
    edges_list = list(edges)
    vertices = sorted({u for e in edges_list for u in e})
    idx = {v: i for i, v in enumerate(vertices)}
    g = ig.Graph(
        n=len(vertices),
        edges=[(idx[u], idx[v]) for u, v in edges_list],
        directed=False,
    )
    part = leidenalg.find_partition(
        g, leidenalg.RBConfigurationVertexPartition,
        resolution_parameter=resolution, seed=seed,
    )
    membership = part.membership
    return {vertices[i]: str(c) for i, c in enumerate(membership)}
