"""The TypeScript language module: path modules, type imports, declaration files skipped."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))

from branch_graph.languages.typescript import MODULE as ts  # noqa: E402

KNOWN = {("a",), ("b",), ("pkg",), ("pkg", "x"), ("cart",)}


def imports(path, source):
    return list(ts.imports(path, ts.module_of(path, "."), source, KNOWN))


class ModuleOfTest(unittest.TestCase):
    def test_paths_under_root(self):
        self.assertEqual(ts.module_of("src/app/web.ts", "src"), ("app", "web"))
        self.assertEqual(ts.module_of("src/app/web.tsx", "."), ("src", "app", "web"))
        self.assertEqual(ts.module_of("pkg/index.ts", "."), ("pkg",))
        self.assertEqual(ts.module_of("cli.mts", "."), ("cli",))

    def test_declaration_files_are_not_modules(self):
        self.assertTrue(ts.claims("types/cart.d.ts"))
        self.assertIsNone(ts.module_of("types/cart.d.ts", "."))
        self.assertIsNone(ts.module_of("cart.d.mts", "."))

    def test_claims_typescript_suffixes_only(self):
        for path in ("a.ts", "a.tsx", "a.mts", "a.cts"):
            self.assertTrue(ts.claims(path), path)
        for path in ("a.js", "a.jsx", "a.py"):
            self.assertFalse(ts.claims(path), path)


class ImportsTest(unittest.TestCase):
    def test_type_import_and_js_suffix(self):
        src = "import type { Cart } from './cart.js'\nimport { n } from './b'\n"
        self.assertEqual(imports("a.ts", src), [(("cart",), 1), (("b",), 2)])

    def test_export_type_from(self):
        self.assertEqual(imports("a.ts", "export type { Cart } from './cart'\n"), [(("cart",), 1)])

    def test_javascript_file_can_be_named_from_typescript(self):
        # Resolution is by module id, so a .ts importer reaches a .js module of the same path name.
        self.assertEqual(imports("web.ts", "import b from './b.js'\n"), [(("b",), 1)])

    def test_third_party_dropped(self):
        self.assertEqual(imports("a.ts", "import React from 'react'\n"), [])


if __name__ == "__main__":
    unittest.main()
