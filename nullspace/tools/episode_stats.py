import json,glob,sys,statistics as st,collections
def fam(t):
    t=t.lower(); return 'next-to' if ' next to ' in t else 'pnp' if ' and place ' in t else 'open' if t.startswith('open') else 'close' if t.startswith('close') else 'pick'
for run in sys.argv[1:]:
    rows=[]
    for f in glob.glob(f'{run}/**/static.json',recursive=True):
        d=json.load(open(f)); g=lambda k:d.get(k)
        hz=g('molmo.task_horizon'); em=g('inference.policy.eval.schedule.emitted'); sc=g('inference.policy.eval.schedule.scheduled')
        rows.append(dict(fam=fam(g('eval.task')),ok=bool(g('eval.success')),hz=hz,em=em,sc=sc,sides=tuple(g('molmo.exterior_sides') or ()),
                         dur=g('eval.timeout')))
    ok=[r for r in rows if r['ok']]; bad=[r for r in rows if not r['ok']]
    print(f'== {run}: {len(rows)} episodes, {len(ok)} ok')
    fails=[r for r in bad if r['em']]
    act=[r['em']/15/r['hz'] for r in fails]
    print(f'  failed episodes: share of horizon the arm had commands: median {st.median(act):.2f}')
    calls=[r['sc']/8 for r in fails]
    idle=[(r['hz']-r['em']/15)/max(1,r['sc']/8) for r in fails]
    print(f'  failed: calls/episode median {st.median(calls):.0f}; implied seconds per call (idle/calls) median {st.median(idle):.2f}, p90 {sorted(idle)[int(.9*len(idle))]:.2f}')
    print('  sides:',collections.Counter(r['sides'] for r in rows))
    by=collections.defaultdict(lambda:[0,0])
    for r in rows: by[(r['sides'])][0]+=r['ok']; by[r['sides']][1]+=1
    print('  success by side order:',{k:f'{a}/{n}' for k,(a,n) in by.items()})
