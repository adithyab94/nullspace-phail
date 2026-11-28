#!/bin/sh
# v6 (molmobot_flux_lab_flow3, commit d580ebed) to competition.sim_stage_2_v5. Run only with the user's go.
# Usage: submit_v6.sh <unique transaction key>
set -eu
cd /tmp
positronic eval run \
  --policy-image="docker.io/adibrao/nullspace-flux@sha256:721a50e8fd6dd3d092bc52cd1cd65233cbe2d60270c0484c39e2f9b13fd62b3e" \
  --eval=competition.sim_stage_2_v5 \
  --registry-username=adibrao \
  --registry-password-file="$HOME/.config/positronic/registry-password" \
  --transaction-key="$1" 2>&1 | grep -v "HTTP Request" | grep -vi password
