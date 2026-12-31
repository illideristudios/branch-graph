"""RevisionSource over git: every read is `git ls-tree` / `git show` / `git diff`, never a checkout."""

from __future__ import annotations

import re
import subprocess

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

_END_OF_OPTIONS: bool | None = None


def _git_supports_end_of_options() -> bool:
    global _END_OF_OPTIONS
    if _END_OF_OPTIONS is None:
        help_text = subprocess.run(["git", "rev-parse", "-h"], capture_output=True, text=True, errors="replace")
        _END_OF_OPTIONS = "--end-of-options" in (help_text.stdout + help_text.stderr)
    return _END_OF_OPTIONS


def _checked_rev(rev: str) -> str:
    """A revision that git will not read as an option. Leading '-' is rejected when --end-of-options is missing."""
    if not _git_supports_end_of_options() and rev.startswith("-"):
        raise ValueError(f"revision {rev!r} starts with '-', which this git cannot pass safely")
    return rev


class GitSource:
    def __init__(self, repo: str):
        self.repo = repo
        self.repo = self._git("rev-parse", "--show-toplevel").strip()

    def _git(self, *args: str) -> str:
        """`core.quotePath=false` keeps non-ASCII names readable in diff headers; path lists use `-z` besides."""
        return subprocess.run(["git", "-C", self.repo, "-c", "core.quotePath=false", *args], check=True, capture_output=True, text=True,
                              errors="replace").stdout

    def _rev_args(self, *revs: str) -> tuple[str, ...]:
        checked = tuple(_checked_rev(rev) for rev in revs)
        return ("--end-of-options", *checked) if _git_supports_end_of_options() else checked

    def merge_base(self, a: str, b: str) -> str:
        return self._git("merge-base", *self._rev_args(a, b)).strip()

    def has_rev(self, rev: str) -> bool:
        if not rev:
            return False
        try:
            checked = _checked_rev(rev)
        except ValueError:
            return False
        args = ["git", "-C", self.repo, "rev-parse", "--verify", "--quiet"]
        if _git_supports_end_of_options():
            args.append("--end-of-options")
        args.append(f"{checked}^{{commit}}")
        return subprocess.run(args, capture_output=True).returncode == 0

    def resolve(self, rev: str) -> str:
        """The commit SHA for `rev`, or ValueError when it is missing or not a commit."""
        if not self.has_rev(rev):
            raise ValueError(f"{rev} is not a commit in this repository")
        return self.rev(rev)

    def short(self, rev: str) -> str:
        return self._git("rev-parse", "--short", *self._rev_args(rev)).strip()

    def rev(self, rev: str) -> str:
        checked = _checked_rev(rev)
        args = ["rev-parse", "--verify"]
        if _git_supports_end_of_options():
            args.append("--end-of-options")
        args.append(f"{checked}^{{commit}}")
        return self._git(*args).strip()

    def files(self, rev: str, root: str) -> list[str]:
        return [p for p in self._git("ls-tree", "-r", "-z", "--name-only", *self._rev_args(rev), "--", root).split("\0") if p]

    def read_all(self, rev: str, paths: list[str]) -> dict[str, str]:
        """One `git cat-file --batch` for all of them: a `git show` each costs ~17 ms, which is minutes on a PHP tree.
        A path with no blob at `rev` reads as empty."""
        if not paths:
            return {}
        checked = _checked_rev(rev)
        request = "".join(f"{checked}:{p}\n" for p in paths).encode()
        data = subprocess.run(["git", "-C", self.repo, "cat-file", "--batch"], input=request, check=True, capture_output=True).stdout
        out, pos = {}, 0
        for path in paths:
            eol = data.index(b"\n", pos)
            header = data[pos:eol].split()
            if header[-1] == b"missing":
                out[path], pos = "", eol + 1
            else:
                start = eol + 1
                size = int(header[2])
                out[path], pos = data[start : start + size].decode(errors="replace"), start + size + 1
        return out

    def numstat(self, base: str, head: str, root: str) -> dict[str, tuple[int, int] | None]:
        """None for a binary file: git prints `-` for its counts."""
        out = {}
        for record in filter(None, self._git("diff", "--no-renames", "--numstat", "-z", *self._rev_args(base, head), "--", root).split("\0")):
            plus, minus, path = record.split("\t", 2)
            out[path] = None if plus == "-" else (int(plus), int(minus))
        return out

    def hunks(self, base: str, head: str, paths: list[str]) -> str:
        return self._git("diff", "--no-renames", *self._rev_args(base, head), "--", *paths) if paths else ""

    def changed_lines(self, base: str, head: str, root: str) -> dict[str, tuple[set[int], set[int]]]:
        """{path: (base lines removed or changed, head lines added or changed)}, from a zero-context diff."""
        out: dict[str, tuple[set[int], set[int]]] = {}
        lines = None
        for line in self._git("diff", "--no-renames", "-U0", *self._rev_args(base, head), "--", root).splitlines():
            if line.startswith("diff --git a/"):
                both = line[len("diff --git a/"):]
                lines = out.setdefault(both[: (len(both) - 3) // 2], (set(), set()))
            elif lines is not None and (h := HUNK.match(line)):
                a, b, c, d = int(h[1]), int(h[2] or 1), int(h[3]), int(h[4] or 1)
                lines[0].update(range(a, a + b))
                lines[1].update(range(c, c + d))
        return out

    def remote_default(self) -> str | None:
        """The remote default branch as `origin/<name>`, or origin/HEAD when that symbolic ref exists."""
        proc = subprocess.run(
            ["git", "-C", self.repo, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"],
            capture_output=True, text=True, errors="replace",
        )
        if proc.returncode == 0:
            ref = proc.stdout.strip()
            prefix = "refs/remotes/"
            if ref.startswith(prefix):
                return ref[len(prefix):]
            return ref
        return "origin/HEAD" if self.has_rev("origin/HEAD") else None
