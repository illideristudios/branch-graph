"""Swift: a file's module is its target, and `import` lines name targets directly.

The target is the directory under `Sources/` or `Tests/` (SwiftPM), else the first directory under the root (an Xcode
target folder). Every file of a target is one module: Swift files in a target never import each other.

A repository with one `Package.swift` keeps those target names. With several packages, the module is the package plus
the target, so two packages can both have a target named `Core`. An import prefers a target in the same package, then a
target name that is unique in the repository.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import PurePosixPath
from typing import Iterator

from . import _braces

ModuleId = tuple[str, ...]

TYPE = re.compile(r"\b(?:class|struct|enum|extension|actor|protocol)[ \t]+(?!func\b|var\b|let\b)([A-Za-z_][\w.]*)")
IMPORT = re.compile(
    r"^[ \t]*(?:(?:@\w+(?:\([^)\n]*\))?|public|package|internal|fileprivate|private)[ \t]+)*"
    r"import[ \t]+(?:(?:typealias|struct|class|enum|protocol|let|var|func)[ \t]+)?(\w+)",
    re.M,
)
PACKAGE_NAME = re.compile(r'\bname:\s*"([^"]+)"')


def _package_root(manifest: str) -> str:
    parent = str(PurePosixPath(manifest).parent)
    return "." if parent in ("", ".") else parent


def _labels(manifests: dict[str, str]) -> dict[str, str]:
    """Package directory -> the name drawn for it. The Package.swift name wins; a repeated name keeps the path."""
    raw = {}
    for path, text in manifests.items():
        root = _package_root(path)
        found = PACKAGE_NAME.search(text)
        if found:
            raw[root] = found.group(1)
        elif root == ".":
            raw[root] = "Package"
        else:
            raw[root] = PurePosixPath(root).name
    counts = Counter(raw.values())
    return {
        root: label if counts[label] == 1 else ("Package" if root == "." else root.replace("/", "."))
        for root, label in raw.items()
    }


class SwiftModule:
    name = "swift"
    manifest = "Package.swift"

    def __init__(self, packages: dict[str, str] | None = None):
        # Package directory -> drawn name. Empty until configured(); one package keeps bare target names.
        self.packages = packages or {}

    def configured(self, manifests: dict[str, str]) -> SwiftModule:
        return SwiftModule(_labels(manifests))

    def claims(self, path: str) -> bool:
        return path.endswith(".swift")

    def _owner(self, path: str) -> str | None:
        """The nearest package directory that contains `path`, if any package was read."""
        nested = [root for root in self.packages if root != "." and (path == root or path.startswith(root + "/"))]
        if nested:
            return max(nested, key=len)
        return "." if "." in self.packages else None

    # ponytail: directory layout, not a target's custom `path:` in Package.swift. Upgrade path: read those paths from
    # the manifest, or `swift package describe --type json`.
    def module_of(self, path: str, root: str, source: str = "") -> ModuleId | None:
        p = PurePosixPath(path)
        if p.name == "Package.swift" or p.name.startswith("Package@swift-"):
            return None
        owner = self._owner(path)
        local = path if owner in (None, ".") else path[len(owner) + 1 :]
        target = _target(local, root if owner is None else ".")
        if target is None:
            return None
        if len(self.packages) > 1 and owner is not None:
            return (self.packages[owner],) + target
        return target

    def imports(self, path: str, module: ModuleId, source: str, known: set[ModuleId]) -> Iterator[tuple[ModuleId, int]]:
        for m in IMPORT.finditer(source):
            target = self._resolve(module, m.group(1), known)
            if target is not None:
                yield target, source.count("\n", 0, m.start()) + 1

    def _resolve(self, module: ModuleId, name: str, known: set[ModuleId]) -> ModuleId | None:
        if (name,) in known:
            return (name,)
        if len(module) > 1 and (module[0], name) in known:
            return (module[0], name)
        hits = [candidate for candidate in known if candidate[-1] == name]
        return hits[0] if len(hits) == 1 else None

    def classes(self, source: str) -> list[tuple[str, int, int]]:
        return _braces.ranges(source, TYPE)


def _target(path: str, root: str) -> ModuleId | None:
    p = PurePosixPath(path)
    for i, part in enumerate(p.parts[:-2]):
        if part in ("Sources", "Tests"):
            return (p.parts[i + 1],)
    rel = p.relative_to(root) if root not in ("", ".") else p
    if not rel.parts:
        return None
    return rel.parts[:1] if len(rel.parts) > 1 else (rel.stem,)


MODULE = SwiftModule()
