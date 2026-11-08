#!/usr/bin/env bash
# The 9 Nov plan, run unattended: test a lower initial flow noise on the five slots of the day.
#   00:02 UTC  wave 1: noise 0.5 twice, noise 0 once.
#   When wave 1 ends, wave 2:
#     - the better variant reached 0.635: that variant twice;
#     - no variant reached 0.635: noise 0.75 once, base image once;
#     - no run of wave 1 scored: base image twice.
# Each submission goes to results/20261109-submissions.txt. The script exits when wave 2 ends.
set -u
cd "$(dirname "$0")/.."
R=docker.io/adibrao/nullspace-policy@sha256
NOISE0=eda139c2cbd8740be38d22877c5f4c260dab6be15f90b662433f981e2c074737
NOISE05=9ab3a24c150539725d4d525d89a14e59e1e3325c89a4943bccbb04cd7f603d32
NOISE075=ce238d8c3689b21372814f4da6527806fd54cf7c97a31d4b448ac1916e563f2e
BASE=29598e0899d039e8f7127bf3a78264510b9f9c8b653f68cce1a2b892f7b1d998
P=$HOME/.local/bin/positronic
LIST=results/20261109-submissions.txt

log() { echo "$(date -u +%H:%M) $*"; }

submit() { # name digest; prints the submission id
  local out id try
  for try in $(seq 1 30); do # A retry with the same transaction key does not make a second submission.
    out=$("$P" eval run --policy-image="${R}:$2" --transaction-key="nullspace-$1-20261109" 2>&1)
    id=$(grep -oE 'submission [0-9a-f]{15,16}' <<<"$out" | head -1 | cut -d' ' -f2)
    [ -n "$id" ] && break
    log "$1 attempt $try failed: $(grep -v http <<<"$out" | tail -2 | tr '\n' ' ')" >&2
    sleep 60
  done
  echo "$1 ${id:-NONE} $2" >> "$LIST"
  log "$1 submitted ${id:-NONE}" >&2
  echo "${id:-}"
}

state() { # id; prints "<status> <score>"
  "$P" eval status --id "$1" --json 2>/dev/null | python3 -I -c "
import json,sys
d=json.load(sys.stdin);print(d['status'],(d.get('scores') or {}).get('primary'))" 2>/dev/null
}

wait_end() { # id...; gives up after 6 hours, so that a stuck run does not lose the next wave
  local i s open start=$SECONDS
  while [ $((SECONDS - start)) -lt 21600 ]; do
    open=0
    for i in "$@"; do
      s=$(state "$i")
      case "$s" in finished*|failed*|error*|cancel*|rejected*) ;; *) open=1;; esac
    done
    [ "$open" = 0 ] && return
    sleep 180
  done
}

score() { # id; prints the score, or nothing if the run did not finish with one
  local s="" try
  [ -n "$1" ] || return 0
  for try in $(seq 1 30); do
    s=$(state "$1")
    [ -n "$s" ] && break
    sleep 60
  done
  case "$s" in finished*) s=${s#finished }; [ "$s" != None ] && echo "$s";; esac
}

until [ "$(date -u +%Y%m%d%H%M)" -ge 202611090002 ]; do sleep 30; done

A=$(submit noise0_5-r1 "$NOISE05")
B=$(submit noise0_5-r2 "$NOISE05")
C=$(submit noise0-r1 "$NOISE0")
wait_end $A $B $C

decision=$(python3 -I -c "
import sys
half=[float(x) for x in sys.argv[1:3] if x]
zero=float(sys.argv[3]) if sys.argv[3] else None
h=sum(half)/len(half) if half else None
if h is None and zero is None: print('none')
elif zero is None or (h is not None and h>=zero): print('half' if h>=0.635 else 'low')
else: print('zero' if zero>=0.635 else 'low')
" "$(score "$A")" "$(score "$B")" "$(score "$C")")
log "wave 1 scores: $(score "$A") $(score "$B") $(score "$C"); decision: $decision"

case "$decision" in
  half) D=$(submit noise0_5-r3 "$NOISE05"); E=$(submit noise0_5-r4 "$NOISE05");;
  zero) D=$(submit noise0-r2 "$NOISE0"); E=$(submit noise0-r3 "$NOISE0");;
  low) D=$(submit noise0_75-r1 "$NOISE075"); E=$(submit v8-lead6-fps17_5-r13 "$BASE");;
  *) D=$(submit v8-lead6-fps17_5-r13 "$BASE"); E=$(submit v8-lead6-fps17_5-r14 "$BASE");;
esac
wait_end $D $E
log "wave 2 scores: $(score "$D") $(score "$E")"
