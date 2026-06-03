# ABCI deployment

Operational notes for running this project on **ABCI 3.0** (AIST). All ABCI-specific
defaults (queue, modules, paths) are encoded in the shell scripts here.

For broader background — hardware, scheduler, filesystem, network policy — see
[../docs/abci.md](../docs/abci.md).

## TL;DR — first-time deployment

```bash
# 1. From your laptop or CI: build and push the GPU image.
docker build -f Dockerfile.gpu -t docker.io/<you>/graphbase-rag:gpu .
docker push docker.io/<you>/graphbase-rag:gpu

# 2. SSH to the ABCI login node, then convert to SIF.
ssh abci
git clone https://github.com/<you>/Graphbase_RAG.git
cd Graphbase_RAG
export GBRAG_GROUP=<your-group>
export GBRAG_ROOT=/groups/$GBRAG_GROUP/graphbase-rag
ln -sfn "$PWD" "$GBRAG_ROOT"            # or rsync — your call
./abci/build_sif.sh docker.io/<you>/graphbase-rag:gpu

# 3. Pre-fetch any HF / sentence-transformers weights on the login node (only
#    the login node has reliable outbound network).
singularity exec "$GBRAG_ROOT/sif/kgqa.sif" \
    python -c "from transformers import AutoTokenizer; AutoTokenizer.from_pretrained('bert-base-uncased', cache_dir='$GBRAG_ROOT/cache/hf')"

# 4. Submit a training job.
qsub -v GBRAG_GROUP=$GBRAG_GROUP abci/qsub_train.sh
```

## Scripts

| File | Purpose |
|---|---|
| `build_sif.sh` | Login-node helper to pull a Docker image and convert to `.sif` |
| `qsub_train.sh` | Single-node H200 training job (PBS Pro). Override `GBRAG_STEPS` etc. via `qsub -v` |
| `qsub_interactive.sh` | Open an interactive shell on a compute node (`-I`) |

## Constraints we design around

* **No Docker daemon on compute nodes** — Singularity / Apptainer only. Build images on your laptop or CI.
* **Lustre hates many small files** — stage `.jsonl` / `.parquet` to `$PBS_LOCALDIR` (node-local NVMe, ~7 TB) at job start.
* **Compute nodes have limited egress** — set `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and pre-fetch weights from the login node into `/groups/<grp>/cache/`.
* **Walltime caps** — `rt_HF` 12 h on-demand, 168 h spot. For Neo4j/Virtuoso services that you want to outlive a job, dump them to `.db` on `/groups` and reload at job start.
* **Group accounting** — every `qsub` needs `-P <group>`. The scripts pick this up from `$GBRAG_GROUP`.

## Multi-node DDP (TODO)

Single-node first. When we scale: `mpirun` from inside the PBS job, map
`OMPI_COMM_WORLD_*` to torch DDP env vars, load `nccl` module. NDR200 IB on
ABCI 3.0 gives near-bare-metal allreduce per [Glenn Lockwood's notes].
