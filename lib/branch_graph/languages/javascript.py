"""JavaScript: a file is its path under the root, and ESM/CJS specifiers name modules.

`.js`, `.jsx`, `.mjs` and `.cjs` ship here. TypeScript is `typescript.py`. `index` is its directory, the way
`__init__.py` is a Python package. Relative specifiers resolve from the importing file; a `.js` suffix is
stripped so `./cart.js` still names `cart.ts`. Bare specifiers are a path under the root or an external package.
"""

from __future__ import annotations

from typing import Iterator

from . import _js

ModuleId = tuple[str, ...]

SUFFIXES = (".js", ".jsx", ".mjs", ".cjs")


class JavaScriptModule:
    name = "javascript"

    def claims(self, path: str) -> bool:
        return path.endswith(SUFFIXES)

    def module_of(self, path: str, root: str, source: str = "") -> ModuleId | None:
        return _js.module_of(path, root, SUFFIXES)

    def imports(self, path: str, module: ModuleId, source: str, known: set[ModuleId]) -> Iterator[tuple[ModuleId, int]]:
        return _js.imports(path, source, known)

    def classes(self, source: str) -> list[tuple[str, int, int]]:
        return _js.classes(source)


MODULE = JavaScriptModule()
