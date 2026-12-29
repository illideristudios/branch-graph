# branch-graph

Draws a branch's diff as a before/after module import diagram — every module
linked to the hunks that changed it, every new import edge linked to the
`file:line` that created it — and checks new imports against an
`import-rules` block, flagging drift. Each file header expands to the full
file and collapses again on a second click. Languages plug in as modules under
`lib/branch_graph/languages/`; Python, PHP, Swift, Rust, JavaScript and
TypeScript ship. `--json` writes a machine-readable summary and `--fail-on-drift` exits 1 on a drift verdict.
Optional `lizard`/`radon` add complexity, duplication and coverage metrics as
branch deltas.

## Install

```bash
claude plugin marketplace add locriani/branch-graph
claude plugin install branch-graph@branch-graph
```

Update: `claude plugin marketplace update branch-graph`, then reinstall.

## Run

```bash
python3 bin/branch-graph --repo . --root . --depth 2 --out /tmp/page.html
```

`--base` defaults to `git merge-base origin/main HEAD`, `--head` to `HEAD`.
`--root` is the directory imports are resolved from. `--rules ARCHITECTURE.md`
reads the first ```` ```import-rules ```` fence. `--title` names the page. The
page and its Mermaid source are written beside `--out`. Add `?theme=dark` or
`?theme=light` to the page URL to pin the palette.

Languages:

- Python: `ast` imports, relative ones resolved.
- PHP: `namespace` plus filename, edges from `use` statements.
- Swift: one module per target under `Sources/` or `Tests/`. Several packages in one repo are named `package.target`.
- Rust: crate name from `Cargo.toml`, `use` trees with `crate::` / `super::` /
  `self::` resolved.
- JavaScript and TypeScript: a file is its path under `--root`, and `index` is
  its directory. `import`, `export … from`, `require()` and `import()` are read.
  `tsconfig` `paths` such as `@/x` and workspace package names are not.

## Examples

`examples/` holds small before/after trees for each language. The suite
rebuilds them and checks the summaries. Rebuild the pages the feature site
shows:

```bash
python3 examples/build.py
```

Then open `site/index.html`.

## Layout

| Path | What it is |
| --- | --- |
| `bin/branch-graph` | The CLI (`python3`). |
| `lib/branch_graph/` | The library: domain, ports, use case, renderers, `languages/` (Python, PHP, Swift, Rust, JavaScript, TypeScript), `providers/` (lizard, radon). |
| `skills/branch-graph/` | `SKILL.md` — how a review runs the tool and reads the page. |
| `examples/` | Before/after trees the feature site renders. |
| `site/` | Feature website. |
| `tests/` | Stdlib `unittest` suite. |

## Development

Runtime: `python3` 3.11+ (stdlib, including `tomllib` for Rust) and `git` —
the tool reads both revisions through `git`, so it works against any repo with
a diffable base. The optional metric providers (`lizard`, `radon`) enrich the
page and unskip their tests.

## Tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests
```

Without `lizard`/`radon` importable, the metric-provider tests skip — and a skipped test is not a pass — so `requirements-dev.txt` pins them and both a local run and CI install from it (`.github/workflows/tests.yml`: push-only, `contents: read`, checkout pinned to a commit SHA with `persist-credentials: false`, git-capable `python:3.14` container).

```
I := requirements-dev.txt is installed      S := a metric-provider test skips
P := the suite passes
1.  ¬I → S        [the tests skip without lizard/radon]
2.  S → ¬P        [a skipped test is not a pass]
3.  P → I         [1, 2, contrapositive]
∴   install requirements-dev.txt before every run, local or CI
```

## License

MIT — see [LICENSE](LICENSE).
