# Architecture

graphbase-toolkit の中身。データ取り込みからコミュニティ検出までの流れを
一枚で示す。

## Data flow

```
   Hetionet / PrimeKG dump (TSV, CSV)
              │
              ▼   scripts/ingest/fetch_*.py
   data/raw/{hetionet,primekg}/
              │
              ▼   scripts/ingest/convert_*_to_ttl.py
   *.ttl  (RDF Turtle, ~600 MB)
              │
              ▼   docker exec gbrag-virtuoso isql ... load_*.sql
   Virtuoso (SPARQL endpoint @ http://localhost:8890/sparql)
              │
              ▼   src/graphbase_rag/kg/{hetionet,primekg}.py
   HetionetKG / PrimeKGCSV  (networkx.Graph)
              │
              ▼   scripts/compute_communities.py
              │     ├─ weighted_leiden
              │     └─ metapath2vec
   data/processed/*/communities.json
              │
              ▼   src/graphbase_rag/community/nmi.py
   NMI(community, kind) ≤ 0.5  ⇒  partition is non-trivial
```

## Module 一覧

| モジュール | 役割 |
|---|---|
| [`src/graphbase_rag/data/`](../src/graphbase_rag/data/) | `QueryGraph` 型 / JSONL + Parquet ローダ / train-val-test split |
| [`src/graphbase_rag/schema/`](../src/graphbase_rag/schema/) | KG オントロジー (kind, relation domain/range) + 8 種類の制約バリデータ |
| [`src/graphbase_rag/kg/`](../src/graphbase_rag/kg/) | Virtuoso SPARQL endpoint クライアント / Hetionet TSV ローダ / PrimeKG CSV ローダ |
| [`src/graphbase_rag/community/`](../src/graphbase_rag/community/) | Leiden (`leidenalg`) + metapath2vec (`gensim` skip-gram) + NMI 計算 |
| [`src/graphbase_rag/utils/`](../src/graphbase_rag/utils/) | logging / seeding / device 自動選択 (CPU/CUDA/MPS) / 小さな I/O ヘルパ |

## Key contracts

| 型 | 役割 |
|---|---|
| `QueryGraph` (`data/query_graph.py`) | `nodes: list[Node]`, `edges: list[Edge]`, `filters: list[Filter]` を持つ典型的な KGQA クエリの中間表現 |
| `KGEndpoint` (`kg/endpoint.py`) | `query(sparql) -> QueryResult` を返す薄いプロトコル。`InMemoryRdflibEndpoint` と `SPARQLWrapperEndpoint` が交換可能 |
| `Ontology` (`schema/ontology.py`) | `kinds`, `relations` (domain/range 付き) を持つ。Hetionet / PrimeKG 用のプリセットあり |
| `SchemaValidator` (`schema/validator.py`) | `QueryGraph + Ontology -> list[Violation]`。8 種類の違反を分類する |

## 拡張ポイント

| やりたいこと | 触る場所 |
|---|---|
| 別の bio-KG を取り込む | `scripts/ingest/` に `fetch_*.py` + `convert_*_to_ttl.py` を追加、`kg/` に `*KG` ローダを追加 |
| 別の SPARQL バックエンド (Blazegraph, Wikidata) | `kg/endpoint.py` の `SPARQLWrapperEndpoint(url=...)` で URL 差し替え |
| 別のコミュニティ検出アルゴリズム | `community/` に新モジュール、`scripts/compute_communities.py` の `--algo` ディスパッチを追加 |
| 別のスキーマ違反種 | `schema/constraints.py` に `ViolationKind` を足し、`schema/validator.py` で検出ロジックを足す |
