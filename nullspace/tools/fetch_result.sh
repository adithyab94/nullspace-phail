#!/usr/bin/env bash
# Save result.json and policy.log of a finished submission into nullspace/results/<id>-<tag>/.
# Usage: nullspace/tools/fetch_result.sh <submission_id> <tag>
set -euo pipefail
id=$1; tag=$2
dir=$(dirname "$0")/../results/$id-$tag
mkdir -p "$dir"
status=$(positronic eval status --id "$id")
for name in result policy_log; do
  url=$(grep -oE "'$name': '[^']+'" <<<"$status" | sed -E "s/^'$name': '//; s/'$//")
  [ -n "$url" ] || continue
  out=$dir/${name/policy_log/policy.log}; [ "$name" = result ] && out=$dir/result.json
  curl -sf "$url" -o "$out"
done
ls -la "$dir"
