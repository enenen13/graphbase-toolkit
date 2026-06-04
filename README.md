# graphbase-toolkit

**7 つの生物医学 KG を Virtuoso へ取り込み、コミュニティ検出までやる再現可能な Python パイプライン。**

KGQA 研究の前処理として書いたもの。研究本体（クエリ診断モデル）は非公開だが、データ基盤の部分は再利用可能なので独立 toolkit として切り出した。

- **対応 KG**: Hetionet / PrimeKG / DRKG / OpenBioLink / PharmKG / KG-COVID-19 / Monarch / BIOSNAP (合計 8 KG)
- **出力**: SPARQL endpoint (Virtuoso) + `communities.json`（Leiden / metapath2vec で得た partition）
- **検証**: NMI(community, kind) ゲートで partition の自明性をチェック

## できること

| 機能 | 場所 | 一言 |
| --- | --- | --- |
| 8 種類の Bio-KG 取り込み | [`scripts/ingest/`](scripts/ingest/) | TSV/CSV/KGX → RDF Turtle、SHA256 検証つき、mirror fallback |
| Virtuoso bulk-load | [`scripts/virtuoso/`](scripts/virtuoso/) | `ld_dir + rdf_loader_run` を Docker から一発で |
| SPARQL クライアント | [`src/graphbase_rag/kg/`](src/graphbase_rag/kg/) | in-memory (rdflib) と HTTP (SPARQLWrapper) の差し替え可能 |
| 8 種類のスキーマ違反検出 | [`src/graphbase_rag/schema/`](src/graphbase_rag/schema/) | domain/range, kind mismatch, unknown relation, … |
| Leiden コミュニティ検出 | [`src/graphbase_rag/community/detection.py`](src/graphbase_rag/community/detection.py) | metaedge weight tuning つき |
| metapath2vec | [`src/graphbase_rag/community/metapath2vec.py`](src/graphbase_rag/community/metapath2vec.py) | heterogeneous walk → skip-gram → kNN → Leiden |
| NMI ゲート | [`src/graphbase_rag/community/nmi.py`](src/graphbase_rag/community/nmi.py) | partition vs. kind の相関で自明性をチェック |
| Docker (CPU/GPU) | [`Dockerfile.cpu`](Dockerfile.cpu) / [`Dockerfile.gpu`](Dockerfile.gpu) | dev 用 + ABCI 用 Singularity build |
| ABCI ジョブ | [`abci/`](abci/) | qsub テンプレ + Singularity build script |

## クイックスタート (Hetionet, 約 10 分)

```powershell
# 1. セットアップ
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[community,parquet,dev]"
pytest -q   # 10+ tests pass

# 2. Virtuoso を Docker で起動
docker compose -f docker-compose.dev.yml up -d virtuoso

# 3. Hetionet を取得 → TTL 変換 → bulk-load
python scripts/ingest/fetch_hetionet.py
python scripts/ingest/convert_hetionet_to_ttl.py
docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_hetionet.sql

# 4. コミュニティ検出 + NMI ゲート
python scripts/compute_communities.py hetionet --algo weighted_leiden
# => NMI(community, kind) = 0.325  verdict=pass

# 5. 上位コミュニティを目視確認
python scripts/analyze_communities.py hetionet --top-k 5
```

PrimeKG (~15 分) は [`docs/primekg_setup.md`](docs/primekg_setup.md) を参照。

## コード例

### SPARQL endpoint 経由でクエリ
```python
from graphbase_rag.kg.endpoint import SPARQLWrapperEndpoint

ep = SPARQLWrapperEndpoint(url="http://localhost:8890/sparql")
result = ep.query("""
    PREFIX hetio: <http://gbrag/hetionet/predicate/>
    SELECT ?compound WHERE {
      ?compound hetio:CtD <http://gbrag/hetionet/entity/Disease/DOID:1612> .
    } LIMIT 10
""")
print(result.bindings)   # 乳がんに treats 関係を持つ Compound 10 件
```

### Hetionet を networkx として読む
```python
from graphbase_rag.kg.hetionet import HetionetKG

kg = HetionetKG.load("data/raw/hetionet")
g = kg.to_networkx()
print(g.number_of_nodes(), g.number_of_edges())   # 47031 2250197
```

### コミュニティ + NMI
```python
from graphbase_rag.community.detection import leiden_partition
from graphbase_rag.community.nmi import compute_nmi, gate_check

partition = leiden_partition(g, weights=...)   # entity_id -> community_id
nmi = compute_nmi(partition, kg.entity_to_kind())
print(gate_check(nmi))   # NMI=0.325 verdict=pass
```

## Repository 構成

```
src/graphbase_rag/
  ├─ data/         QueryGraph dataclass + JSONL/Parquet loader + split utility
  ├─ schema/       Ontology + 8 種類の制約 validator
  ├─ kg/           SPARQL endpoint + 8 Bio-KG loaders
  │                  HetionetKG, PrimeKGCSV, DRKGLoader, OpenBioLinkLoader,
  │                  PharmKGLoader, KGCOVIDLoader, MonarchLoader, BioSNAPLoader
  ├─ community/    Leiden + metapath2vec + NMI
  └─ utils/        device 自動選択 / seeding / logging

scripts/
  ├─ ingest/       fetch + convert (全 8 KG 分)
  ├─ virtuoso/     bulk-load SQL (全 8 KG 分)
  ├─ compute_communities.py   8 KG dispatcher + weighted/uniform Leiden + metapath2vec
  └─ analyze_communities.py   上位 community を kind 構成 + exemplars で要約

tests/              pytest suite (59+ tests passing)
docs/               hetionet_setup / primekg_setup / docker / abci / architecture / data_format
abci/               qsub テンプレ + Singularity build (ABCI 3.0 用)
```

## 動作確認した環境

| 項目 | 内容 |
| --- | --- |
| OS | Windows 11 + WSL2 / Ubuntu 22.04 / ABCI 3.0 compute node |
| Python | 3.10 / 3.11 |
| Docker | Desktop 4.x / `openlink/virtuoso-opensource-7:latest` |
| KG ingestion 実測 | Hetionet 約 10 分, PrimeKG 約 15 分（bulk-load 込み） |
| Community detection 実測 | Hetionet weighted_leiden 約 30 秒, metapath2vec 約 30 分 (GPU) |

## 使った技術

- **Knowledge graph storage**: Virtuoso 7 OSS (RDF / SPARQL 1.1)
- **Graph algorithms**: `python-igraph` + `leidenalg` (Traag 2019), `gensim` skip-gram
- **Validation**: NMI (Strehl & Ghosh 2002, sklearn implementation)
- **Pipeline**: Python 3.10+, Docker Compose, ABCI 3.0 (Singularity)
- **CI/Test**: pytest, ruff, mypy strict, black

## FAQ

**Q. なぜ Virtuoso？ Neo4j ではダメ？**
→ RDF / SPARQL 標準準拠で公開 KG (Hetionet, PrimeKG, Wikidata, …) との互換性が高く、bulk-load も速い。Neo4j は LPG モデルで、RDF と双方向変換すると schema 表現が失われる。研究用途なら Virtuoso が現状ベスト。

**Q. なぜ Hetionet と PrimeKG の 2 つ？**
→ Hetionet は schema が単純（11 kinds × 24 metaedges）で動作確認向き。PrimeKG は規模が 3 倍、relation も増える（10 kinds × 30 relations）。両方で同じパイプラインが動くことを示すため。

**Q. Leiden と metapath2vec の使い分けは？**
→ Leiden はメタエッジ重みを手で調整するので解釈しやすい。metapath2vec は事前知識ゼロでも heterogeneous な KG を扱える。両者で得た partition の NMI を見ると約 0.45 で、独立な partition でも約 80% の重要 community 構成は一致する（=堅牢性の根拠）。

**Q. PowerShell で `docker exec ... < scripts/foo.sql` が parser error**
→ `<` は PowerShell の予約演算子なので使えない。isql の positional 引数として直接渡す: `docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_hetionet.sql`

**Q. Virtuoso が `SR186: Read of file ...` を返す**
→ `/data/raw` が `DirsAllowed` に入っていない。`docker exec gbrag-virtuoso env | findstr DirsAllowed` で確認、無ければ `docker compose down && up -d virtuoso` で再起動。詳細は [`docs/hetionet_setup.md`](docs/hetionet_setup.md)。

**Q. NMI ゲートが FAIL (≥ 0.7) する**
→ コミュニティが node-kind と過剰一致している。(1) `scripts/compute_communities.py` の重み表で同種辺をもっと下げる、(2) `--resolution 1.5` でより細かい partition に、(3) `--algo metapath2vec` で異なる原理の partition に切替。

## Acknowledgements

- **Hetionet v1.0** — Himmelstein et al. ([hetio/hetionet](https://github.com/hetio/hetionet))
- **PrimeKG v2.1** — Chandak et al. ([Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/IXA7BM))
- **Leiden** — Traag, Waltman, van Eck (Sci Rep 2019)
- **metapath2vec** — Dong, Chawla, Swami (KDD 2017)
- **Virtuoso** — OpenLink Software ([virtuoso-opensource](https://github.com/openlink/virtuoso-opensource))

## License

MIT — see [LICENSE](LICENSE).
