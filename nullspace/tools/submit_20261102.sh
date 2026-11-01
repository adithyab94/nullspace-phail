#!/usr/bin/env bash
# The 2 Nov plan (nullspace/NEXT.md), run unattended: the team is away all day.
#   00:01 UTC  slot 1: Img-DROID lead6.
#   When slot 1 has 10 episodes done: slots 2-4 (Img lead6 rerun, Img lead4, Img h8 lead4).
#   If slot 1 errors or has no 10 episodes after 60 min: slots 2-4 go to the current model instead.
#   When 1-4 finish: slot 5 reruns the best Img variant if it scored >= 0.60, else the current model's lead6.
# Every submission id goes to results/20261102-submissions.txt, and the results are committed and pushed after
# slots 1-4 finish. The script exits after submitting slot 5; tools/watch_and_push.sh waits for that one.
# Usage: submit_20261102.sh <img lead6 digest> <img lead4 digest> <img h8 lead4 digest>
set -u
cd "$(dirname "$0")/.."
R=docker.io/adibrao/nullspace-policy@sha256
IMG_LEAD6=$1 IMG_LEAD4=$2 IMG_H8=$3
DROID_LEAD6=67042a2210799b71da0fdc802c6b1a67f84ada9763a37a4548effc249d6480e0
DROID_NOHIST=c4770d6a39ec24cf780d0696fbc18a46e3a3e17876b45f313630ebd3b7196702
DROID_LEAD4=2a5ffd454afb00a998b52502cf681633ef670ad885a794154387799a4daf9ad5
declare -A ids

log() { echo "$(date -u +%H:%M) $*"; }

submit() {  # name digest
  local out id
  for try in 1 2 3; do
    out=$(positronic eval run --policy-image=$R:$2 --transaction-key=nullspace-v7-$1-20261102 2>&1)
    id=$(grep -oE 'submission [0-9a-f]{15,16}' <<<"$out" | head -1 | cut -d' ' -f2)
    [ -n "$id" ] && break
    log "$1 attempt $try failed: $(grep -v http <<<"$out" | tail -2 | tr '\n' ' ')"; sleep 60
  done
  ids[$1]=${id:-}; log "$1 submitted ${id:-NONE}"
  echo "$1 ${id:-NONE} $2" >> results/20261102-submissions.txt
}

push() {  # message
  git add -f results && git add tools && git -c user.name=adithyab94 -c user.email=29703969+adithyab94@users.noreply.github.com commit -q -m "$1

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git push -q fork molmobot-droid && log "pushed: $1"
}

status() { positronic eval status --id "$1" 2>&1 | grep -v http; }
done_count() { status "$1" | grep -oE "'done': [0-9]+" | head -1 | grep -oE '[0-9]+' || echo 0; }
score() { status "$1" | grep -oE "'primary': [0-9.]+" | grep -oE '[0-9.]+$'; }
ended() { status "$1" | grep -qE '^submission [0-9a-f]+ (finished|errored|failed|cancel)'; }

wait_all() {  # names...
  local open n
  while :; do
    open=0
    for n in "$@"; do [ -n "${ids[$n]:-}" ] && ! ended "${ids[$n]}" && open=1; done
    [ $open = 0 ] && return; sleep 240
  done
}

fetch() {  # names...
  local n
  for n in "$@"; do
    [ -n "${ids[$n]:-}" ] || continue
    log "$n ${ids[$n]} $(status "${ids[$n]}" | grep -E '^submission|scores' | tr '\n' ' ')"
    tools/fetch_result.sh "${ids[$n]}" "molmobot-v7-$n" > /dev/null || log "$n fetch failed"
  done
}

target=$(date -u -d '2026-11-02 00:01:00' +%s)
while [ "$(date -u +%s)" -lt "$target" ]; do sleep 30; done

submit img-lead6 "$IMG_LEAD6"
healthy=0
for _ in $(seq 20); do  # 60 min
  sleep 180
  [ -n "${ids[img-lead6]}" ] || break
  [ "$(done_count "${ids[img-lead6]}")" -ge 10 ] && { healthy=1; break; }
  status "${ids[img-lead6]}" | grep -qE '^submission [0-9a-f]+ (errored|failed|cancel)' && break
done
log "img-lead6 healthy=$healthy"

if [ $healthy = 1 ]; then
  submit img-lead6-rerun "$IMG_LEAD6"; submit img-lead4 "$IMG_LEAD4"; submit img-h8-lead4 "$IMG_H8"
  first=(img-lead6 img-lead6-rerun img-lead4 img-h8-lead4)
else
  submit droid-lead6-rerun2 "$DROID_LEAD6"; submit droid-nohist-rerun "$DROID_NOHIST"; submit droid-lead4-rerun "$DROID_LEAD4"
  first=(img-lead6 droid-lead6-rerun2 droid-nohist-rerun droid-lead4-rerun)
fi
wait_all "${first[@]}"
fetch "${first[@]}"
push "Record 2 Nov slots 1-4 results"

best=""; best_score=0
for n in img-lead6 img-lead6-rerun img-lead4 img-h8-lead4; do
  [ -n "${ids[$n]:-}" ] || continue
  s=$(score "${ids[$n]}"); [ -n "$s" ] || continue
  python3 -c "import sys; sys.exit(0 if $s > $best_score else 1)" && { best=$n; best_score=$s; }
done
declare -A digest=([img-lead6]=$IMG_LEAD6 [img-lead6-rerun]=$IMG_LEAD6 [img-lead4]=$IMG_LEAD4 [img-h8-lead4]=$IMG_H8)
if [ -n "$best" ] && python3 -c "import sys; sys.exit(0 if $best_score >= 0.60 else 1)"; then
  last=img-final-${best#img-}; submit "$last" "${digest[$best]}"
else
  last=droid-lead6-final; submit "$last" "$DROID_LEAD6"
fi
log "slot 5: $last (best Img: ${best:-none} $best_score)"
push "Submit 2 Nov slot 5: $last"
log "done; slot 5 id ${ids[$last]:-NONE}"
