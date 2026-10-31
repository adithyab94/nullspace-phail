"""Per-family success counts from result.json files. Usage: python families.py <result dir>..."""
import json
import re
import sys
from collections import Counter


def family(task: str) -> str:
    t = task.lower()
    if t.startswith('open'):
        return 'open'
    if t.startswith('close'):
        return 'close'
    if 'next to' in t:
        return 'next-to'
    if ' place it ' in t or 'put' in t:
        return 'pnp'
    return 'pick'


for path in sys.argv[1:]:
    scores = json.load(open(f'{path}/result.json'))['scores']
    ok, n = Counter(), Counter()
    for task, s in scores['per_task'].items():
        f = family(task)
        ok[f] += s['successes']
        n[f] += s['trials']
    cells = '  '.join(f'{f} {ok[f]}/{n[f]}' for f in ['pick', 'pnp', 'next-to', 'open', 'close'])
    print(f"{re.sub(r'^.*/', '', path):45s} {sum(ok.values())}/{sum(n.values())}  {cells}")
