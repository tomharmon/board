"""Regenerate contracts.md section 11 (up to 11.1) from skeleton.json.

usage: python3 -I gen11.py SKELETON CONTRACTS
"""
import json, sys

skp, ctp = sys.argv[1], sys.argv[2]
sk = json.load(open(skp, encoding="utf-8"))
t = open(ctp, encoding="utf-8").read()
a = t.index("## 11. Slice ownership")
b = t.index("### 11.1 ")
intro = (
    "## 11. Slice ownership (authoritative; generated from `skeleton.json`)\n\n"
    "Every path below is repo-relative; a path ending in `/` means the whole directory. A slice creates or modifies only these paths. "
    "A foundation path that reappears under a later slice is a stub hand-over: the foundation slice writes it first and that one later slice owns it afterwards. "
    "The server phase (P0 to P3) and F0 to F2 are all foundation slices. When an earlier section names an owner differently, this section wins.\n\n"
)
lines = []
for w in sk["waves"]:
    lines.append(f"- **Wave {w['wave']}:** {', '.join(w['slice_ids'])}. {w['note']}")
out = intro + "\n".join(lines) + "\n\n"
for s in sk["slices"]:
    deps = ", ".join(s["depends_on"]) if s["depends_on"] else "nothing"
    cons = ", ".join(s["consumes"]) if s["consumes"] else "nothing"
    exps = ", ".join(s["exposes"]) if s["exposes"] else "nothing"
    out += f"### {s['id']} {s['title']}\n\n"
    out += f"- **Foundation:** {'yes' if s['foundation'] else 'no'}; detail group {s['detail_group']}; depends on {deps}.\n"
    out += f"- **Goal:** {s['goal']}\n"
    out += f"- **User-visible outcome:** {s['user_visible_outcome']}\n"
    out += f"- **Consumes:** {cons}. **Exposes:** {exps}.\n"
    if s["owns_create"]:
        out += "- **Creates:**\n" + "".join(f"  - `{p}`\n" for p in s["owns_create"])
    else:
        out += "- **Creates:** nothing.\n"
    if s["owns_modify"]:
        out += "- **Modifies (or deletes):**\n" + "".join(f"  - `{p}`\n" for p in s["owns_modify"])
    else:
        out += "- **Modifies (or deletes):** nothing.\n"
    out += f"- **Notes:** {s['notes']}\n\n"
t = t[:a] + out + t[b:]
open(ctp, "w", encoding="utf-8").write(t)
print("section 11 regenerated:", len(sk["slices"]), "slices")
