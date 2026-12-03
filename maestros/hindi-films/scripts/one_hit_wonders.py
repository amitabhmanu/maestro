"""Bollywood one-hit wonders from the Binaca Geetmala yearly lists (1953-1983) and the Hindi film register.

Draft analysis (Amitabh, 29-30 Nov 2026). A person (singer, composer or lyricist, roles counted together) is a
one-hit wonder when every song of theirs that made a Binaca yearly list comes from one film (one film = one hit),
they have at least 10 songs in the register, at least 60% of their songs fall in 1950-1986, no more than 40% of their
songs or film credits come after 1985 (spelling variants included), and they are not part of a team with other hits.
Shared and single-word credits are flagged for checking. Ranked by best chart position.

Usage: python one_hit_wonders.py --register DIR (films.csv, songs.csv from `maestro-films report`)
       --cache DIR (Binaca pages are fetched once from hindigeetmala.net at 0.5 rps, robots.txt allows) --out FILE.csv
"""
import argparse, collections, csv, difflib, os, re, time, unicodedata, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--register", required=True)
ap.add_argument("--cache", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--extra-hits", action="append", default=[],
                help="JSON rows of other hit lists (e.g. Songs of Yore memorable songs, parse_soy.py); rank null = listed, unranked")
ap.add_argument("--window-start", type=int, default=1950, help="first year the hit lists can see (1937 with Songs of Yore 1939-51)")
ap.add_argument("--lexicon", default=str(Path(__file__).resolve().parents[1] / "lexicon"))
A = ap.parse_args()
os.makedirs(A.cache, exist_ok=True)

# --- Binaca yearly lists
from maestro.extractors.hindigeetmala_binaca import parse
D=A.cache
def get(y,p):
    f=f'{D}/{y}_{p}.html'
    if os.path.exists(f): return open(f).read()
    u=f'https://www.hindigeetmala.net/geetmala/binaca_geetmala_{y}.php'+('' if p==1 else f'?page={p}')
    time.sleep(2)
    t=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'maestro-canon-research/0.1'}),timeout=60).read().decode('utf-8','replace')
    open(f,'w').write(t); return t
rows=[]
for y in range(1953,1984):
    d=parse(get(y,1)); songs=d['songs']
    for p in d['pages']:
        if p>1: songs+=parse(get(y,p))['songs']
    for s in songs: s['chart_year']=y
    rows+=songs; pass
bc=rows
UNRANKED = 99  # listed by an expert year review, not ranked
for extra in A.extra_hits:
    import json
    for r in json.load(open(extra, encoding="utf-8")):
        if not r.get("film"):
            continue  # non-film songs have no register entry
        r["rank"] = r.get("rank") or UNRANKED
        bc.append(r)

# --- register songs and title matching
def fold(s):
    s=unicodedata.normalize('NFKD',s or '').encode('ascii','ignore').decode().lower()
    s=re.sub(r'[^a-z ]',' ',s)
    for a,b in [('aa','a'),('ee','i'),('oo','u'),('w','v'),('z','j'),('q','k'),('ph','f'),('kh','k'),('gh','g'),('th','t'),('dh','d'),('bh','b'),('sh','s'),('ch','c'),('y','i'),('ai','e'),('au','o'),]:
        s=s.replace(a,b)
    s=re.sub(r'h','',s); s=re.sub(r'n\b','',s)
    s=re.sub(r'(.)\1+',r'\1',s)
    return ' '.join(s.split())
def skel(s): return re.sub(r'[aeiou ]','',fold(s))
songs=list(csv.DictReader(open(os.path.join(A.register,'songs.csv'),encoding='utf-8-sig')))
byfilm=collections.defaultdict(list)
for i,r in enumerate(songs):
    r['idx']=i; r['t']=re.sub(r'^\d+\s+','',r['title'])
    byfilm[skel(r['film'])].append(r)

out=[];miss=[]
for b in bc:
    fk=skel(b['film'] or '')
    cands=byfilm.get(fk,[])
    if b['film_year']: 
        c2=[r for r in cands if r['year'] and abs(int(r['year'])-b['film_year'])<=1]
        cands=c2 or cands
    if not cands:
        # fuzzy film
        keys=difflib.get_close_matches(fk,list(byfilm),n=8,cutoff=0.75)
        for k in keys:
            cands+= [r for r in byfilm[k] if not b['film_year'] or (r['year'] and abs(int(r['year'])-b['film_year'])<=1)]
    bt=skel(b['title'])[:25]
    best=None;bs=0
    for r in cands:
        rt=skel(r['t'])
        s=difflib.SequenceMatcher(None,bt,rt[:len(bt)]).ratio()
        bw=[skel(w) for w in fold(b['title']).split()][:6]; rw=[skel(w) for w in fold(r['t']).split()]
        bw=[w for w in bw if w]; 
        if len(bw)>=3:
            hit=sum(1 for w in bw if any(w==x or (len(w)>2 and difflib.SequenceMatcher(None,w,x).ratio()>=0.8) for x in rw))
            s=max(s,0.95*hit/len(bw))
        if len(bt)<8: s=min(s,difflib.SequenceMatcher(None,bt,rt[:len(bt)+3]).ratio()+0.05)
        if s>bs: bs,best=s,r
    b['score']=round(bs,2)
    if best and bs>=0.7:
        b['reg']=best['idx']; out.append(b)
    else:
        b['reg']=None; miss.append(b)

# --- careers and hits per person
LEX=A.lexicon+'/'
alias={}
for l in open(LEX+'people.tsv',encoding='utf-8'):
    if l.startswith('#') or '\t' not in l: continue
    a,b=l.rstrip('\n').split('\t')[:2]; alias[fold(a)]=b
notp={fold(l.split('\t')[0]) for l in open(LEX+'not_people.tsv',encoding='utf-8') if not l.startswith('#') and '\t' in l}
notp|={fold(x) for x in ['Others','Chorus','Various','Unknown','Instrumental','Traditional']}
def split(s): return [x.strip() for x in re.split(r';|\+|,| & ',s or '') if x.strip() and fold(x) not in notp and fold(x)]
ROLES={'singer':'singers','composer':'music_directors','lyricist':'lyricists'}
# canonical key: alias then fold
def key(n): 
    n=alias.get(fold(n),n); return skel(n)
# career per person/role
career=collections.defaultdict(lambda: {'songs':0,'years':collections.Counter(),'names':collections.Counter(),'films':set()})
for r in songs:
    if r['reuse']: continue
    if not r['year']: continue
    for role,col in ROLES.items():
        for n in split(r[col]):
            c=career[(role,key(n))]; c['songs']+=1; c['years'][int(r['year'])]+=1; c['names'][n]+=1; c['films'].add(r['film_id'])
# map hgm names -> register keys via co-occurrence on matched songs
co=collections.defaultdict(collections.Counter)
hgm_cols={'singer':'singers','composer':'composers'}
for b in bc:
    if b['reg'] is None: continue
    r=songs[b['reg']]
    for role,hc in hgm_cols.items():
        regs=[key(n) for n in split(r[ROLES[role]])]
        for h in b[hc]:
            for k in regs: co[(role,fold(h))][k]+=1
def hmap(role,h):
    k0=key(h)
    if (role,k0) in career and career[(role,k0)]['songs']>0 and k0 in co.get((role,fold(h)),{}): return k0
    c=co.get((role,fold(h)))
    if c:
        # pick best co-occurring that also looks similar or dominates
        best=max(c,key=lambda k:(c[k]+difflib.SequenceMatcher(None,k0,k).ratio(),))
        if difflib.SequenceMatcher(None,k0,best).ratio()>=0.5 or c[best]>=2: return best
    if (role,k0) in career: return k0
    cl=difflib.get_close_matches(k0,[k for (ro,k) in career if ro==role],n=1,cutoff=0.85)
    return cl[0] if cl else k0
# hits: distinct songs per person
hits=collections.defaultdict(dict)   # (role,key) -> songid -> info
for b in bc:
    sid = ('reg',b['reg']) if b['reg'] is not None else ('hgm',skel(b['film'] or ''),skel(b['title'])[:15])
    r=songs[b['reg']] if b['reg'] is not None else None
    people=[]
    for role in ROLES:
        if r is not None and split(r[ROLES[role]]):
            people+= [(role,key(n)) for n in split(r[ROLES[role]])]
        elif role in hgm_cols:
            people+= [(role,hmap(role,h)) for h in b[hgm_cols[role]] if fold(h) not in notp]
    # if register lacks a role, add hgm's
    for role,hc in hgm_cols.items():
        if r is not None and not split(r[ROLES[role]]):
            people+= [(role,hmap(role,h)) for h in b[hc] if fold(h) not in notp]
    for p in set(people):
        h=hits[p].setdefault(sid,{'title':b['title'],'film':b['film'],'film_year':b['film_year'],'charts':[],'singers':b['singers'],'composers':b['composers'],
            'lyricists':split(r['lyricists']) if r is not None else []})
        h['charts'].append((b['chart_year'],b['rank']))
    # names for hgm-only people
    for role,hc in hgm_cols.items():
        for h in b[hc]:
            k=hmap(role,h); career[(role,k)]['names'][h]+=0

# --- one film = one hit, name variants, exclusions
# --- merge short variant names into full names (per role)
disp={p:(c['names'].most_common(1)[0][0] if c['names'] else p[1]) for p,c in career.items()}
remap={}
for role in ROLES:
    keys=[p for p in career if p[0]==role]
    for p in keys:
        toks=fold(disp[p]).split()
        if len(toks)!=1 or len(toks[0])<4: continue
        cands=[q for q in keys if q!=p and len(fold(disp[q]).split())>1 and toks[0] in fold(disp[q]).split() and career[q]['songs']>=3*career[p]['songs']]
        if len(cands)==1: remap[p]=cands[0]
        elif len(cands)>1: remap[p]=('ambiguous',)+p
def R(p): return remap.get(p,p)
# rebuild per-person (across roles) hits & career
person=collections.defaultdict(lambda:{'roles':collections.Counter(),'hits':{},'years':collections.Counter(),'names':collections.Counter(),'ambiguous':False})
for p,c in career.items():
    q=R(p); 
    if q[0]=='ambiguous': person[q[2]]['ambiguous']=True; continue
    x=person[q[1]]; x['roles'][q[0]]+=c['songs']; x['years'].update(c['years']); x['names'].update(c['names'])
for p,hs in hits.items():
    q=R(p)
    if q[0]=='ambiguous': person[q[2]]['ambiguous']=True; continue
    x=person[q[1]]
    for sid,h in hs.items():
        e=x['hits'].setdefault(sid,dict(h,as_=set())); e['as_'].add(q[0])
# duo membership: a person whose name is part of a composer duo with hits
duo=[(k,set(fold(n).split())) for k,x in person.items() if len({skel(h['film'] or '') for h in x['hits'].values()})>=2 for n in x['names']]
def strength(h): return sum(max(1,41-rk) for _,rk in h['charts'])
out=[]
for k,x in person.items():
    if len({skel(h['film'] or '') for h in x['hits'].values()})!=1 or x['ambiguous']: continue
    tot=sum(x['years'].values()); inwin=sum(v for y,v in x['years'].items() if A.window_start<=y<=1986)
    name=x['names'].most_common(1)[0][0] if x['names'] else k
    toks=set(fold(name).split())
    induo=[d for d,t in duo if d!=k and len(toks)>=1 and toks<=t and len(t)>len(toks)]
    hl=sorted(x['hits'].values(),key=lambda h:min(r for _,r in h['charts'])); h=dict(hl[0]); h['charts']=[c for hh in hl for c in hh['charts']]; h['title']=' / '.join(hh['title'] for hh in hl)
    peak=min(rk for _,rk in h['charts'])
    out.append({'name':name,'roles':dict(x['roles']),'hit_as':sorted(h['as_']),'career_songs':tot,'in_window':round(inwin/tot,2) if tot else None,
        'first':min(x['years']) if x['years'] else None,'last':max(x['years']) if x['years'] else None,
        'song':h['title'],'film':h['film'],'film_year':h['film_year'],'charts':sorted(h['charts']),'peak':peak,'strength':strength(h),
        'singers':h['singers'],'composers':h['composers'],'lyricists':h['lyricists'],'in_hit_duo':bool(induo),'single_name':len(toks)==1})
# classify
for o in out:
    if o['in_hit_duo'] : o['class']='excluded: part of a hit-making team'
    elif o['career_songs'] and o['in_window'] is not None and o['in_window']<0.6: o['class']='excluded: career mostly outside the chart years'
    elif o['career_songs']<10: o['class']='one-off (under 10 songs)'
    elif o['single_name']: o['class']='check name (single-word credit)'
    else: o['class']='one-hit wonder'
out.sort(key=lambda o:(o['class']!='one-hit wonder',o['class'],o['peak'],-o['strength'],-o['career_songs']))
# --- extra flags
allkeys=collections.defaultdict(list)
for k,x in person.items(): allkeys[k[:3]].append(k)
for o in out:
    k=skel(o['name']); x=person.get(k) or {}
    late=sum(v for y,v in person[k]['years'].items() if y>=1986) if k in person else 0
    alt=[]
    for q in person:
        qn=person[q]['names'].most_common(1)[0][0] if person[q]['names'] else q
        if q!=k and len(q)>5 and fold(qn).split()[:1]==fold(o['name']).split()[:1] and difflib.SequenceMatcher(None,k,q).ratio()>=0.85:
            l2=sum(v for y,v in person[q]['years'].items() if y>=1986)
            if l2: late+=l2; alt.append(person[q]['names'].most_common(1)[0][0])
    o['songs_after_1985']=late; o['other_spellings']=alt
    tot=o['career_songs']+sum(0 for _ in alt)
    roles=o['hit_as']
    shared=[r for r in roles if r!='singer' and len({'composer':o['composers'],'lyricist':o['lyricists']}.get(r,[]))>1]
    o['shared_credit']=bool(shared)
    if o['class']=='one-hit wonder':
        if late > 0.4*(o['career_songs']+late): o['class']='excluded: career continued past the chart years'
        elif o['shared_credit']: o['class']='check credit (shared with another name)'
out.sort(key=lambda o:(o['class']!='one-hit wonder',o['class'],o['peak'],-o['strength'],-o['career_songs']))


# --- film credits after the chart years
def fk(n): return skel(fold(n).replace('x','ks'))
films=list(csv.DictReader(open(os.path.join(A.register,'films.csv'),encoding='utf-8-sig')))
fc=collections.defaultdict(lambda:[0,0])
for f in films:
    if not f['year']: continue
    late=int(f['year'])>=1986
    for col in ('music_directors','lyricists','singers'):
        for n in re.split(r';|\+|,| & ',f[col] or ''):
            if n.strip(): fc[fk(n)][late]+=1
for o in out:
    if o['class']=='one-hit wonder':
        e,l=fc.get(fk(o['name']),[0,0]); o['films_before_1986'],o['films_after_1985']=e,l
for o in out:
    if o['class']=='one-hit wonder' and o.get('films_after_1985',0)>0 and o['films_after_1985']>=0.4*(o.get('films_before_1986',0)+o['films_after_1985']):
        o['class']='excluded: film credits continue after the chart years'
out.sort(key=lambda o:(o['class']!='one-hit wonder',o['class'],o['peak'],-o['strength']))
with open(A.out,'w',newline='',encoding='utf-8') as f:
    w=csv.writer(f)
    w.writerow(['rank','class','name','hit_as','hit_film','film_year','charting_songs','hit_lists_years_and_ranks','peak_rank','register_songs','active_from','active_to','films_before_1986','films_after_1985','singers','music_directors','lyricists'])
    for i,o in enumerate(out,1):
        w.writerow([i,o['class'],o['name'],'+'.join(o['hit_as']),o['film'],o['film_year'],o['song'],'; '.join((f"{y} #{r}" if r!=UNRANKED else f"{y} SoY") for y,r in o['charts']),o['peak'],o['career_songs'],o['first'],o['last'],o.get('films_before_1986',''),o.get('films_after_1985',''),'; '.join(o['singers']),'; '.join(o['composers']),'; '.join(o['lyricists'])])
print(collections.Counter(o['class'] for o in out))
