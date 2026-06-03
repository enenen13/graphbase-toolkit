# PrimeKG ingestion + community detection — Stage 1.5

Companion to [hetionet_setup.md](hetionet_setup.md). PrimeKG is ~2× larger
than Hetionet (129 k nodes / 4 M edges) but uses the same Virtuoso /
Leiden pipeline.

## Step 1: Download PrimeKG kg.csv (~500 MB)

```powershell
python scripts/ingest/fetch_primekg.py
```

The script tries the Harvard Dataverse direct-download API. If that fails
(file id was re-versioned by upstream), follow the printed manual
instructions: download ``kg.csv`` from
<https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/IXA7BM>
and save to ``data/raw/primekg/kg.csv``.

## Step 2: Convert CSV → Turtle

```powershell
python scripts/ingest/convert_primekg_to_ttl.py
```

Streams ``kg.csv`` once and emits ``primekg.ttl`` (~600 MB plaintext).
Expected log:

```
done: ~129000 entities (10 kinds), ~4000000 edges (30 relations)
```

## Step 3: Bulk-load into Virtuoso

```powershell
docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_primekg.sql
```

Takes 2-5 min (about 3× Hetionet runtime). Expected triple count:
**~4.2 M** (~4 M edges + ~129 k rdf:type + ~129 k labels).

## Step 4: Community detection (weighted Leiden)

```powershell
python scripts/compute_communities.py primekg --algo weighted_leiden
```

`PRIMEKG_DEFAULT_WEIGHTS` in `scripts/compute_communities.py` downweights
same-kind relations (`ppi`, `disease_disease`, etc.) and upweights
clinically meaningful cross-kind ones (`treats`, `indication`,
`contraindication`). NMI(community, kind) is logged at the end.

If the NMI gate fails (≥ 0.7), follow the same iterations as
[hetionet_setup.md](hetionet_setup.md#nmi-gate-fail-nmi--07): re-tune
weights → increase resolution → switch to metapath2vec.

## Step 5: Inspect communities

`scripts/analyze_communities.py primekg` prints the top-k communities by
size with their kind composition and a handful of exemplar entities.
Useful sanity check before downstream use.
