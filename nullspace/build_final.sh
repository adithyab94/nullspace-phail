#!/usr/bin/env bash
# Build Null Space's final competition entry (v15) from this repository, in the three steps that made the submitted
# image. The README at the root says what each step is for and what you need first.
#
# Usage, from any directory:  nullspace/build_final.sh <image tag>
#   HF_TOKEN_FILE   the file with your Hugging Face token (default: where `hf auth login` writes it)
#
# The image stays on this machine. It holds the FLUX weights, so push it to a private repository only.
set -euo pipefail

tag=${1:?usage: nullspace/build_final.sh <image tag>}
token=${HF_TOKEN_FILE:-$HOME/.cache/huggingface/token}
command=molmobot_flux_lab_flow3_sd_tasktype2_grip50h15
[ -s "$token" ] || { echo "No Hugging Face token in $token. Run 'hf auth login' or set HF_TOKEN_FILE." >&2; exit 1; }

cd "$(dirname "${BASH_SOURCE[0]}")/.."
git rev-parse -q --verify 'final-entry^{commit}' >/dev/null ||
  { echo "No tag 'final-entry'. Clone with git, not the zip file, then run 'git fetch --tags'." >&2; exit 1; }

# Step 2 and 3 start from a local image, which a docker-container builder cannot see.
build() { docker buildx build --builder default --platform linux/amd64 --provenance=false --sbom=false "$@"; }

echo "== 1/3 FLUX 3 Action: one-step distilled, FP8 (downloads about 17 GB)"
build --secret "id=hf_token,src=$token" --build-arg FLUX_POLICY_SUBFOLDER=variants/sd-fp8r \
  -f docker/Dockerfile.serve-flux3-action -t nullspace/flux3-sd-fp8r:local .

echo "== 2/3 MolmoBot-DROID and the router on top"
build --build-arg FLUX_IMAGE=nullspace/flux3-sd-fp8r:local --build-arg COMMAND="$command" \
  -f docker/Dockerfile.serve-molmobot-flux -t nullspace/molmobot-flux:local .

echo "== 3/3 The router files of the submitted image, from the tag final-entry"
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
git archive final-entry positronic/vendors/router | tar -x -C "$context"
build --build-arg BASE=nullspace/molmobot-flux:local --build-arg COMMAND="$command" \
  -f docker/Dockerfile.patch-molmobot-flux -t "$tag" "$context"

size=$(docker image inspect -f '{{.Size}}' "$tag")
echo "Built $tag: $size bytes unpacked. The platform refuses an image above 55000000000, and counts about 0.4e9 more."
