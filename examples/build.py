#!/usr/bin/env python3
"""Commit each example's base/ and head/ trees, run branch-graph, write the pages.

Commits use a fixed author and date, so a rebuild of the same trees writes the
same SHAs. `--out` defaults to site/examples/.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BIN = ROOT / "bin" / "branch-graph"
DEFAULT_OUT = ROOT / "site" / "examples"

# Same identity and clock on every commit, so the example SHAs stay put.
GIT_ENV = {
    "GIT_AUTHOR_NAME": "branch-graph",
    "GIT_AUTHOR_EMAIL": "examples@branch-graph",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00 +0000",
    "GIT_COMMITTER_NAME": "branch-graph",
    "GIT_COMMITTER_EMAIL": "examples@branch-graph",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00 +0000",
}


def git(repo: Path, *args: str) -> None:
    env = os.environ.copy()
    env.update(GIT_ENV)
    subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, env=env)


def copy_tree(src: Path, dst: Path) -> None:
    for path in src.rglob("*"):
        if path.is_file():
            target = dst / path.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def wipe_worktree(repo: Path) -> None:
    for path in repo.iterdir():
        if path.name == ".git":
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


def examples() -> list[Path]:
    return sorted(p for p in HERE.iterdir() if (p / "example.json").is_file())


def build_one(example: Path, site: Path) -> dict:
    meta = json.loads((example / "example.json").read_text())
    out_dir = site / example.name
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    notes = example / "notes.json"
    notes.write_text(json.dumps(meta.get("notes", {}), indent=2) + "\n")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, example.name)
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            copy_tree(example / "base", repo)
            shutil.copy2(example / "ARCHITECTURE.md", repo / "ARCHITECTURE.md")
            commit(repo, "base")
            git(repo, "tag", "base")
            wipe_worktree(repo)
            copy_tree(example / "head", repo)
            shutil.copy2(example / "ARCHITECTURE.md", repo / "ARCHITECTURE.md")
            commit(repo, "head")
            page = out_dir / "page.html"
            argv = [
                sys.executable, str(BIN),
                "--repo", str(repo),
                "--base", "base",
                "--head", "HEAD",
                "--root", meta["root"],
                "--depth", str(meta["depth"]),
                "--rules", str(repo / "ARCHITECTURE.md"),
                "--notes", str(notes),
                "--title", meta["title"],
                "--out", str(page),
                "--json", str(out_dir / "summary.json"),
            ]
            coverage = example / "coverage.lcov"
            if coverage.is_file():
                argv += ["--coverage", str(coverage)]
            run = subprocess.run(argv, check=True, capture_output=True, text=True)
            summary = json.loads((out_dir / "summary.json").read_text())
            print(f"{example.name}: {run.stdout.splitlines()[0]}")
            for line in run.stdout.splitlines()[1:]:
                print(f"  {line}")
            return {"id": example.name, "meta": meta, "summary": summary, "stdout": run.stdout}
    finally:
        notes.unlink(missing_ok=True)


def build_all(site: Path) -> list[dict]:
    site.mkdir(parents=True, exist_ok=True)
    built = [build_one(example, site) for example in examples()]
    (site / "index.json").write_text(json.dumps(
        [{"id": b["id"], "language": b["meta"]["language"], "title": b["meta"]["title"],
          "blurb": b["meta"]["blurb"], "summary": b["summary"]} for b in built],
        indent=2,
    ) + "\n")
    return built


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="directory for the example pages")
    args = p.parse_args(argv)
    build_all(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
