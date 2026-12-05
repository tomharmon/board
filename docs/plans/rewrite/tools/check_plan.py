"""Check the plan: section 11 equals skeleton.json, single post-foundation owners, wave order, README tables, slice files exist.

usage: python3 -I tools/check_plan.py   (from anywhere)
"""
import os as _os
ROOT=_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))+'/'
import re, json, sys
def parse11():
    t=open(ROOT+'contracts.md',encoding='utf-8').read()
    a=t.index('## 11. Slice ownership'); b=t.index('### 11.1 ')
    sec=t[a:b]
    blocks=re.split(r'^### ',sec,flags=re.M)[1:]
    out={}
    for bl in blocks:
        head,_,body=bl.partition('\n')
        sid,_,title=head.partition(' ')
        e={'title':title.strip(),'create':[],'modify':[]}
        cur=None
        for line in body.split('\n'):
            m=re.match(r'- \*\*(Foundation|Goal|User-visible outcome|Notes|Consumes):\*\* (.*)$',line)
            if m:
                k,v=m.groups(); cur=None
                if k=='Foundation':
                    dm=re.search(r'depends on (.*)\.$',v)
                    deps=dm.group(1)
                    e['depends_on']=[] if deps=='nothing' else [x.strip() for x in deps.split(',')]
                    e['foundation']=v.startswith('yes')
                elif k=='Goal': e['goal']=v
                elif k=='User-visible outcome': e['user_visible_outcome']=v
                elif k=='Notes': e['notes']=v
                continue
            if line.startswith('- **Creates:**'): cur='create'; continue
            if line.startswith('- **Modifies'): cur='modify'; continue
            m=re.match(r'  - `([^`]+)`',line)
            if m and cur: e[cur].append(m.group(1))
        out[sid]=e
    return out

import json, re, sys
errs=[]
def err(m): errs.append(m)
raw=open(ROOT+'skeleton.json',encoding='utf-8').read()
sk=json.loads(raw)
if json.dumps(sk,indent=1,ensure_ascii=False)!=raw: err('skeleton.json does not round-trip')
slices={x['id']:x for x in sk['slices']}
wave={}
for w in sk['waves']:
    for i in w['slice_ids']: wave[i]=w['wave']
if set(wave)!=set(slices): err('waves do not cover slices')
FOUND={i for i,x in slices.items() if x['foundation']}
# 1. section 11 vs skeleton
s11=parse11()
if set(s11)!=set(slices): err(f'section 11 ids differ: {set(s11)^set(slices)}')
for i,x in slices.items():
    e=s11[i]
    for k in ('title','goal','user_visible_outcome','notes','depends_on','foundation'):
        if x[k]!=e.get(k): err(f'{i} {k}: skeleton != section 11')
    if x['owns_create']!=e['create']: err(f'{i} creates differ')
    if x['owns_modify']!=e['modify']: err(f'{i} modifies differ')
# section 11 wave lines
t=open(ROOT+'contracts.md',encoding='utf-8').read()
for w in sk['waves']:
    m=re.search(r'- \*\*Wave %d:\*\* ([^.]*)\. (.*)$'%w['wave'],t,re.M)
    if not m or [s.strip() for s in m.group(1).split(',')]!=w['slice_ids'] or m.group(2)!=w['note']: err(f'section 11 wave {w["wave"]} differs')
# 2. paths and owners
owners={}
for i in sorted(slices,key=lambda k:(wave[k],k)):
    for p in slices[i]['owns_create']+slices[i]['owns_modify']:
        owners.setdefault(p,[]).append(i)
def covers(a,b): return a==b or (a.endswith('/') and b.startswith(a)) or (b.endswith('/') and a.startswith(b))
post={p:[o for o in os_ if o not in FOUND] for p,os_ in owners.items()}
for p,os_ in post.items():
    if len(set(os_))>1: err(f'{p} owned by several post-foundation slices {os_}')
plist=list(owners)
for a in plist:
    for b in plist:
        if a<b and covers(a,b):
            pa,pb=set(post[a]),set(post[b])
            if pa and pb and pa!=pb: err(f'prefix overlap {a} ({pa}) vs {b} ({pb})')
f1={p for p in slices['F1']['owns_create']+slices['F1']['owns_modify']}
f2={p for p in slices['F2']['owns_create']+slices['F2']['owns_modify']}
for a in f1:
    for b in f2:
        if covers(a,b): err(f'F1/F2 share {a} {b}')
# README matrix
r=open(ROOT+'README.md',encoding='utf-8').read()
mx=r[r.index('## Ownership matrix'):r.index('## Requirement and artboard coverage')]
rows=re.findall(r'^\| `([^`]+)` \| (\w+) \| ([^|]+) \|$',mx,re.M)
mpaths={p:(o,h.strip()) for p,o,h in rows}
if len(rows)!=len(mpaths): err('duplicate matrix rows')
if set(mpaths)!=set(owners): err(f'matrix paths differ: only matrix {set(mpaths)-set(owners)}, only skeleton {set(owners)-set(mpaths)}')
m=re.search(r'\((\d+) paths\)',mx)
if not m or int(m.group(1))!=len(owners): err(f'matrix count {m and m.group(1)} != {len(owners)}')
for p,(o,h) in mpaths.items():
    os_=[i for i in sorted(slices,key=lambda k:(wave[k],k)) if any(covers(q,p) and (q==p or q.endswith('/')) for q in slices[i]['owns_create']+slices[i]['owns_modify'])]
    post[p]=[i for i in os_ if i not in FOUND]
    exp=post[p][-1] if post.get(p) else (os_[-1] if os_ else None)
    if o!=exp: err(f'matrix owner {p}: {o} != {exp}')
# 3. depends_on vs waves
for i,x in slices.items():
    for d in x['depends_on']:
        if d not in slices: err(f'{i} depends on unknown {d}')
        elif wave[d]>=wave[i]: err(f'{i} (wave {wave[i]}) depends on {d} (wave {wave[d]})')
# README slice table and waves table
tbl=re.findall(r'^\| ([FPS]\d+) \| (\d) \| ([^|]+) \| (.+) \| ([^|]+) \| \[slices/\1\.md\]\(slices/\1\.md\) \|$',r,re.M)
if {x[0] for x in tbl}!=set(slices): err('README slice table ids differ')
for sid,wv,title,outc,deps in tbl:
    x=slices[sid]
    if int(wv)!=wave[sid]: err(f'README {sid} wave')
    if title.strip()!=x['title']: err(f'README {sid} title')
    if outc.strip()!=x['user_visible_outcome']: err(f'README {sid} outcome != skeleton')
    d=deps.strip(); d=[] if d=='none' else [s.strip() for s in d.split(',')]
    if d!=x['depends_on']: err(f'README {sid} depends_on {d} != {x["depends_on"]}')
for w in sk['waves']:
    m=re.search(r'^\| %d \| ([^|]+) \| ([^|]+) \|$'%w['wave'],r,re.M)
    if not m or [s.strip() for s in m.group(1).split(',')]!=w['slice_ids'] or m.group(2).strip()!=w['note']: err(f'README wave {w["wave"]} differs')
# slice files exist
import os
for i in slices:
    if not os.path.exists(ROOT+f'slices/{i}.md'): err(f'missing slices/{i}.md')
print(f'{len(slices)} slices, {len(owners)} paths, {len(rows)} matrix rows')
print('\n'.join(errs) if errs else 'ALL CHECKS PASS')
sys.exit(1 if errs else 0)
