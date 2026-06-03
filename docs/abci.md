# ABCI 3.0 deployment

Operational reference for **ABCI 3.0** (AIST AI Bridging Cloud Infrastructure).
Pairs with the runnable scripts under [`abci/`](../abci/). Numbers and policies
below are from the ABCI 3.0 official docs and dated user reports; verify in the
portal on first login as some quotas vary by group.

## What's there

* **766 nodes**, each with **8× NVIDIA H200 SXM5 (141 GB HBM3e, 4.8 TB/s)**,
  HPE Cray XD670, 2× Xeon Platinum 8558 (96c total), 2 TiB DDR5,
  2× 7.68 TB NVMe local, 8× InfiniBand NDR200.
* **Scheduler**: Altair PBS Professional 2022.1.6 (`qsub`; `qrsh` from ABCI 2.0
  era no longer exists, use `qsub -I`).
* **No GPU other than H200**. V100 / A100 are retired; ABCI 2.0 was decommissioned
  on 2025-09-30.

## Containers

* **Apptainer / SingularityCE 4.1** + **SingularityPRO 4.1.12** available.
  Load with `module load singularitypro/4.1.12`.
* **No Docker daemon** on compute nodes (root-required). Use Singularity.
* **Building images on ABCI**: `singularity build --fakeroot` works only when
  `SINGULARITY_TMPDIR` points to node-local `$PBS_LOCALDIR` or `/tmp` — never
  `$HOME` or `/groups` (Lustre fakeroot fails). Recommended workflow: **build
  on your laptop, push to Docker Hub / GHCR, pull on ABCI**.
* `singularity run --nv docker://...` GPU pass-through works for H200.

## Workflow recipe (KGQA)

```
[laptop]              [Docker Hub]              [ABCI login]            [ABCI compute]
docker build  --->  docker push  --->  singularity pull  --->  qsub abci/qsub_train.sh
```

The [`abci/`](../abci/) directory ships the relevant pieces:

1. **`build_sif.sh`** — runs `singularity pull` on the ABCI login node.
2. **`qsub_train.sh`** — PBS Pro job script; stages parquet/jsonl to
   `$PBS_LOCALDIR`, runs the training entrypoint inside the SIF.
3. **`qsub_interactive.sh`** — opens an interactive shell on a GPU node for
   debugging / data prep / bringing up Neo4j.

## Filesystem

| Path | Backend | Quota (default) | Use |
|---|---|---|---|
| `/home/<user>` | Lustre | 2 TB | dotfiles, repo checkout |
| `/groups/<grp>` | Lustre | expandable per group | shared data, model caches, SIFs |
| `/groups_s3` | S3-style | 50 TB | object-store-style storage for large dumps |
| `$PBS_LOCALDIR` | NVMe (per node) | 7 TB | **stage hot training data here at job start** |

**Lustre dislikes many small files** (`~4-12M` per directory hard cap;
metadata-bound throughput). Implication for this project:

* Prefer **parquet** over `.jsonl` shards for processed corpora (a 100k-query
  jsonl = 100k inode operations; parquet is one file + footer).
* Stage parquet to `$PBS_LOCALDIR` at job start; the train script already does
  this for `synthetic_webqsp`.
* HF tokenizer / model caches go in `/groups/<grp>/cache/hf` so they survive
  across jobs and don't fill `/home`.

## Network

* **Login nodes** have outbound network — use them to pre-fetch Hugging Face
  models, pip wheels, and arXiv data.
* **Compute nodes** are behind a NAT / proxy; direct egress to Docker Hub,
  HF Hub, wandb, PyPI is **not guaranteed**. Pre-fetch from the login node and
  run with `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` (already set in
  `qsub_train.sh`).
* If a job genuinely needs egress, check the portal's "Network" page for the
  current `HTTP_PROXY` / `HTTPS_PROXY` hostnames; bake them into the
  `singularity exec --env` block.

## Long-running services

A Neo4j or Virtuoso bringup inside a job works, but the **walltime caps** are:

* `rt_HF` on-demand: 12 h
* `rt_HF` spot: 168 h (7 days, can be preempted)

For a KG that needs frequent reloading, dump the DB to `/groups/<grp>/dumps/` at
the end of each job and restore at the start of the next. Avoid running a
"persistent service" pattern on ABCI; it isn't designed for that.

To reach the service from your laptop:

```bash
# Start the job interactively, note the assigned hostname (e.g. g0123)
./abci/qsub_interactive.sh <group> 4:00:00 rt_HG
# Inside the job: start Neo4j on port 7474 (and 7687 for Bolt)
singularity exec ${GBRAG_SIF} neo4j console &

# From your laptop:
ssh -J as.v3.abci.ai abci -L 17474:g0123:7474 -L 17687:g0123:7687
# Browse to http://localhost:17474
```

Open OnDemand is enhanced (mid-2025) and offers a managed JupyterLab option
that may avoid the manual tunnel — check the portal.

## Multi-node DDP (future)

Single-node H200×8 is enough for most experiments. When scaling out:

* Submit with `select=N` and `mpirun` from inside the PBS job.
* Map `OMPI_COMM_WORLD_{SIZE,RANK,LOCAL_RANK}` to `WORLD_SIZE/RANK/LOCAL_RANK`.
* `module load nccl`; NDR200 IB gives near-bare-metal allreduce.
* HuggingFace Accelerate works (per a Dec-2023 user report on ABCI 2.0; still
  applicable architecturally).

## What we bake into the project

| Decision | Where it lives |
|---|---|
| Data paths via env var `GBRAG_DATA_ROOT` | `.env.example`, loader fallbacks |
| Caches under `/groups/<grp>/cache/` | `qsub_train.sh` exports HF/TRANSFORMERS/TORCH/WANDB env vars |
| Offline mode by default | `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` in `qsub_train.sh` |
| Device + precision config | `configs/device/cuda.yaml` (bf16 for H200) + `utils/device.py` |
| Parquet over jsonl at scale | documented in [data_format.md](data_format.md); loader added in `data/loaders.py` |

## Open questions (verify on first session)

* Exact `HTTP_PROXY` hostname for compute-node egress (portal Network page).
* Whether `singularity build --fakeroot` is permitted in the 2026 service term.
* Open OnDemand managed JupyterLab availability for our group.

## Sources

- [ABCI 3.0 System Overview](https://docs.abci.ai/v3/en/system-overview/)
- [ABCI 3.0 Containers](https://docs.abci.ai/v3/en/containers/)
- [ABCI 3.0 Job Execution](https://docs.abci.ai/v3/en/job-execution/)
- [ABCI 3.0: Evolution](https://arxiv.org/abs/2411.09134) (Nov 2024)
- Glenn Lockwood's ABCI 3.0 system notes
