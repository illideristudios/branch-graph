# Examples

Each directory is a tiny repository in two snapshots: `base/` then `head/`.
`build.py` commits those trees with a fixed author and date, runs
`branch-graph`, and writes the pages under `site/examples/`. A rebuild of
the same trees writes the same commit SHAs. Each example also ships a
`coverage.lcov` of the head revision, so the metrics table can show diff
coverage.

| Example | Language | What the branch does |
| --- | --- | --- |
| `shop/` | Python | Checkout starts charging through a new payments module. Analytics reaches into the web layer, which the rules forbid. |
| `ferry/` | Rust | A layout module lands in the crate. The renderer starts using it; parse reaching into layout is drift. |
| `storefront/` | PHP | Checkout starts using Payments. A reports class reads Storefront, which the rules forbid. |
| `notebook/` | Swift | A Share target is added. Search importing Share is drift. |

Rebuild:

```bash
python3 examples/build.py
```
