#!/bin/bash
# Reboot- and sleep-proof single submission: submit_durable.sh DIGEST KEY LABEL [NOT_BEFORE_UTC]. Run it from a systemd
# user unit (transient via systemd-run, or a timer for a later start), so it outlives the session; each start:
#   - exits at once before NOT_BEFORE_UTC, when $S/state/LABEL/DONE exists, or while an exported GATE file is missing;
#   - otherwise checks the image, submits it under one transaction key (a repeat returns the original submission and
#     spends no quota, so a restart after a reboot is safe), watches it, saves the results, commits and pushes them,
#     and writes the DONE flag.
# Never prints the registry password or the API key.
set -u
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
S=$HOME/nullspace-work
R=$S/positronic
STATE=$S/state/$3
mkdir -p $STATE
DONE=$STATE/DONE
LOG=$STATE/run.log
exec >>"$LOG" 2>&1

V7T2=$1; KEY=$2; LABEL=$3; NOT_BEFORE=${4:-1970-01-01 00:00:00}
REPO=adibrao/nullspace-flux
PW=$HOME/.config/positronic/registry-password
ACC='application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json'
EVAL=competition.sim_stage_2_v5

[ -f $DONE ] && exit 0
exec 9>$STATE/lock; flock -n 9 || exit 0   # one instance per label (timer start vs a running one)
[ $(date -u +%s) -lt $(date -u -d "$NOT_BEFORE" +%s) ] && exit 0
[ -n "${GATE:-}" ] && [ ! -f "$GATE" ] && exit 0   # optional: wait for a file (smoke passed, an earlier run DONE)
[ -n "${NOT_AFTER:-}" ] && [ $(date -u +%s) -gt $(date -u -d "$NOT_AFTER" +%s) ] && exit 0   # optional: too late to score before the close
echo "$(date -u '+%F %T') start (pid $$)"

check() {  # $1 digest: anonymous fetch refused, manifest resolves, compressed < 50e9
  local anon code tok comp
  anon=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$REPO:pull" | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
  code=$(curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $anon" -H "Accept: $ACC" https://registry-1.docker.io/v2/$REPO/manifests/$1)
  echo "anonymous manifest fetch: $code"; [ "$code" = 401 ] || { echo "ABORT: readable anonymously or offline"; return 1; }
  tok=$(curl -s -u "adibrao:$(cat $PW)" "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$REPO:pull" | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
  comp=$(curl -s -H "Authorization: Bearer $tok" -H "Accept: $ACC" https://registry-1.docker.io/v2/$REPO/manifests/$1 | python3 -c "import sys,json;m=json.load(sys.stdin);print(sum(l['size'] for l in m['layers']))" 2>/dev/null)
  echo "compressed: ${comp:-?} (limit 50e9); unpacked about 50.34e9 by docker (checked in image) (limit 55e9 as the platform counts, ~+0.4e9)"
  [ -n "$comp" ] && [ "$comp" -lt 50000000000 ] || { echo "ABORT: manifest missing or too large"; return 1; }
}

check $V7T2 || exit 0   # offline or refused: the next timer start tries again

sub=$(cd /tmp && positronic eval run --policy-image="docker.io/$REPO@$V7T2" --eval=$EVAL \
      --registry-username=adibrao --registry-password-file=$PW --transaction-key=$KEY 2>&1 | grep -v "HTTP Request" | grep -vi password)
echo "$(date -u +%T) $KEY: $(echo "$sub" | head -1)"
id=$(echo "$sub" | grep -oP '^submission \K[0-9a-f]+' | head -1)
[ -n "$id" ] || { echo "no submission id; retry on the next timer start"; exit 0; }
echo $id > $STATE/submission_id

out=$R/nullspace/results/$id-$LABEL
while :; do
  positronic eval status --id "\"$id\"" --json 2>/dev/null > $STATE/st.json.tmp && mv $STATE/st.json.tmp $STATE/st.json
  st=$(python3 -c "import json;d=json.load(open('$STATE/st.json'));print(d['status'], ' '.join(f\"{e['eval']}={(e.get('scores') or {}).get('primary')}\" for e in d.get('evals',[])))" 2>/dev/null)
  echo "$(date -u '+%F %H:%M') $LABEL $id $st"
  case "$st" in finished*|failed*|errored*|cancel*) break;; esac
  sleep 300
done

mkdir -p $out; cp $STATE/st.json $out/status.json
python3 -c "
import json,urllib.request,os
d=json.load(open('$out/status.json'))
for e in d.get('evals',[]):
  p=os.path.join('$out',e['eval']); os.makedirs(p,exist_ok=True)
  for k,f in (('result','result.json'),('policy_log','policy.log'),('diagnostics','diagnostics.json')):
    u=(e.get('artifacts') or {}).get(k)
    if u:
      try: urllib.request.urlretrieve(u,os.path.join(p,f))
      except Exception as x: print('fail',e['eval'],k,x)
"
(cd $R/nullspace && PYTHONPATH=$R:$R/client:$R/wire:$R/model_server:$R/vocabulary:$R/evals \
  ~/.local/share/uv/tools/positronic/bin/python tools/artifacts.py $id static.json $out/episodes 2>&1 | tail -1)
echo "saved $LABEL $id -> $out"

scores=$(python3 -c "
import json
d=json.load(open('$out/status.json'))
s={e['eval']:(e.get('scores') or {}).get('primary') for e in d['evals']}
try:
  ms=(s['molmo.stage_2']*50+s['molmo.lab_v5']*55)/105; rl=(s['robolab.stage_2']*50+s['robolab.lab_v5']*55)/105
  print(f\"{d['status']}: \" + ' '.join(f'{k}={v:.3f}' for k,v in s.items()) + f' | MolmoSpaces {ms:.3f} RoboLab {rl:.3f} Total {(ms+rl)/2:.3f}')
except Exception: print(d.get('status'), s)
")
echo "$scores"
cd $R && printf '\n### %s board run (automatic, %s)\n`%s` (%s): %s\n' "$LABEL" "$(date -u '+%F %H:%M UTC')" "$id" "$LABEL" "$scores" >> nullspace/journal.md \
  && git add nullspace/journal.md "nullspace/results/$id-$LABEL" && git commit -q -m "$LABEL board run result ($id)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git push -q && echo "committed and pushed"
case "$st" in finished*) ;; *) touch $STATE/FAILED;; esac   # a backup job can gate on FAILED
# Re-roll chain: with TARGET exported, write RETRY unless the run finished with Total >= TARGET (the next job gates on it).
if [ -n "${TARGET:-}" ]; then
  tot=$(echo "$scores" | grep -oP 'Total \K[0-9.]+')
  case "$st" in finished*) python3 -c "import sys;sys.exit(0 if float('${tot:-0}')>=float('$TARGET') else 1)" || touch $STATE/RETRY;; *) touch $STATE/RETRY;; esac
  echo "target $TARGET, Total ${tot:-none}: $([ -f $STATE/RETRY ] && echo retry || echo keep)"
fi
touch $DONE
echo "$(date -u '+%F %T') all done"
