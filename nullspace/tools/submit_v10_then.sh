#!/bin/bash
# 3 Dec, on the user's go: slot 1 = v10 (adaptive lead) if its smoke test passed (flag file), else v7-sd-slim alone.
# When v10's run ends: slot 2 = v10 again if its FLUX-part episodes (molmo.lab_v5 + RoboLab pooled x105) >= 84,
# else v7-sd-slim, so the last entry is never a v10 that did not beat v7 (78.1).
# Never prints the registry password or the API key.
set -u
S=/tmp/claude-1709003110/-home-adithya-balaji-projects-adithya-website/99ef1a1d-ca27-4946-b23e-8fb854bb527b/scratchpad
R=$S/positronic
V10=sha256:a4d1674e7449beeee1d35212fc3e63cdf4fc31bf892164366e4fb8ec1acd5a6d
V7=sha256:37269b64fbe80f38fee3c89f3f5adbb38ae2e9ba493cc8ca3b511bc1766ab88a
OK_FLAG=$S/v10_smoke_ok
REPO=adibrao/nullspace-flux
PW=$HOME/.config/positronic/registry-password
ACC='application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json'
EVAL=competition.sim_stage_2_v5

check() {  # $1 digest: anonymous fetch refused, manifest resolves, compressed < 50e9
  local anon code tok comp
  anon=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$REPO:pull" | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
  code=$(curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $anon" -H "Accept: $ACC" https://registry-1.docker.io/v2/$REPO/manifests/$1)
  echo "anonymous manifest fetch $1: $code"; [ "$code" = 401 ] || { echo "ABORT: readable anonymously"; return 1; }
  tok=$(curl -s -u "adibrao:$(cat $PW)" "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$REPO:pull" | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")
  comp=$(curl -s -H "Authorization: Bearer $tok" -H "Accept: $ACC" https://registry-1.docker.io/v2/$REPO/manifests/$1 | python3 -c "import sys,json;m=json.load(sys.stdin);print(sum(l['size'] for l in m['layers']))" 2>/dev/null)
  echo "compressed: ${comp:-?} (limit 50e9); unpacked by docker 50.34e9 (limit 55e9 as the platform counts, ~+0.4e9)"
  [ -n "$comp" ] && [ "$comp" -lt 50000000000 ] || { echo "ABORT: manifest missing or too large"; return 1; }
}

submit() {  # $1 digest, $2 key -> prints id
  local sub
  sub=$(cd /tmp && positronic eval run --policy-image="docker.io/$REPO@$1" --eval=$EVAL \
        --registry-username=adibrao --registry-password-file=$PW --transaction-key=$2 2>&1 | grep -v "HTTP Request" | grep -vi password)
  echo "$(date -u +%H:%M:%S) $2: $(echo "$sub" | head -1)" >&2
  echo "$sub" | grep -oP '^submission \K[0-9a-f]+'
}

watch() {  # $1 id, $2 label -> waits, saves results
  local id=$1 out=$R/nullspace/results/$1-$2 st
  while :; do
    positronic eval status --id "\"$id\"" --json 2>/dev/null > $S/st_$id.json
    st=$(python3 -c "import json;d=json.load(open('$S/st_$id.json'));print(d['status'], ' '.join(f\"{e['eval']}={(e.get('scores') or {}).get('primary')}\" for e in d.get('evals',[])))" 2>/dev/null)
    echo "$(date -u +%H:%M) $2 $id $st"
    case "$st" in finished*|failed*|errored*|cancel*) break;; esac
    sleep 300
  done
  mkdir -p $out; cp $S/st_$id.json $out/status.json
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
  echo "saved $2 $id -> $out"
}

t=$(date -u -d "2026-12-03 00:00:30" +%s); now=$(date -u +%s); [ $t -gt $now ] && sleep $(( t - now ))
echo "$(date -u +%H:%M:%S) start"

if [ ! -f $OK_FLAG ]; then
  echo "v10 smoke not passed (no flag): slot 1 = v7-sd-slim, no slot 2"
  check $V7 || exit 1
  id=$(submit $V7 nullspace-v7-sd-slim-20261203-r1); [ -n "$id" ] || exit 1
  watch $id v7-sd-slim-r3-v5; echo "all done"; exit 0
fi

check $V10 || exit 1
id1=$(submit $V10 nullspace-v10-adaptive-20261203-r1); [ -n "$id1" ] || { echo "v10 submit failed; slot 1 -> v7-sd-slim"; check $V7 && id=$(submit $V7 nullspace-v7-sd-slim-20261203-r1) && [ -n "$id" ] && watch $id v7-sd-slim-r3-v5; exit 0; }
watch $id1 v10-adaptive-r1-v5

flux=$(python3 -c "
import json
d=json.load(open('$S/st_$id1.json'))
if d['status'] != 'finished': print(-1); raise SystemExit
s={e['eval']:(e.get('scores') or {}).get('primary') for e in d['evals']}
try:
  r=(s['robolab.stage_2']*50+s['robolab.lab_v5']*55)
  print(round(s['molmo.lab_v5']*55 + r, 1))
except Exception: print(-1)
")
echo "v10 r1 FLUX-part episodes: $flux (v7 baseline 78.1; >= 84 -> v10 again)"
if python3 -c "import sys; sys.exit(0 if float('$flux') >= 84 else 1)"; then
  D=$V10; key=nullspace-v10-adaptive-20261203-r2; label=v10-adaptive-r2-v5; echo "slot 2 = v10 again"
else
  D=$V7; key=nullspace-v7-sd-slim-20261203-r1; label=v7-sd-slim-r3-v5; echo "slot 2 = v7-sd-slim (last entry)"
fi
check $D || exit 1
id2=$(submit $D $key); [ -n "$id2" ] || exit 1
watch $id2 $label
echo "all done"
