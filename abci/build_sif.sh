#!/bin/bash
# Pull the Docker image from a registry and convert it to a Singularity .sif
# on the ABCI login node. Run this BEFORE submitting any training job.
#
# Usage:
#   ./abci/build_sif.sh                           # uses defaults
#   ./abci/build_sif.sh docker.io/me/gbrag:v2     # custom image
#
# After this script, qsub_train.sh and qsub_interactive.sh expect to find the
# .sif at $GBRAG_SIF (defaults to $GBRAG_ROOT/sif/kgqa.sif).
set -euo pipefail

module load singularitypro/4.1.12

IMAGE="${1:-docker.io/${USER}/graphbase-rag:gpu}"
GBRAG_ROOT="${GBRAG_ROOT:-/groups/${PBS_GROUP:-${GROUP:-mygroup}}/graphbase-rag}"
OUT_DIR="${GBRAG_SIF_DIR:-${GBRAG_ROOT}/sif}"

# Singularity needs a tmpdir that supports fakeroot — never /home or Lustre.
export SINGULARITY_TMPDIR="${SINGULARITY_TMPDIR:-/tmp/$USER}"
mkdir -p "$OUT_DIR" "$SINGULARITY_TMPDIR"

cd "$OUT_DIR"
echo "[gbrag] pulling $IMAGE -> $OUT_DIR/kgqa.sif"
singularity pull --force kgqa.sif "docker://${IMAGE}"

ls -lh kgqa.sif
echo "[gbrag] done. Set GBRAG_SIF=$OUT_DIR/kgqa.sif in your job scripts."
