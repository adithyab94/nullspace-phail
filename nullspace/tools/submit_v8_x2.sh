#!/bin/bash
# v8 (molmobot_flux_lab_flow3_sd_h16) twice on competition.sim_stage_2_v5, both slots of 2 Dec, on the user's go.
# Waits until 00:00:30 UTC, re-checks the image, submits two runs, watches both and saves their results.
# Never prints the registry password or the API key.
set -u
S=/tmp/claude-1709003110/-home-adithya-balaji-projects-adithya-website/99ef1a1d-ca27-4946-b23e-8fb854bb527b/scratchpad
R=$S/positronic
D=sha256:f319fab23df7ba4a5b950bfcb209019615210cc0700aa5f9baf6c99179b5db29
REPO=adibrao/nullspace-flux
PW=$HOME/.config/positronic/registry-password
ACC='application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json'

t=$(date -u -d "tomorrow 00:00:30" +%s); sleep $(( t - $(date -u +%s) ))
echo "$(date -u +%H:%M:%S) pre-submit checks"

# 1. Anonymous fetch must be refused.
anon=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$REPO:pull" | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
code=$(curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $anon" -H "Accept: $ACC" https://registry-1.docker.io/v2/$REPO/manifests/$D)
echo "anonymous manifest fetch: $code"; [ "$code" = 401 ] || { echo "ABORT: image readable anonymously"; exit 1; }

# 2. The digest still resolves with our credential; compressed layers under 50 GB.
tok=$(curl -s -u "adibrao:$(cat $PW)" "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$REPO:pull" | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
comp=$(curl -s -H "Authorization: Bearer $tok" -H "Accept: $ACC" https://registry-1.docker.io/v2/$REPO/manifests/$D | python3 -c "import sys,json;m=json.load(sys.stdin);print(sum(l['size'] for l in m['layers']))" 2>/dev/null)
unset tok
echo "compressed layers: ${comp:-?} bytes (limit 50e9); unpacked measured 50,335,729,524 (limit 55e9 as platform counts, ~+0.4e9)"
[ -n "$comp" ] && [ "$comp" -lt 50000000000 ] || { echo "ABORT: manifest missing or too large"; exit 1; }

cd /tmp
ids=()
for n in 1 2; do
  sub=$(positronic eval run --policy-image="docker.io/$REPO@$D" --eval=competition.sim_stage_2_v5 \
        --registry-username=adibrao --registry-password-file=$PW \
        --transaction-key=nullspace-v8-h16-20261202-r$n 2>&1 | grep -v "HTTP Request" | grep -vi password)
  echo "$(date -u +%H:%M:%S) r$n: $(echo "$sub" | head -1)"
  id=$(echo "$sub" | grep -oP '^submission \K[0-9a-f]+')
  [ -n "$id" ] && ids+=("$n:$id") || echo "r$n: no submission id"
done
[ ${#ids[@]} -gt 0 ] || exit 1

declare -A done_
while :; do
  left=0
  for e in "${ids[@]}"; do
    n=${e%%:*}; id=${e#*:}; [ -n "${done_[$id]:-}" ] && continue
    positronic eval status --id "\"$id\"" --json 2>/dev/null > $S/st_$id.json
    st=$(python3 -c "import json;d=json.load(open('$S/st_$id.json'));print(d['status'], ' '.join(f\"{e['eval']}={(e.get('scores') or {}).get('primary')}\" for e in d.get('evals',[])))" 2>/dev/null)
    echo "$(date -u +%H:%M) r$n $id $st"
    case "$st" in
      finished*|failed*|errored*|cancel*)
        done_[$id]=1; out=$R/nullspace/results/$id-v8-h16-r$n-v5; mkdir -p $out; cp $S/st_$id.json $out/status.json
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
        echo "saved r$n $id";;
      *) left=1;;
    esac
  done
  [ $left = 0 ] && break
  sleep 300
done
echo "all done"
