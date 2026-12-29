"""Shared JavaScript/TypeScript: a file is its path under the root, `index` is its directory, specifiers name modules.

Not a language: `_` keeps the registry out. `javascript.py` and `typescript.py` claim the suffixes.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Iterator

from . import _braces

ModuleId = tuple[str, ...]

DECL = (".d.ts", ".d.mts", ".d.cts")
# Longest first so `.tsx` / `.mts` are not read as `.ts` / `.js`.
STRIP = (".tsx", ".mts", ".cts", ".jsx", ".mjs", ".cjs", ".ts", ".js")
TYPE = re.compile(r"\b(?:class|interface|enum)[ \t]+([A-Za-z_$][\w$]*)")

# After comments are blanked. A from-clause cannot run into the next import/export or a semicolon.
FROM = re.compile(r"\b(?:import|export)\b(?:(?!\b(?:import|export)\b)[^;])*?\bfrom\s*['\"]([^'\"]+)['\"]")
SIDE = re.compile(r"\bimport\s*['\"]([^'\"]+)['\"]")
CALL = re.compile(r"\b(?:require|import)\s*\(\s*['\"]([^'\"]+)['\"]")


def blank_comments(source: str) -> str:
    """The source with `//` and `/* */` comments blanked, strings and line numbers kept."""
    out: list[str] = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if ch in "'\"":
            j = _quoted(source, i, ch)
            out.append(source[i:j])
            i = j
            continue
        if ch == "`":
            j = _quoted(source, i, "`")
            out.append(source[i:j])
            i = j
            continue
        if source.startswith("//", i):
            j = source.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
            continue
        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append(re.sub(r"[^\n]", " ", source[i:end]))
            i = end
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _quoted(source: str, i: int, quote: str) -> int:
    j, n = i + 1, len(source)
    while j < n:
        if source[j] == "\\":
            j += 2
            continue
        if source[j] == quote:
            return j + 1
        j += 1
    return n


def _strip_suffix(name: str) -> str:
    lower = name.lower()
    for ext in STRIP:
        if lower.endswith(ext):
            return name[: -len(ext)]
    return name


def _fold(parts: tuple[str, ...]) -> tuple[str, ...]:
    if not parts:
        return parts
    last = _strip_suffix(parts[-1])
    parts = parts[:-1] + (last,)
    if parts[-1] == "index" and len(parts) > 1:
        parts = parts[:-1]
    return parts


def _under_root(parts: tuple[str, ...], root: str) -> tuple[str, ...] | None:
    if root in ("", "."):
        return parts
    prefix = PurePosixPath(root).parts
    if parts[: len(prefix)] != prefix:
        return None
    return parts[len(prefix) :]


def module_of(path: str, root: str, suffixes: tuple[str, ...]) -> ModuleId | None:
    """Path under `root` with the suffix dropped; `index` is the directory, unless that would be empty."""
    if path.endswith(DECL) or not path.endswith(suffixes):
        return None
    rel = _under_root(PurePosixPath(path).parts, root)
    if not rel:
        return None
    return _fold(rel) or None


def _normalize(parts: list[str]) -> tuple[str, ...] | None:
    out: list[str] = []
    for part in parts:
        if part in ("", "."):
            continue
        if part == "..":
            if not out:
                return None
            out.pop()
            continue
        out.append(part)
    return tuple(out)


def _longest_suffix(parts: tuple[str, ...], known: set[ModuleId]) -> ModuleId | None:
    return next((parts[i:] for i in range(len(parts)) if parts[i:] in known), None)


def _longest_known(parts: ModuleId, known: set[ModuleId]) -> ModuleId | None:
    return next((parts[:i] for i in range(len(parts), 0, -1) if parts[:i] in known), None)


def resolve(importer: str, spec: str, known: set[ModuleId]) -> ModuleId | None:
    """The known module `spec` names from `importer`, or None when it is external or unresolved.

    Relative specifiers resolve from the importing file, then the longest suffix that is a known module
    (so `--root` can hide a prefix). A `.js` suffix on a TypeScript import is stripped. Bare specifiers
    are tried as a path under the same names; packages drop.
    """
    if not spec or spec.startswith(("node:", "data:", "http:", "https:", "/")):
        return None
    if spec.startswith("."):
        joined = _normalize(list(PurePosixPath(importer).parent.parts) + spec.split("/"))
        if not joined:
            return None
        return _longest_suffix(_fold(joined), known)
    parts = _fold(tuple(p for p in spec.split("/") if p and p != "."))
    return _longest_known(parts, known) if parts else None


# ponytail: regex on comment-blanked source, not a parser. Misses `import(expr)` / `require(expr)`, tsconfig
# `paths` and `baseUrl`, package.json `imports`/`exports`, and a specifier built at runtime. Upgrade path: a
# JS parser (tree-sitter, or the TypeScript compiler API) if reviews show misses.
def _string_spans(source: str) -> list[tuple[int, int]]:
    spans, i, n = [], 0, len(source)
    while i < n:
        if source[i] in "'\"`":
            j = _quoted(source, i, source[i])
            spans.append((i, j))
            i = j
            continue
        i += 1
    return spans


def specifiers(source: str) -> Iterator[tuple[str, int]]:
    """(specifier, line) for each ESM or CommonJS import the source names."""
    text = blank_comments(source)
    strings = _string_spans(text)
    seen: set[tuple[int, str]] = set()
    for pattern in (FROM, SIDE, CALL):
        for m in pattern.finditer(text):
            if any(start <= m.start() < end for start, end in strings):
                continue
            spec = m.group(1)
            line = text.count("\n", 0, m.start()) + 1
            key = (line, spec)
            if key not in seen:
                seen.add(key)
                yield spec, line


def imports(path: str, source: str, known: set[ModuleId]) -> Iterator[tuple[ModuleId, int]]:
    for spec, line in specifiers(source):
        if (hit := resolve(path, spec, known)) is not None:
            yield hit, line


def classes(source: str) -> list[tuple[str, int, int]]:
    return _braces.ranges(blank_comments(source), TYPE)
