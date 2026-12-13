import json, sys, datetime

path = sys.argv[1]
cutoff_ms = None
for arg in sys.argv[2:]:
    if arg.startswith('--cutoff='):
        cutoff_ms = int(arg.split('=', 1)[1])

pre = post = None
models = {}
rows = []
with open(path, encoding='utf-8', errors='replace') as f:
    for line in f:
        if '"usage.record"' not in line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        u = d.get('usage') or {}
        t = d.get('time') or 0
        m = d.get('model') or '?'
        tot = (u.get('inputOther') or 0) + (u.get('output') or 0) + (u.get('inputCacheRead') or 0) + (u.get('inputCacheCreation') or 0)
        rows.append((t, m, u.get('inputOther') or 0, u.get('output') or 0, u.get('inputCacheRead') or 0, u.get('inputCacheCreation') or 0, tot))

rows.sort()
if rows:
    print('session span (local):', datetime.datetime.fromtimestamp(rows[0][0]/1000).strftime('%m-%d %H:%M'), '->', datetime.datetime.fromtimestamp(rows[-1][0]/1000).strftime('%m-%d %H:%M'))
    print('total records:', len(rows))

if cutoff_ms:
    pre = [r for r in rows if r[0] < cutoff_ms]
    post = [r for r in rows if r[0] >= cutoff_ms]
    for label, seg in (('PRE-K2.8', pre), ('K2.8+', post)):
        if not seg:
            continue
        s = [sum(r[i] for r in seg) for i in (2, 3, 4, 5, 6)]
        bym = {}
        for r in seg:
            bym.setdefault(r[1], [0, 0])
            bym[r[1]][0] += r[6]
            bym[r[1]][1] += 1
        print(f'{label}: n={len(seg)} inOther={s[0]/1e6:.1f}M out={s[1]/1e6:.2f}M cacheR={s[2]/1e6:.0f}M cacheC={s[3]/1e6:.1f}M total={s[4]/1e6:.0f}M')
        for m, (tot, n) in sorted(bym.items(), key=lambda kv: -kv[1][0]):
            print(f'   {m}: {tot/1e6:.0f}M ({n} turns)')
else:
    bym = {}
    for r in rows:
        bym.setdefault(r[1], [0, 0])
        bym[r[1]][0] += r[6]
        bym[r[1]][1] += 1
    for m, (tot, n) in sorted(bym.items(), key=lambda kv: -kv[1][0]):
        print(f'{m}: {tot/1e6:.0f}M ({n} turns)')
