# Hetionet ingestion + community detection — Stage 1 setup

End-to-end recipe to take the project from "synthetic toy KG only" to "real
Hetionet KG with community labels and an NMI-gate verdict". Run these once
per machine; the outputs persist under `data/raw/hetionet/` and
`data/processed/hetionet/`.

## Prerequisites

- Docker Desktop running
- ~500 MB free disk (TSV: ~30 MB, TTL: ~250 MB, Virtuoso DB: ~150 MB)
- Python env with `graphbase_rag` installed editable (`pip install -e .`)
- For community detection: `pip install python-igraph leidenalg`

## 0. Bring Virtuoso up

```powershell
docker compose -f docker-compose.dev.yml up -d virtuoso
```

Wait ~10 s, then verify:

```powershell
curl http://localhost:8890/sparql
```

Should return an HTML SPARQL form, not "connection refused".

**If you already had Virtuoso running before this PR**: restart it so the new
`VIRT_Parameters_DirsAllowed` env var takes effect (`/data/raw` must be in
that list for the bulk loader to read your TTL):

```powershell
docker compose -f docker-compose.dev.yml down
docker compose -f docker-compose.dev.yml up -d virtuoso
```

## 1. Download Hetionet TSV (~30 MB)

```powershell
python scripts/ingest/fetch_hetionet.py
```

Drops `nodes.tsv` and `edges.sif.gz` into `data/raw/hetionet/`.
Output ends with a `sha256 = ...` line per file — pin those values in
`scripts/ingest/fetch_hetionet.py:32` once you've verified them, so future
runs catch upstream tampering.

## 2. Convert TSV → Turtle

```powershell
python scripts/ingest/convert_hetionet_to_ttl.py
```

Produces `data/raw/hetionet/hetionet.ttl` (~250 MB plaintext). Expected log:

```
  47031 nodes
  2250197 edges (skipped 0 unknown metaedges)
```

If "skipped" is non-zero, Hetionet has shipped a new metaedge — update
`HETIONET_METAEDGES` in both `scripts/ingest/convert_hetionet_to_ttl.py` and
`src/graphbase_rag/kg/hetionet.py` (keep them identical) before continuing.

## 3. Bulk-load into Virtuoso

PowerShell does not allow the bash `< file` redirect (`<` is a reserved
operator). Pass the SQL script as an argument instead — it works in
PowerShell, cmd.exe, and bash identically. **Virtuoso's isql takes
positional arguments** (host:port, user, password, script) — not GNU-style
`-U` / `-P` flags:

```powershell
docker exec gbrag-virtuoso isql 1111 dba dba /scripts/load_hetionet.sql
```

The container has `./scripts/virtuoso/` mounted at `/scripts/` (see
`docker-compose.dev.yml:27`), so the file path is `/scripts/load_hetionet.sql`
from inside the container. `1111` is Virtuoso's default iSQL port; host
defaults to localhost when only a port is given.

Takes ~30 s. The script ends by printing a triple count — expect
**~2.34 M** (2.25 M edges + 47 k rdf:type + 47 k rdfs:label).

Sanity-check via the SPARQL endpoint:

```powershell
curl -G http://localhost:8890/sparql --data-urlencode "query=SELECT (COUNT(*) AS ?n) WHERE { GRAPH <http://gbrag/hetionet> { ?s ?p ?o } }" -H "Accept: application/json"
```

## 4. Run community detection (weighted Leiden)

```powershell
python scripts/compute_communities.py hetionet --algo weighted_leiden
```

Output:

- `data/processed/hetionet/communities.json`
  — `{entity_to_community, entity_to_type}` partitions
- `data/processed/hetionet/communities_summary.json`
  — algorithm metadata + size histogram + NMI verdict

The script prints the NMI verdict at the end. **Pass criterion:**
`NMI(community, kind) ≤ 0.5`. If it's higher, communities are correlating
too strongly with node kind — see the "NMI gate fail" troubleshooting
section below.

## 5. Second-pass partition with metapath2vec

`scripts/compute_communities.py hetionet --algo metapath2vec` runs the
heterogeneous-walk → skip-gram → kNN → Leiden pipeline. Targets GPU
(~30 min on a single H100). Useful as a second partition to compare
against weighted-Leiden via NMI.

---

## Troubleshooting

### Virtuoso refuses to start (port conflict)

Port 8890 / 1111 already in use. Edit `docker-compose.dev.yml:16-17` to map
to different host ports.

### "SR186: Read of file '/data/raw/hetionet/hetionet.ttl' failed"

The bulk loader can't read the file. Three common causes (check in order):

1. **`/data/raw` not in DirsAllowed.** Most common. Verify the running
   container has the env var:
   ```powershell
   docker exec gbrag-virtuoso env | findstr DirsAllowed
   ```
   If you don't see `VIRT_Parameters_DirsAllowed=., /data/raw, ...`, the
   compose env didn't take. Restart with `docker compose down && up -d
   virtuoso`.
2. The TTL hasn't been generated yet — re-run step 2.
3. Virtuoso was started before `data/raw/hetionet/` existed and the mount
   resolved to a different inode. `docker compose down virtuoso && up -d
   virtuoso`.

### "Cannot start isql connection ... no such file or directory"

Wrong path to the SQL script. The file lives at `/scripts/load_hetionet.sql`
*inside* the container (mounted from `./scripts/virtuoso/` on the host).
Don't pass the host path.

### `ld_dir` complains "Function does not exist"

You're talking to an old Virtuoso. The bulk-load API requires Virtuoso 7+.
The `openlink/virtuoso-opensource-7:latest` image (used in
`docker-compose.dev.yml:14`) is fine; downgrade-only fix is to pull v7
explicitly.

### NMI gate fail (`NMI > 0.7`)

Communities have aligned with node kinds — the partition is "Compounds vs
Diseases vs Genes vs ...", which is just the ontology. Fixes in order of
preference:

1. **Re-weight metaedges** in `HETIONET_DEFAULT_WEIGHTS`
   (`scripts/compute_communities.py:24-46`). Down-weight same-kind edges
   (GiG, CrC, DrD) more aggressively; up-weight cross-kind edges (CtD, DaG)
   more aggressively.
2. **Increase resolution** (`--resolution 1.5` or `2.0`) to favour smaller
   communities that cut across kind boundaries.
3. **Switch to metapath2vec** (step 5) — meta-paths are designed to bridge
   kinds and typically produce lower NMI(community, kind).
4. If none work, the paper framing needs to fall back to "ontology subdomain"
   (a much coarser region) as the unit instead of community. The ladder
   then becomes `ontology < global` instead of `community < ontology <
   global` — weaker but salvageable.

### Bulk load slow / unresponsive

`rdf_loader_run()` runs single-threaded by default. For Hetionet's 2.25 M
triples this finishes in ~30 s; if it stalls, check `docker stats
gbrag-virtuoso` — if memory is pinned at 5 GB, bump `NumberOfBuffers` in
`docker-compose.dev.yml:22`.
