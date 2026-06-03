"""metapath2vec-style community detection for heterogeneous KGs.

This is a pragmatic implementation: we run **heterogeneous random walks** (a
DeepWalk-on-heterograph variant) over the KG, train **skip-gram** node
embeddings on the walk corpus, build a **cosine-kNN graph** of the resulting
vectors, then run **Leiden** on that kNN graph to obtain communities.

The pure metapath2vec algorithm (Dong+ KDD 2017) constrains walks to a small
set of hand-designed meta-paths (e.g. CtDtC, GiGiG). Selecting good
meta-paths is its own research question and tends to be KG-specific. For the
sanity-check use case (does a *different* community-detection algorithm
recover similar partitions to weighted Leiden on the projected graph?),
unconstrained heterogeneous walks are sufficient and avoid the meta-path
engineering. Switch to constrained walks via ``allowed_metaedges`` once a
specific meta-path set has been validated for the KG at hand.

Dependencies (added under the ``community`` extra):

* ``gensim``        for the Word2Vec skip-gram implementation
* ``scikit-learn``  already used elsewhere; for cosine-kNN
* ``python-igraph`` + ``leidenalg``  already used for the projection-graph Leiden
"""
from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from graphbase_rag.community.detection import leiden_partition


@dataclass
class Metapath2VecConfig:
    walk_length: int = 40         # tokens per walk
    num_walks_per_node: int = 8   # walks started from each node
    embed_dim: int = 128
    window: int = 5               # skip-gram context window
    min_count: int = 1            # rare-node filter; 1 = keep all
    epochs: int = 5
    knn_k: int = 15               # cosine-kNN neighbours per node
    resolution: float = 1.0       # Leiden resolution on the kNN graph
    seed: int = 0


def _build_adjacency(
    triples: Iterable[tuple[str, str, str]],
    allowed_metaedges: set[str] | None = None,
) -> dict[str, list[str]]:
    """Undirected adjacency list. ``allowed_metaedges`` filters by relation."""
    adj: dict[str, list[str]] = defaultdict(list)
    for s, p, o in triples:
        if allowed_metaedges is not None and p not in allowed_metaedges:
            continue
        adj[s].append(o)
        adj[o].append(s)
    return dict(adj)


def random_walks(
    adj: dict[str, list[str]],
    *,
    walk_length: int,
    num_walks_per_node: int,
    seed: int,
) -> list[list[str]]:
    """Generate random walks over the heterogeneous projection.

    Each step samples a uniform random neighbour. Nodes with no outgoing
    neighbours under the (filtered) adjacency are skipped as starting points.
    """
    rng = random.Random(seed)
    walks: list[list[str]] = []
    nodes = list(adj.keys())
    for _ in range(num_walks_per_node):
        rng.shuffle(nodes)
        for start in nodes:
            walk = [start]
            cur = start
            for _ in range(walk_length - 1):
                neighbours = adj.get(cur)
                if not neighbours:
                    break
                cur = rng.choice(neighbours)
                walk.append(cur)
            if len(walk) > 1:
                walks.append(walk)
    return walks


def train_skipgram(
    walks: list[list[str]], cfg: Metapath2VecConfig
) -> dict[str, list[float]]:
    """Train a Word2Vec skip-gram on the walks; return ``node -> vector``."""
    try:
        from gensim.models import Word2Vec
    except ImportError as e:  # pragma: no cover
        raise ImportError(
            "metapath2vec requires `gensim` "
            "(pip install gensim)"
        ) from e
    model = Word2Vec(
        sentences=walks,
        vector_size=cfg.embed_dim,
        window=cfg.window,
        min_count=cfg.min_count,
        sg=1,                # skip-gram
        workers=4,
        epochs=cfg.epochs,
        seed=cfg.seed,
    )
    return {node: model.wv[node].tolist() for node in model.wv.key_to_index}


def knn_edges_from_embeddings(
    embeddings: dict[str, list[float]], *, k: int,
) -> list[tuple[str, str]]:
    """Cosine-kNN graph: each node connects to its top-k most similar nodes."""
    try:
        import numpy as np
        from sklearn.neighbors import NearestNeighbors
    except ImportError as e:  # pragma: no cover
        raise ImportError("metapath2vec kNN step requires numpy + scikit-learn") from e
    nodes = list(embeddings.keys())
    if len(nodes) < 2:
        return []
    X = np.asarray([embeddings[n] for n in nodes], dtype=np.float32)
    # cosine similarity == normalised dot product; sklearn does this directly
    # with metric="cosine".
    k_eff = min(k + 1, len(nodes))  # +1 because the nearest neighbour is self
    nn = NearestNeighbors(n_neighbors=k_eff, metric="cosine").fit(X)
    _, idx = nn.kneighbors(X)
    edges: list[tuple[str, str]] = []
    for i, neighbours in enumerate(idx):
        src = nodes[i]
        for j in neighbours:
            if i == j:
                continue
            edges.append((src, nodes[j]))
    return edges


def detect_communities_metapath2vec(
    triples: Iterable[tuple[str, str, str]],
    *,
    cfg: Metapath2VecConfig | None = None,
    allowed_metaedges: set[str] | None = None,
) -> dict[str, str]:
    """End-to-end pipeline: triples -> walks -> embeddings -> kNN -> Leiden.

    Returns ``node_id -> community_id`` over the connected component(s) of
    the (optionally metaedge-filtered) projection.
    """
    cfg = cfg or Metapath2VecConfig()
    adj = _build_adjacency(triples, allowed_metaedges=allowed_metaedges)
    walks = random_walks(
        adj,
        walk_length=cfg.walk_length,
        num_walks_per_node=cfg.num_walks_per_node,
        seed=cfg.seed,
    )
    embeddings = train_skipgram(walks, cfg)
    knn_edges = knn_edges_from_embeddings(embeddings, k=cfg.knn_k)
    return leiden_partition(knn_edges, resolution=cfg.resolution, seed=cfg.seed)
