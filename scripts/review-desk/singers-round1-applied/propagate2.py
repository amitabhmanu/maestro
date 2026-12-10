"""Build per-singer --apply files: the owner's own review-desk answers, plus the
same questions in other singers' queues, answered only when every pair of
members is settled by those answers (same entity keys or a recorded split)."""
import json, glob, collections, itertools

EX = 'C:/Users/Amitabh/projects/maestro/data/exports'
SLUGS = ['asha', 'kishore', 'geeta-dutt', 'shamshad', 'manna-dey',
         'mahendra-kapoor', 'mukesh', 'suman', 'talat', 'hemant']

def key(m):
    f = m.get('facts') or {}
    if m['type'] == 'song':
        return ('song', m['label'].strip().lower(), tuple(sorted(x.lower() for x in f.get('in', []))))
    if m['type'] == 'container':
        return ('container', m['label'].strip().lower(), tuple(sorted(f.get('year', []) + f.get('release year', []))))
    return (m['type'], m['label'].strip().lower())

qs = {}
for s in SLUGS:
    for q in json.load(open(f'{EX}/{s}/review_left.json', encoding='utf-8'))['questions']:
        qs[(s, q['id'])] = q

ans = {}
for f in sorted(glob.glob('answers_p*.txt')):
    for line in open(f):
        s, q, g = line.split()
        ans[(s, int(q))] = None if g == 'SKIP' else [[int(x) for x in grp.split(',')] for grp in g.split('|')]

# entity id -> key, and keys used by more than one entity in a question are ambiguous
ambiguous = set()
for q in qs.values():
    c = collections.Counter(key(m) for m in q['members'])
    ambiguous |= {k for k, n in c.items() if n > 1}

parent = {}
def find(k):
    parent.setdefault(k, k)
    while parent[k] != k:
        parent[k] = parent[parent[k]]; k = parent[k]
    return k
def union(a, b): parent[find(a)] = find(b)

distinct = []
for (s, qid), groups in ans.items():
    if not groups: continue
    km = {m['id']: key(m) for m in qs[(s, qid)]['members']}
    gk = [[km[i] for i in g if km[i] not in ambiguous] for g in groups]
    for g in gk:
        for a, b in zip(g, g[1:]): union(a, b)
    for g1, g2 in itertools.combinations(gk, 2):
        for a in g1:
            for b in g2: distinct.append((a, b))
dset = {frozenset((find(a), find(b))) for a, b in distinct}
conflict = [p for p in dset if len(p) == 1]
print('conflicting facts (same and split):', len(conflict))

out = {s: [] for s in SLUGS}
counts = collections.Counter()
for (s, qid), q in sorted(qs.items()):
    items = sorted({p['item'] for p in q['pairs']})
    if (s, qid) in ans and ans[(s, qid)]:
        out[s].append({'items': items, 'groups': ans[(s, qid)], 'note': 'review desk singers_round1 (Amitabh)'})
        counts[s, 'direct'] += 1; continue
    ks = [key(m) for m in q['members']]
    if any(k in ambiguous for k in ks) or not all(k in parent for k in ks):
        counts[s, 'open'] += 1; continue
    roots = [find(k) for k in ks]
    ok = True
    for a, b in itertools.combinations(set(roots), 2):
        if frozenset((a, b)) not in dset: ok = False; break
    if not ok or any(len(frozenset((r,))) == 1 and frozenset((r,)) in dset for r in roots):
        counts[s, 'open'] += 1; continue
    groups = collections.defaultdict(list)
    for m, r in zip(q['members'], roots): groups[r].append(m['id'])
    out[s].append({'items': items, 'groups': list(groups.values()),
                   'note': 'review desk singers_round1 (carried over: same question answered for another singer)'})
    counts[s, 'carried'] += 1

for s in SLUGS:
    old=set(tuple(a['items']) for a in json.load(open(f'mine/{s}.json',encoding='utf-8'))['answers']); new=[a for a in out[s] if tuple(a['items']) not in old]; json.dump({'answers': new}, open(f'mine2/{s}.json', 'w', encoding='utf-8'))
    print(s, 'NEW', len(new), 'direct', counts[s, 'direct'], 'carried', counts[s, 'carried'], 'open', counts[s, 'open'])
