#!/usr/bin/env bash
# Wait for the 31 Oct submission day, submit four v5 variants (the fifth slot is kept for a follow-up) pinned by digest, then watch them.
# Safe to run again at any time: each variant has a fixed transaction key, so a rerun returns the same
# submission and spends nothing new. Usage: bash nullspace/tools/submit_v5.sh [log file]
set -u
OUT=${1:-submit_v5.log}
target=$(date -u -d '2026-10-31 00:02:00' +%s)
while [ "$(date -u +%s)" -lt "$target" ]; do sleep 60; done
declare -A ids
for v in h16-flow5:sha256:861f9e3d048b92e88dd5f8ae5015e8a182b9bad503f59e074ee85e4cf6b02484 \
         h12-flow5:sha256:1de95553b91c188ac305b5e91b43aa46bce9654b790ab56eb6d60f961398b6b4 \
         h16-flow5-nohist:sha256:c4770d6a39ec24cf780d0696fbc18a46e3a3e17876b45f313630ebd3b7196702 \
         flow3:sha256:f19a57b3f313a7248778f5e71dd66e9ebc963f6cbfa24eaadd789c1241b766ff; do
  n=${v%%:*}; d=${v#*:}
  line=$(positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@$d \
         --transaction-key=nullspace-v5-$n-20261031 2>&1 | grep -E '^submission|refus|error|limit' | head -2 | tr '\n' ' ')
  echo "$(date -u +%H:%M) $n $line" | tee -a "$OUT"
  id=$(echo "$line" | grep -o -E 'submission [0-9a-f]{16}' | cut -d' ' -f2)
  [ -n "$id" ] && ids[$n]=$id
done
declare -A prev
while :; do
  open=0
  for n in "${!ids[@]}"; do
    s=$(positronic eval status --id ${ids[$n]} 2>&1 | grep -E '^submission|stage:|scores' | grep -v http | tr '\n' ' ')
    [ "$s" != "${prev[$n]:-}" ] && echo "$(date -u +%H:%M) $n $s" | tee -a "$OUT" && prev[$n]="$s"
    case "$s" in *finished*|*errored*|*cancelled*) ;; *) open=$((open+1));; esac
  done
  [ $open -eq 0 ] && break
  sleep 300
done
echo "all done" | tee -a "$OUT"
