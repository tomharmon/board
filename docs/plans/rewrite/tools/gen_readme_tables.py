"""Regenerate the generated blocks of docs/plans/rewrite/README.md from skeleton.json and contracts.md 14.3.

Blocks replaced (prose around them is hand-edited and left alone):
  - the waves table under "## Waves and merge order"
  - the slices table under "## Slices"
  - the whole "## Ownership matrix" section (up to "## Requirement and artboard coverage")
  - the coverage table under "## Requirement and artboard coverage"

Idempotent. Run with: python3 -I gen_readme_tables.py
"""
import json
import re
import sys

import os as _os
ROOT=_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))+'/'
sk = json.load(open(ROOT + "skeleton.json", encoding="utf-8"))
slices = {x["id"]: x for x in sk["slices"]}
wave = {i: w["wave"] for w in sk["waves"] for i in w["slice_ids"]}
FOUND = {i for i, x in slices.items() if x["foundation"]}
ORDER = sorted(slices, key=lambda k: (wave[k], k))          # the checker's owner order
TABLE_ORDER = [i for w in sk["waves"] for i in w["slice_ids"]]  # the skeleton's wave listing order


def covers(q, p):
    """q (a slice's listed path) covers p: the same path, or q is a directory containing p."""
    return q == p or (q.endswith("/") and p.startswith(q))


# ---------- ownership ----------
paths = []
for i in ORDER:
    for p in slices[i]["owns_create"] + slices[i]["owns_modify"]:
        if p not in paths:
            paths.append(p)

rows = []
for p in paths:
    entries = []  # (sid, kind, via_dir) in wave order
    for i in ORDER:
        x = slices[i]
        for q in x["owns_create"] + x["owns_modify"]:
            if covers(q, p):
                kind = "creates" if q in x["owns_create"] else "modifies"
                entries.append((i, kind, q != p))
                break
    founds = [e for e in entries if e[0] in FOUND]
    posts = [e for e in entries if e[0] not in FOUND]
    assert len({e[0] for e in posts}) <= 1, (p, posts)
    if posts:
        owner = posts[-1][0]
        if founds:
            parts = []
            for n, (sid, kind, via) in enumerate(founds):
                if n == 0:
                    words = f"{sid} " + ("writes the stub" if kind == "creates" else "edits it first")
                else:
                    words = f"then {sid} " + ("writes it" if kind == "creates" else "edits it")
                parts.append(words + (" (as part of its directory)" if via else ""))
            how = "hand-off: " + ", ".join(parts)
        else:
            how = "created by this slice" if posts[-1][1] == "creates" else "existing file, this slice only"
    else:
        owner = founds[-1][0]
        if len(founds) == 1:
            how = "foundation, frozen after its wave"
        else:
            how = "foundation: " + " then ".join(
                f"{sid} {kind}" + (" (directory)" if via else "") for sid, kind, via in founds) + "; frozen after"
    # the checker's own rule, asserted here
    os_ = [i for i in ORDER if any(covers(q, p) for q in slices[i]["owns_create"] + slices[i]["owns_modify"])]
    post = [i for i in os_ if i not in FOUND]
    exp = post[-1] if post else os_[-1]
    assert owner == exp, (p, owner, exp)
    assert "|" not in how and how.strip(), (p, how)
    rows.append((p, owner, how))

SPOT = {
    "ui/Cargo.toml": "P0",
    "ui/tests/inspector/attention.rs": "F2",
    "crates/board-cli/tests/mcp_stdio/client.rs": "F1",
    "ui/src/state/connection.rs": "S17",
    "crates/board-server/src/hub_host.rs": "S03",
}
got = {p: o for p, o, _ in rows}
for p, o in SPOT.items():
    assert got.get(p) == o, (p, got.get(p), o)

AREAS = [
    ("crates/board-core/", "Core (`crates/board-core/`)"),
    ("crates/board-rpc/", "Protocol, call registry and client (`crates/board-rpc/`)"),
    ("crates/board-server/", "Board server (`crates/board-server/`)"),
    ("crates/board-hub/", "Hub and adapters (`crates/board-hub/`)"),
    ("crates/board-cli/", "CLI (`crates/board-cli/`)"),
    ("crates/board-mcp/", "MCP (`crates/board-mcp/`)"),
    ("ui/", "Desktop app (`ui/`)"),
    ("docs/", "Docs (`docs/`)"),
    ("", "Workspace, REST, sync, scripts and packaging"),
]


def area(p):
    for pre, _ in AREAS:
        if pre and p.startswith(pre):
            return pre
    return ""


matrix = ["## Ownership matrix", ""]
matrix.append(
    f"Every path any slice creates or modifies ({len(rows)} paths), with its single owner after the foundations. "
    "The owner is the last post-foundation slice that lists the path (or a directory containing it); a path no "
    "post-foundation slice lists belongs to the last foundation slice that lists it, in wave order. "
    "\"Hand-off\" means one or more foundation slices write or edit the file first, in the order shown (their listed "
    "signatures are frozen), and the named slice owns it afterwards. \"Frozen\" means nobody edits it after that "
    "foundation wave; a defect found in it later is fixed by its foundation owner through the orchestrator (rule 0.15). "
    "Generated from `skeleton.json`; `contracts.md` section 11 is the same list by slice.")
matrix.append("")
for pre, title in AREAS:
    rs = sorted(r for r in rows if area(r[0]) == pre)
    if not rs:
        continue
    matrix.append(f"### {title}")
    matrix.append("")
    matrix.append("| Path | Owner | How it gets there |")
    matrix.append("|---|---|---|")
    for p, o, h in rs:
        matrix.append(f"| `{p}` | {o} | {h} |")
    matrix.append("")
MATRIX = "\n".join(matrix) + "\n"

# ---------- waves and slices ----------
waves = ["| Wave | Slices | Why this wave |", "|---|---|---|"]
for w in sk["waves"]:
    assert "|" not in w["note"] and "\n" not in w["note"]
    waves.append(f"| {w['wave']} | {', '.join(w['slice_ids'])} | {w['note']} |")
WAVES = "\n".join(waves) + "\n"

sl = ["| Id | Wave | Title | What a user or agent can see when it lands | Depends on | Plan |", "|---|---|---|---|---|---|"]
for sid in TABLE_ORDER:
    x = slices[sid]
    for k in ("title", "user_visible_outcome"):
        assert "|" not in x[k] and "\n" not in x[k], (sid, k)
    deps = ", ".join(x["depends_on"]) or "none"
    sl.append(f"| {sid} | {wave[sid]} | {x['title']} | {x['user_visible_outcome']} | {deps} | [slices/{sid}.md](slices/{sid}.md) |")
SLICES = "\n".join(sl) + "\n"

# ---------- coverage (contracts.md 14.3, slices sorted by wave order) ----------
ct = open(ROOT + "contracts.md", encoding="utf-8").read()
sec = ct[ct.index("### 14.3 "):ct.index("### 14.4 ")]
cov = ["| Item | Slices |", "|---|---|"]
for item, sids in re.findall(r"^\| (?!Item |---)(.+?) \| ([A-Z0-9, ]+) \|$", sec, re.M):
    ids = sorted({s.strip() for s in sids.split(",")}, key=TABLE_ORDER.index)
    cov.append(f"| {item} | {', '.join(ids)} |")
assert len(cov) > 40, len(cov)
COVERAGE = "\n".join(cov) + "\n"

# ---------- splice ----------
r = open(ROOT + "README.md", encoding="utf-8").read()


def replace_table(text, heading, header_line, new):
    a = text.index(heading)
    b = text.index(header_line, a)
    e = text.index("\n\n", b) + 1
    return text[:b] + new + text[e:]


r = replace_table(r, "## Waves and merge order", "| Wave | Slices |", WAVES)
r = replace_table(r, "## Slices\n", "| Id | Wave |", SLICES)
a = r.index("## Ownership matrix")
b = r.index("## Requirement and artboard coverage")
r = r[:a] + MATRIX + r[b:]
r = replace_table(r, "## Requirement and artboard coverage", "| Item | Slices |", COVERAGE)
r = re.sub(r"\n{3,}", "\n\n", r)
open(ROOT + "README.md", "w", encoding="utf-8").write(r)
print(f"{len(rows)} matrix rows; {len(sk['waves'])} waves; {len(TABLE_ORDER)} slices; {len(cov) - 2} coverage rows")
hows = {}
for _, _, h in rows:
    hows[h] = hows.get(h, 0) + 1
for h, n in sorted(hows.items(), key=lambda kv: -kv[1]):
    print(f"{n:4d}  {h}")
