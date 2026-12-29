"""TypeScript: a file is its path under the root, and ESM/CJS specifiers name modules.

`.ts`, `.tsx`, `.mts` and `.cts` ship here. Declaration files (`.d.ts` and friends) are not modules.
Resolution matches JavaScript: relative specifiers, `index` as the directory, a written `.js` suffix stripped.
"""

from __future__ import annotations

from typing import Iterator

from . import _js

ModuleId = tuple[str, ...]

SUFFIXES = (".ts", ".tsx", ".mts", ".cts")


class TypeScriptModule:
    name = "typescript"

    def claims(self, path: str) -> bool:
        return path.endswith(SUFFIXES)

    def module_of(self, path: str, root: str, source: str = "") -> ModuleId | None:
        return _js.module_of(path, root, SUFFIXES)

    def imports(self, path: str, module: ModuleId, source: str, known: set[ModuleId]) -> Iterator[tuple[ModuleId, int]]:
        return _js.imports(path, source, known)

    def classes(self, source: str) -> list[tuple[str, int, int]]:
        return _js.classes(source)


MODULE = TypeScriptModule()
