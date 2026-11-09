#!/usr/bin/env bash
# Build FLUX 3 Action DROID with the FP8r guidance-distilled weights and three cameras, on a Linux machine.
# Usage, from the repository root: nullspace/tools/build_flux.sh <image tag>
# The token in $HOME/.hf_token must have access to the two gated FLUX 3 Action repositories.
set -euo pipefail
sed -i 's/flux3_action.server droid \\/flux3_action.server droid_3cam \\/' docker/Dockerfile.serve-flux3-action
sudo docker buildx build --platform linux/amd64 --secret id=hf_token,src="$HOME/.hf_token" --provenance=false --sbom=false \
  --build-arg FLUX_POLICY_SUBFOLDER=variants/gd-fp8r -f docker/Dockerfile.serve-flux3-action -t "$1" --load .
