#!/bin/bash
# Single-node H200 training job for ABCI 3.0.
#
# Usage:
#   qsub -v GBRAG_GROUP=<your-group> abci/qsub_train.sh
#
# Override defaults at submission:
#   qsub -v GBRAG_GROUP=foo,GBRAG_STEPS=2000 abci/qsub_train.sh

#PBS -N gbrag-train
#PBS -q rt_HF                         # rt_HF = on-demand H200 full node (8x H200)
#PBS -l select=1
#PBS -l walltime=12:00:00              # on-demand max
#PBS -j oe
#PBS -m abe                            # email on abort/begin/end

set -euo pipefail

# ---- account / paths ----
: "${GBRAG_GROUP:?set -v GBRAG_GROUP=<your-abci-group>}"
GBRAG_ROOT="${GBRAG_ROOT:-/groups/${GBRAG_GROUP}/graphbase-rag}"
GBRAG_SIF="${GBRAG_SIF:-${GBRAG_ROOT}/sif/kgqa.sif}"
GBRAG_CACHE="${GBRAG_CACHE:-${GBRAG_ROOT}/cache}"
GBRAG_STEPS="${GBRAG_STEPS:-50000}"

# ---- modules ----
module load singularitypro/4.1.12

# ---- stage data to node-local NVMe (Lustre is bad at many small files) ----
mkdir -p "$PBS_LOCALDIR/data"
if [ -d "${GBRAG_ROOT}/data/processed/synthetic_webqsp" ]; then
  cp -r "${GBRAG_ROOT}/data/processed/synthetic_webqsp" "$PBS_LOCALDIR/data/"
fi

# ---- run training ----
# Bind project root to /work, NVMe staging to /local.
# HF / wandb caches live under the group share so they survive across jobs.
# Run offline by default — pre-fetch models from the login node.
singularity exec --nv \
    --bind "${GBRAG_ROOT}:/work" \
    --bind "${PBS_LOCALDIR}:/local" \
    --env GBRAG_DEVICE=cuda \
    --env GBRAG_PRECISION=bf16 \
    --env HF_HOME="/work/cache/hf" \
    --env TRANSFORMERS_CACHE="/work/cache/hf" \
    --env TORCH_HOME="/work/cache/torch" \
    --env WANDB_DIR="/work/cache/wandb" \
    --env HF_HUB_OFFLINE=1 \
    --env TRANSFORMERS_OFFLINE=1 \
    "${GBRAG_SIF}" \
    /work/scripts/train_graph_lm.py \
    data.paths.train=/local/data/synthetic_webqsp/train.jsonl \
    data.paths.val=/local/data/synthetic_webqsp/val.jsonl \
    +device=cuda \
    model.training.max_steps=${GBRAG_STEPS}
