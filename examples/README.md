# Examples

Each directory is a tiny repository in two snapshots: `base/` then `head/`.
`build.py` commits those trees with a fixed author and date, runs
`branch-graph`, and writes the pages under `site/examples/`. A rebuild of
the same trees writes the same commit SHAs. Each example also ships a
`coverage.lcov` of the head revision, so the metrics table can show diff
coverage.

| Example | Language | What the branch does |
| --- | --- | --- |
| `shop/` | Python | Checkout now imports payments. Analytics imports web, which the rules do not allow. |
| `ferry/` | Rust | The crate adds a layout module. The renderer imports layout, which the rules allow. parse imports layout, which the rules do not allow. |
| `storefront/` | PHP | Checkout now uses Payments. Reports uses Storefront, which the rules do not allow. |
| `notebook/` | Swift | The package adds a Share target. App imports Share, which the rules allow. Search imports Share, which the rules do not allow. |
| `planner/` | TypeScript and JavaScript | The app adds a sync module. store.js becomes store.ts and stays the same module. format imports store, which the rules do not allow. |

Rebuild:

```bash
python3 examples/build.py
```
