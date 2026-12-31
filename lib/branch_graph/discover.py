"""Find the base revision and the files a run can read without flags.

CI already names the pull request base. Test runners already write coverage.
Architecture notes already live in ARCHITECTURE.md. An agent writes
branch-graph-notes.json when a new edge needs a sentence. The CLI reads those
when the matching flag is omitted.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from branch_graph import coverage_report, languages
from branch_graph.domain import parse_rules
from branch_graph.git_source import GitSource

RULES = ("ARCHITECTURE.md", "architecture.md", "docs/ARCHITECTURE.md", "docs/architecture.md")
NOTES = "branch-graph-notes.json"
COVERAGE = (
    "coverage.xml",
    "cobertura.xml",
    "coverage.cobertura.xml",
    "clover.xml",
    "coverage.clover",
    "coverage.lcov",
    "lcov.info",
    "coverage/lcov.info",
    "coverage/coverage.xml",
    "coverage/clover.xml",
    "coverage/cobertura-coverage.xml",
)
BRANCH_ENV = ("GITHUB_BASE_REF", "CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "CI_DEFAULT_BRANCH", "CHANGE_TARGET")


def default_base(source: GitSource, head: str) -> str:
    """merge-base of HEAD with the CI base branch, else origin/main, origin/master, main, master, or the remote default."""
    env = os.environ
    named = env.get("BRANCH_GRAPH_BASE")
    if named:
        return _required_merge_base(source, named, head, f"BRANCH_GRAPH_BASE={named}")

    sha = env.get("CI_MERGE_REQUEST_DIFF_BASE_SHA")
    if sha:
        return _required_merge_base(source, sha, head, f"CI_MERGE_REQUEST_DIFF_BASE_SHA={sha}")

    for key in BRANCH_ENV:
        branch = env.get(key)
        if not branch:
            continue
        for name in (f"origin/{branch}", branch):
            if source.has_rev(name):
                return _required_merge_base(source, name, head, f"{key}={branch}")
        raise ValueError(f"{key}={branch} is not a commit in this repository")

    candidates: list[str] = ["origin/main", "origin/master", "main", "master"]
    remote = source.remote_default()
    if remote:
        candidates.append(remote)
    if source.has_rev("origin/HEAD"):
        candidates.append("origin/HEAD")

    seen: set[str] = set()
    for name in candidates:
        if name in seen or not source.has_rev(name):
            continue
        seen.add(name)
        try:
            return _merge_base(source, name, head)
        except subprocess.CalledProcessError:
            continue
    raise ValueError("no base revision: pass --base, set BRANCH_GRAPH_BASE, or fetch origin/main")


def default_root(source: GitSource, head: str) -> str:
    """`.` when modules live at the repository root; `src` when language modules live under src/."""
    select = languages.selector(languages.load())
    claimed = []
    for path in source.files(head, "."):
        lang = select(path)
        if lang is None:
            continue
        if lang.module_of(path, ".", "") is None:
            continue
        claimed.append(path)
    under_src = [path for path in claimed if path.startswith("src/")]
    outside = [path for path in claimed if not path.startswith("src/")]
    if under_src and not outside:
        return "src"
    return "."


def rules(repo: Path) -> Path | None:
    """The first well-known markdown file that holds an import-rules fence with at least one A -> B pair."""
    for name in RULES:
        path = repo / name
        if not _auto_file(repo, path):
            continue
        text = _read_auto(path)
        parsed = parse_rules(text)
        if parsed:
            return path
    return None


def notes(repo: Path) -> Path | None:
    path = repo / NOTES
    if not _auto_file(repo, path):
        return None
    _read_auto(path)
    return path


def coverage(repo: Path) -> list[Path]:
    """The newest known report that parses as Cobertura, Clover, or LCOV. A file of another format is left alone."""
    found: list[Path] = []
    for name in COVERAGE:
        path = repo / name
        if not _auto_file(repo, path):
            continue
        try:
            coverage_report.read(path, [])
        except ValueError:
            continue
        except OSError as e:
            raise ValueError(f"{path}: {e}") from None
        found.append(path)
    if not found:
        return []
    newest = max(found, key=lambda p: p.stat().st_mtime)
    return [newest]


def _merge_base(source: GitSource, base: str, head: str) -> str:
    return source.merge_base(base, head)


def _required_merge_base(source: GitSource, rev: str, head: str, label: str) -> str:
    if not source.has_rev(rev):
        raise ValueError(f"{label} is not a commit in this repository")
    try:
        return _merge_base(source, rev, head)
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or "").strip() or f"cannot take merge-base of {rev} and {head}"
        raise ValueError(f"{label}: {detail}") from None


def _inside(repo: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(repo.resolve())
        return True
    except (ValueError, OSError):
        return False


def _auto_file(repo: Path, path: Path) -> bool:
    """True when `path` is a readable file whose resolved location stays inside the repository."""
    try:
        if not path.is_file():
            return False
    except OSError:
        return False
    return _inside(repo, path)


def _read_auto(path: Path) -> str:
    try:
        return path.read_text()
    except OSError as e:
        raise ValueError(f"{path}: {e}") from None
