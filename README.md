# branch-graph

Draws a branch's diff as a before/after module import diagram — every module
linked to the hunks that changed it, every new import edge linked to the
`file:line` that created it — and checks new imports against an
`import-rules` block, flagging drift. Each file header expands to the full
file and collapses again on a second click. Languages plug in as modules under
`lib/branch_graph/languages/`; Python, PHP, Swift, Rust, JavaScript and
TypeScript ship. `--json` writes a machine-readable summary. `--fail-on-drift`
exits 1 on a drift verdict and needs an `import-rules` block.
Optional `lizard`/`radon` add complexity, duplication and coverage metrics as
branch deltas.

You run it on a git repository you already have. It reads two revisions with
`git` and writes `branch-graph.html`. CI is the mechanical path: it runs the
same CLI, fails on drift when rules exist, and uploads the page. An agent
following `skills/branch-graph/SKILL.md` writes `branch-graph-notes.json`.

## Get the tool

Clone this repository. The CLI is `bin/branch-graph`. Runtime is `python3`
3.11+ and `git`.

```bash
git clone https://github.com/illideristudios/branch-graph.git
```

Claude Code can install the same tree as a plugin:

```bash
claude plugin marketplace add illideristudios/branch-graph
claude plugin install branch-graph@branch-graph
```

Start a new Claude Code session after install. Update with
`claude plugin marketplace update branch-graph`, then
`claude plugin update branch-graph@branch-graph`. The installed copy is under
`~/.claude/plugins/cache/branch-graph/branch-graph/<version>/`. The CLI in
that copy is `bin/branch-graph`.

## CI

CI draws the graph, reads coverage and rules, fails on drift when an
`import-rules` block exists, and uploads the page. Agents write
`branch-graph-notes.json` and leave that file for the next CI run.

The GitHub Action is `action.yml` in this repository. Copy
`ci/github.yml` to `.github/workflows/branch-graph.yml`. Checkout needs
`fetch-depth: 0` so `git merge-base` can run. Pin
`illideristudios/branch-graph@COMMIT_SHA`. `COMMIT_SHA` is the full
40-character commit that contains `action.yml`. `origin/main` holds this
work after it is published. After your tests write a coverage report, the
action runs the CLI, writes `page.html` and `summary.json` in
`$RUNNER_TEMP/branch-graph`, and uploads that directory as the GitHub
artifact named `branch-graph`. Download that artifact when you need the
summary. The Action adds `--fail-on-drift` when an `import-rules` block
exists.

```yaml
- uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0
  with:
    fetch-depth: 0
    persist-credentials: false
# Replace COMMIT_SHA with the full 40-character commit that contains action.yml.
- uses: illideristudios/branch-graph@COMMIT_SHA
```

GitLab CI is `ci/gitlab.yml`. Clone this repository, check out
`COMMIT_SHA`, set `GIT_DEPTH: 0`, and fetch the target branch. The CLI
reads `CI_MERGE_REQUEST_TARGET_BRANCH_NAME` and
`CI_MERGE_REQUEST_DIFF_BASE_SHA`. The job writes `page.html`,
`page.mmd`, and `summary.json` under `branch-graph-out/` and uploads
`branch-graph-out/page.html`, `branch-graph-out/page.mmd`, and
`branch-graph-out/summary.json` as the GitLab artifact. The snippet
adds `--fail-on-drift` when an `import-rules` block exists.

A job that already has Python 3.11+ can run the CLI from the repository
under review. `--json` writes the summary CI can read:

```bash
python3 /path/to/branch-graph/bin/branch-graph --json summary.json
```

`--fail-on-drift` needs an `import-rules` block. Pass that flag when
the block exists.

When the other flags are omitted, the CLI:

- uses `--root` `.`, or `src` when language modules live only under `src/`.
  An explicit `--root .` stays `.`
- writes `branch-graph.html`
- takes the base from `BRANCH_GRAPH_BASE`, then
  `CI_MERGE_REQUEST_DIFF_BASE_SHA`, then `GITHUB_BASE_REF`,
  `CI_MERGE_REQUEST_TARGET_BRANCH_NAME`, `CI_DEFAULT_BRANCH`, or
  `CHANGE_TARGET`. A named CI base that is missing from the repository
  is an error
- with no CI environment, takes the base from `origin/main`,
  `origin/master`, `main`, `master`, then the remote default or
  `origin/HEAD`
- reads `ARCHITECTURE.md` (also `architecture.md`,
  `docs/ARCHITECTURE.md`, `docs/architecture.md`) when that file holds an
  `import-rules` fence with at least one `A -> B` pair
- reads the newest known coverage report that parses: `coverage.xml`,
  `coverage.lcov`, `lcov.info`, `coverage/lcov.info`, and the other names
  in `lib/branch_graph/discover.py`
- reads `branch-graph-notes.json` when that file exists. The file is a
  JSON object of strings, for example
  `{"app.web -> app.rag": "the chat route streams retrieved passages"}`

`--no-detect` skips the automatic read of rules, coverage, and notes.

## Run it on your repository

Check out the branch you want reviewed. From that repository:

```bash
python3 /path/to/branch-graph/bin/branch-graph
```

`--repo` defaults to `.`. Open `branch-graph.html` in a browser. The Mermaid
source is written beside it as `branch-graph.mmd`. Add `?theme=dark` or
`?theme=light` to the page URL to pin the palette. `--out` names a different
HTML file.

`--head` defaults to `HEAD`. For a merged pull request, pass
`--base $(git merge-base <merge>^1 <merge>^2) --head <merge>^2`.
`--title` names the page.

When `--root` is omitted, the CLI uses `.`, or `src` when language modules
live only under `src/`. Pass `--root .` when the repository root should stay
the import root in a `src/` layout. A tree that imports from `agent/` or
`scripts/` uses that directory as `--root`. `--depth 2` puts two path
segments in each box; `--depth 1` is for a flat tree. `--exclude 'tests.*'`
drops matching modules.

If the repository already keeps allowed imports in a markdown file, the
CLI reads the first ```` ```import-rules ```` fence that holds at least
one `A -> B` glob pair. A new import that matches no rule is drift.
`--fail-on-drift` needs that block, exits 1 when a new import is drift,
and still writes the page. `--json PATH` writes the summary a CI job can
read.

```bash
python3 /path/to/branch-graph/bin/branch-graph \
  --root . --depth 2 \
  --json /tmp/summary.json \
  --out /tmp/page.html
```

## Existing tools

| Tool | What you do |
| --- | --- |
| `git` | Required. branch-graph reads both revisions from the repository you already have. |
| `python3` 3.11+ | Required. Runs `bin/branch-graph`. |
| A browser | Opens the written HTML page. |
| Your test runner | Keep using it. Leave the coverage report where the runner already writes it. |
| GitHub Actions | Copy `ci/github.yml`. The action runs the CLI and uploads the GitHub artifact named `branch-graph`. |
| GitLab CI | Copy `ci/gitlab.yml`. Artifacts are `branch-graph-out/`. |
| `lizard`, `radon` | Optional. Install them into the same Python that runs the CLI. They score functions whose lines the branch changed. |

Coverage reports those tools already write:

- Python: `coverage xml` or `coverage lcov`
- PHP: PHPUnit `--coverage-cobertura` or `--coverage-clover`
- Swift: `llvm-cov export -format=lcov`

`--coverage` is repeatable when the report is not in a known path. Reports
may be Cobertura, Clover, or LCOV of the head revision. When `--coverage`
is omitted, the CLI uses the newest known report that parses.

## Agents

The review procedure is `skills/branch-graph/SKILL.md`. Use it when a branch
or pull request is opened, or when someone asks why a new import exists.
CI draws the graph. The agent writes `branch-graph-notes.json`.

**Claude Code.** Install the plugin above. A new session loads the skill.
Ask for notes on the branch graph, or open the pull request.

**Cursor, Codex, and other agents that read Agent Skills.** Those agents look
in `.agents/skills/`, `.cursor/skills/`, `.claude/skills/`, and
`~/.agents/skills/`. This repository keeps the skill at
`skills/branch-graph/`, which is the Claude plugin layout. Clone this
repository, then tell the agent to read
`/path/to/branch-graph/skills/branch-graph/SKILL.md`. The agent needs
`python3` 3.11+ and `git` on `PATH` when no CI run exists.

The skill then:

1. Gets the new edges from the downloaded CI `summary.json`, or runs
   the CLI once if no CI run exists. On GitHub, download the artifact
   named `branch-graph`. `summary.json` is inside that artifact
   (`$RUNNER_TEMP/branch-graph` on the runner). On GitLab, download
   `branch-graph-out/page.html`, `branch-graph-out/page.mmd`, and
   `branch-graph-out/summary.json`. The summary is
   `branch-graph-out/summary.json`.
2. Writes `branch-graph-notes.json` from the code at each `file:line`.
3. Leaves the notes file for the next CI run. When no CI exists and
   the why column must be filled locally, the agent reruns the CLI.

## Languages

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
| `bin/branch-graph-action` | GitHub Action entry. |
| `action.yml` | GitHub Action consumers call from a workflow. |
| `ci/` | GitHub and GitLab snippets to copy. |
| `lib/branch_graph/` | The library: domain, ports, use case, renderers, `languages/` (Python, PHP, Swift, Rust, JavaScript, TypeScript), `providers/` (lizard, radon). |
| `skills/branch-graph/` | `SKILL.md` — how an agent writes notes for the new edges. |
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
