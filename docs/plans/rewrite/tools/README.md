# Plan tools

These scripts keep the plan's generated parts in step with `skeleton.json` and check the plan's mechanical rules. Run them from the repository root with `python3 -I`. They need only the Python standard library.

| Script | What it does |
|---|---|
| `gen_section11.py docs/plans/rewrite/skeleton.json docs/plans/rewrite/contracts.md` | Regenerates `contracts.md` section 11, up to 11.1, from `skeleton.json`. |
| `gen_readme_tables.py` | Regenerates the README's waves, slices, ownership-matrix and coverage tables from `skeleton.json` and `contracts.md` 14.3. |
| `check_ownership.py docs/plans/rewrite/skeleton.json docs/plans/rewrite/contracts.md .` | Checks that `skeleton.json` round-trips and that no two post-foundation slices own the same path, prefixes included. Also checks that no foundation wave shares a path, that `depends_on` points to earlier waves, that consumed contract ids are exposed by an ancestor, that modified paths exist in the repo, and that section 11 and 11.1 match. |
| `check_plan.py` | Checks section 11 against `skeleton.json`, single ownership, F1 and F2 disjointness, wave order, the README tables and the ownership matrix, and that every slice file exists. |

After editing `skeleton.json`, run `gen_section11.py`, then `gen_readme_tables.py`, then both checks. Both checks print `ALL CHECKS PASS` when the plan is consistent.
