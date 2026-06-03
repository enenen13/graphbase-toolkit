# Docker (local development)

Docker is used for **local development and CI**, and as a **build target that
Singularity pulls** when deploying to ABCI. We do not use Docker daemons on
HPC clusters; see [abci.md](abci.md) for the Singularity path.

## Images

| File | Image tag | Base | Used for |
|---|---|---|---|
| `Dockerfile.cpu` | `graphbase-rag:cpu` | `python:3.11-slim` | CI tests, CPU-only experiments |
| `Dockerfile.gpu` | `graphbase-rag:gpu` | `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime` | GPU dev, ABCI Singularity source |

### Build

```bash
docker build -f Dockerfile.cpu -t graphbase-rag:cpu .
docker build -f Dockerfile.gpu -t graphbase-rag:gpu .
```

### Run a smoke test

```bash
docker run --rm graphbase-rag:cpu -m pytest -q
```

### Run a script

```bash
docker run --rm \
    -v "$(pwd)/data:/work/data" \
    -v "$(pwd)/results:/work/results" \
    graphbase-rag:cpu /work/scripts/run_e2e_demo.py --steps 100
```

### Push for ABCI

```bash
docker tag  graphbase-rag:gpu docker.io/<you>/graphbase-rag:gpu
docker push docker.io/<you>/graphbase-rag:gpu
```

## docker-compose for dev services

[`docker-compose.dev.yml`](../docker-compose.dev.yml) stands up the back-end
services the project optionally talks to. Profiles let you start them
independently.

| Service | Port(s) | Profile | Purpose |
|---|---|---|---|
| `virtuoso` | 8890 (HTTP/SPARQL), 1111 (iSQL) | *(default)* | SPARQL endpoint used by `D_retrieval` |
| `neo4j` | 7474 (Browser), 7687 (Bolt) | `analytics` | Optional graph-analytics workspace |
| `jupyter` | 8888 | `notebook` | Editable-install notebook on the project |

```bash
# Just the SPARQL endpoint:
docker compose -f docker-compose.dev.yml up -d virtuoso

# Add Neo4j for analytics:
docker compose -f docker-compose.dev.yml --profile analytics up -d neo4j

# Add JupyterLab too:
docker compose -f docker-compose.dev.yml --profile notebook up -d jupyter
```

After it's up:

- **Virtuoso SPARQL** at <http://localhost:8890/sparql>; ingest dumps by
  dropping them in `data/raw/` and running `isql 1111 dba dba`.
- **Neo4j Browser** at <http://localhost:7474> (user `neo4j`, password
  `gbrag-dev`).
- **Jupyter** at <http://localhost:8888/?token=gbrag-dev>.

## Pointing the scorer at a live endpoint

```python
from graphbase_rag.kg.endpoint import SPARQLWrapperEndpoint
from graphbase_rag.scoring.retrieval import RetrievalDeviationScore

endpoint = SPARQLWrapperEndpoint("http://localhost:8890/sparql")
retrieval = RetrievalDeviationScore(endpoint)
```

The in-memory `InMemoryRdflibEndpoint` used by the demo conforms to the same
`KGEndpoint` protocol, so the rest of the pipeline doesn't change.

## CI

CI runs `Dockerfile.cpu` + `pytest -q`. The GPU image is built but not
exercised in CI (no GPU runners). When adding a dependency to `pyproject.toml`,
re-test locally with:

```bash
docker build -f Dockerfile.cpu -t graphbase-rag:cpu . && \
docker run --rm graphbase-rag:cpu -m pytest -q
```
