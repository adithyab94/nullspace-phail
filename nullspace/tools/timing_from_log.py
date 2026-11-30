import re, sys, collections
d = sys.argv[1]
Q = re.compile(r"^(\d\d):(\d\d):(\d\d)\.\d+ .*Session (\w+): lane '(\w+)', (\d+) calls, queued mean (\d+) ms max (\d+) ms, model mean (\d+) ms max (\d+) ms")
F = re.compile(r"^(\d\d):(\d\d):(\d\d)\.\d+ .*Session (\w+): FLUX (\d+) calls, round trip mean (\d+) ms max (\d+) ms, backend mean (\d+) ms max (\d+) ms")
for name, parts in [('all parts', ['molmo.stage_2', 'molmo.lab_v5', 'robolab.stage_2', 'robolab.lab_v5'])] + [(p, [p]) for p in ['molmo.stage_2', 'molmo.lab_v5', 'robolab.stage_2', 'robolab.lab_v5']]:
    lines = set()
    for p in parts:
        lines |= set(open(f'{d}/{p}/policy.log', errors='replace').read().splitlines())
    lines = sorted(lines)
    first = next((l[:8] for l in lines if re.match(r'\d\d:\d\d:\d\d', l)), '?')
    last = [l[:8] for l in lines if re.match(r'\d\d:\d\d:\d\d', l)][-1]
    lanes = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    permin = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0]))
    for l in lines:
        m = Q.match(l)
        if m:
            h, mi, s, sid, lane, n, qm, qx, mm, mx = m.groups(); n = int(n)
            a = lanes[lane]; a[0] += 1; a[1] += n; a[2] += n * int(qm); a[3] = max(a[3], int(qx)); a[4] += n * int(mm); a[5] = max(a[5], int(mx))
            b = permin[f'{h}:{int(mi)//5*5:02d}'][lane]; b[0] += n; b[1] += n * int(qm); b[2] += n * int(mm)
        m = F.match(l)
        if m:
            *_, n, rm, rx, bm, bx = m.groups(); n = int(n)
            a = lanes['FLUX backend']; a[0] += 1; a[1] += n; a[4] += n * int(bm); a[5] = max(a[5], int(bx)); a[2] += n * (int(rm) - int(bm))
    print(f'== {name}: log {first}..{last}')
    for k, (s, n, q, qx, m, mx) in lanes.items():
        print(f'  {k:13s} sessions {s:3d} calls {n:5d} queued mean {q/n:5.0f} max {qx:5d} | model mean {m/n:5.0f} max {mx:5d}')
    print('  per 5 min: lane calls queued/model')
    for t in sorted(permin):
        print('   ', t, '  '.join(f'{ln}: {c} {q/c:.0f}/{m/c:.0f}' for ln, (c, q, m) in sorted(permin[t].items())))
