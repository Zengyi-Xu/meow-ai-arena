import re, sys
p = sys.argv[1]
lines = open(p, encoding='utf-8').read().splitlines()
out = []
i = 0
fixed = 0
while i < len(lines):
    m = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)', lines[i])
    if not m:
        out.append(lines[i])
        i += 1
        continue
    old = new = 0
    j = i + 1
    body = []
    while j < len(lines):
        b = lines[j]
        if b.startswith(' '):
            old += 1; new += 1
        elif b.startswith('+'):
            new += 1
        elif b.startswith('-'):
            old += 1
        elif b.startswith(chr(92)):
            j += 1
            continue
        else:
            break
        body.append(b)
        j += 1
    out.append('@@ -%d,%d +%d,%d @@%s' % (int(m.group(1)), old, int(m.group(3)), new, m.group(5)))
    out.extend(body)
    fixed += 1
    i = j
open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
print('hunks fixed:', fixed)
