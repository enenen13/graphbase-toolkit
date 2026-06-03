#!/bin/bash
# Open an interactive shell on an H200 node for debugging, indexing, or running
# a long-lived service (Neo4j, Virtuoso bringup, JupyterLab via SSH tunnel).
#
# Usage:
#   ./abci/qsub_interactive.sh <group> [walltime] [queue]
#     walltime default 1:00:00
#     queue default rt_HG (1 GPU shared) — use rt_HF for the full 8x H200 node
#
# Once the job lands, you'll get a shell on a compute node (g####).
# To use JupyterLab / Neo4j Browser from your laptop, set up a tunnel:
#   ssh -J as.v3.abci.ai abci -L 17474:g0123:7474 -L 17687:g0123:7687

set -euo pipefail
GROUP="${1:?usage: $0 <group> [walltime] [queue]}"
WALL="${2:-1:00:00}"
QUEUE="${3:-rt_HG}"

exec qsub -I \
    -P "${GROUP}" \
    -q "${QUEUE}" \
    -l select=1 \
    -l walltime="${WALL}"
