"""Checks for the client-server plan revision.

usage: python3 -I check_server.py SKELETON CONTRACTS REPO_ROOT
"""
import json, os, re, sys

skp, ctp, repo = sys.argv[1], sys.argv[2], sys.argv[3]
raw = open(skp, encoding="utf-8").read()
sk = json.loads(raw)
errs, warns = [], []
if json.dumps(sk, indent=1, ensure_ascii=False) != raw:
    errs.append("skeleton.json does not round-trip as json.dumps(indent=1, ensure_ascii=False)")

slices = {s["id"]: s for s in sk["slices"]}
wave = {}
for w in sk["waves"]:
    for i in w["slice_ids"]:
        if i in wave:
            errs.append(f"{i} in two waves")
        wave[i] = w["wave"]
if set(wave) != set(slices):
    errs.append(f"waves do not cover slices: {set(wave) ^ set(slices)}")
FOUND = {i for i, s in slices.items() if s["foundation"]}


def covers(a, b):
    return a == b or (a.endswith("/") and b.startswith(a)) or (b.endswith("/") and a.startswith(b))


def paths(s):
    return s["owns_create"] + s["owns_modify"]


# 1. post-foundation slices never overlap (directory prefixes included)
post = [i for i in slices if i not in FOUND]
for x in range(len(post)):
    for y in range(x + 1, len(post)):
        a, b = slices[post[x]], slices[post[y]]
        for p in paths(a):
            for q in paths(b):
                if covers(p, q):
                    errs.append(f"post-foundation overlap: {post[x]} {p} vs {post[y]} {q}")
# a post-foundation slice never lists the same path twice
for i, s in slices.items():
    ps = paths(s)
    if len(ps) != len(set(ps)):
        errs.append(f"{i} lists a path twice")

# 2. foundation slices in one wave share no path
byw = {}
for i in FOUND:
    byw.setdefault(wave[i], []).append(i)
for w, ids in byw.items():
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            for p in paths(slices[ids[x]]):
                for q in paths(slices[ids[y]]):
                    if covers(p, q):
                        errs.append(f"wave {w} foundations share {ids[x]} {p} vs {ids[y]} {q}")

# 3. depends_on points to earlier waves; acyclic follows
for i, s in slices.items():
    for d in s["depends_on"]:
        if d not in slices:
            errs.append(f"{i} depends on unknown {d}")
        elif wave[d] >= wave[i]:
            errs.append(f"{i} (wave {wave[i]}) depends on {d} (wave {wave[d]})")

# every foundation in wave n>0 depends (transitively) on every foundation of earlier waves
def ancestors(i, seen=None):
    seen = set() if seen is None else seen
    for d in slices[i]["depends_on"]:
        if d not in seen:
            seen.add(d)
            ancestors(d, seen)
    return seen
for i in slices:
    anc = ancestors(i)
    for j in FOUND:
        if wave[j] < wave[i] and j not in anc and slices[i]["foundation"]:
            errs.append(f"foundation {i} does not depend on earlier foundation {j}")

# 4. every consumed contract id is exposed by an ancestor
exposer = {}
for i, s in slices.items():
    for c in s["exposes"]:
        exposer.setdefault(c, []).append(i)
for i, s in slices.items():
    anc = ancestors(i)
    for c in s["consumes"]:
        if c not in exposer:
            errs.append(f"{i} consumes {c}, which nobody exposes")
        elif not (set(exposer[c]) & anc):
            errs.append(f"{i} consumes {c}, exposed by {exposer[c]}, not an ancestor")

# 5. owns_modify exists in the repo or is created by an ancestor foundation (or itself);
#    owns_create does not exist yet
for i, s in slices.items():
    anc = ancestors(i)
    created_before = set()
    for a in anc:
        created_before.update(slices[a]["owns_create"])
    for p in s["owns_modify"]:
        full = os.path.join(repo, p)
        if os.path.exists(full.rstrip("/")):
            continue
        if any(covers(c, p) for c in created_before):
            continue
        errs.append(f"{i} modifies {p}, which neither exists nor is created by an ancestor")
    for p in s["owns_create"]:
        if os.path.exists(os.path.join(repo, p.rstrip("/"))):
            errs.append(f"{i} creates {p}, which already exists")

# 6. each foundation path is handed to at most one post-foundation slice
for i in FOUND:
    for p in paths(slices[i]):
        owners = sorted({j for j in post if any(covers(p, q) and (q == p or q.endswith("/")) for q in paths(slices[j]))})
        exact = sorted({j for j in post if p in paths(slices[j])})
        if len(exact) > 1:
            errs.append(f"{p} handed to several post-foundation slices {exact}")

# 7. section 11 equals the skeleton
t = open(ctp, encoding="utf-8").read()
a = t.index("## 11. Slice ownership"); b = t.index("### 11.1 ")
sec = t[a:b]
blocks = re.split(r"^### ", sec, flags=re.M)[1:]
s11 = {}
for bl in blocks:
    head, _, body = bl.partition("\n")
    sid, _, title = head.partition(" ")
    e = {"title": title.strip(), "create": [], "modify": []}
    cur = None
    for line in body.split("\n"):
        m = re.match(r"- \*\*(Foundation|Goal|User-visible outcome|Notes|Consumes):\*\* (.*)$", line)
        if m:
            k, v = m.groups(); cur = None
            if k == "Foundation":
                dm = re.search(r"depends on (.*)\.$", v)
                deps = dm.group(1)
                e["depends_on"] = [] if deps == "nothing" else [x.strip() for x in deps.split(",")]
                e["foundation"] = v.startswith("yes")
                gm = re.search(r"detail group (\d+)", v)
                e["detail_group"] = int(gm.group(1))
            elif k == "Goal": e["goal"] = v
            elif k == "User-visible outcome": e["user_visible_outcome"] = v
            elif k == "Notes": e["notes"] = v
            elif k == "Consumes":
                cm = re.match(r"(.*?)\. \*\*Exposes:\*\* (.*)\.$", v)
                e["consumes"] = [] if cm.group(1) == "nothing" else [x.strip() for x in cm.group(1).split(",")]
                e["exposes"] = [] if cm.group(2) == "nothing" else [x.strip() for x in cm.group(2).split(",")]
            continue
        if line.startswith("- **Creates:**"): cur = "create"; continue
        if line.startswith("- **Modifies"): cur = "modify"; continue
        m = re.match(r"  - `([^`]+)`", line)
        if m and cur:
            e[cur].append(m.group(1))
    s11[sid] = e
if list(s11) != [s["id"] for s in sk["slices"]]:
    errs.append(f"section 11 order/ids differ: {list(s11)}")
for i, s in slices.items():
    e = s11.get(i)
    if not e:
        continue
    for k in ("title", "goal", "user_visible_outcome", "notes", "depends_on", "foundation", "detail_group", "consumes", "exposes"):
        if s[k] != e.get(k):
            errs.append(f"section 11 {i} {k} differs from skeleton")
    if s["owns_create"] != e["create"]:
        errs.append(f"section 11 {i} creates differ")
    if s["owns_modify"] != e["modify"]:
        errs.append(f"section 11 {i} modifies differ")
for w in sk["waves"]:
    m = re.search(r"^- \*\*Wave %d:\*\* ([^.]*)\. (.*)$" % w["wave"], sec, re.M)
    if not m or [x.strip() for x in m.group(1).split(",")] != w["slice_ids"] or m.group(2) != w["note"]:
        errs.append(f"section 11 wave {w['wave']} line differs")
# 11.1 lists every contract id used
ids_used = set()
for s in slices.values():
    ids_used.update(s["consumes"]); ids_used.update(s["exposes"])
t111 = t[t.index("### 11.1 "):t.index("## 12. ")]
listed = set(re.findall(r"^\| (C-[A-Z0-9-]+) \|", t111, re.M))
for c in sorted(ids_used - listed):
    errs.append(f"11.1 lacks {c}")
for c in sorted(listed - ids_used):
    warns.append(f"11.1 lists unused {c}")
for row in re.findall(r"^\| (C-[A-Z0-9-]+) \| [^|]+ \| ([^|]+) \|$", t111, re.M):
    c, by = row
    if c in exposer and sorted(x.strip() for x in by.split(",")) != sorted(exposer[c]):
        errs.append(f"11.1 {c} exposed by {by.strip()} but skeleton says {exposer[c]}")

npost = len(post)
print(f"{len(slices)} slices ({len(FOUND)} foundation, {npost} post-foundation), {len(set(p for s in slices.values() for p in paths(s)))} distinct paths, {len(sk['waves'])} waves")
for w in warns:
    print("warning:", w)
print("\n".join(errs) if errs else "ALL CHECKS PASS")
sys.exit(1 if errs else 0)
