#!/usr/bin/env bash
# Submit molmobot-flux-v4 to the v5 set after 00:10 UTC 28 Nov (user's go, 27 Nov), then watch it.
S=/tmp/claude-1709003110/-home-adithya-balaji-projects-adithya-website/99ef1a1d-ca27-4946-b23e-8fb854bb527b/scratchpad
R=$S/positronic
IMG="docker.io/adibrao/nullspace-flux@sha256:487ff02a97c342417b30fde94933db07c74b166159c5392d80601d052bd0ac81"
target=$(date -u -d '2026-11-28 00:10:00' +%s)
now=$(date -u +%s); [ $now -lt $target ] && sleep $((target-now))
cd /tmp
id=""
for try in 1 2 3 4 5 6 7 8; do
  out=$(positronic eval run --policy-image="$IMG" --eval=competition.sim_stage_2_v5 \
    --registry-username=adibrao --registry-password-file=$HOME/.config/positronic/registry-password \
    --transaction-key=nullspace-router-v4-sim_stage_2_v5-20261128 2>&1 | grep -v "HTTP Request" | grep -vi password)
  echo "$(date -u +%H:%M) try $try: $(echo "$out" | grep -E '^submission|rror|refused|limit' | head -2)"
  id=$(echo "$out" | grep -oE '^submission [0-9a-f]+' | awk '{print $2}')
  [ -n "$id" ] && break
  sleep 1800
done
[ -z "$id" ] && { echo "SUBMIT FAILED"; exit 1; }
echo "SUBMITTED $id"
for i in $(seq 1 600); do
  st=$(positronic eval status --id "\"$id\"" --json 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);print(d.get('status'), ' | '.join(f\"{e['eval']} {e['status']} {e['episodes']['done']}/{e['episodes']['total']} {e['scores'].get('primary')}\" for e in d.get('evals',[])))" 2>/dev/null)
  echo "$(date -u +%H:%M) $st"
  case "$st" in finished*|failed*|cancelled*|error*|timeout*) break;; esac
  sleep 300
done
O=$R/nullspace/results/$id-router-v4-v5; mkdir -p $O
positronic eval status --id "\"$id\"" --json > $O/status.json 2>/dev/null
cd $R && PYTHONPATH=$R:$R/client:$R/wire timeout 900 ~/.local/share/uv/tools/positronic/bin/python nullspace/tools/artifacts.py "$id" 'static\.json$|policy' $O/episodes 2>&1 | tail -1
echo DONE
