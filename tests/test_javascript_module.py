"""The JavaScript language module: path modules, ESM and CommonJS specifiers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))

from branch_graph.languages.javascript import MODULE as js  # noqa: E402

KNOWN = {("a",), ("b",), ("pkg",), ("pkg", "x"), ("pkg", "sub"), ("pkg", "sub", "deep"), ("app", "cart")}


def imports(path, source):
    return list(js.imports(path, js.module_of(path, "."), source, KNOWN))


class ModuleOfTest(unittest.TestCase):
    def test_paths_under_root(self):
        self.assertEqual(js.module_of("src/app/web.js", "src"), ("app", "web"))
        self.assertEqual(js.module_of("src/app/web.jsx", "."), ("src", "app", "web"))
        self.assertEqual(js.module_of("pkg/index.js", "."), ("pkg",))
        self.assertEqual(js.module_of("index.js", "."), ("index",))

    def test_claims_javascript_suffixes_only(self):
        for path in ("a.js", "a.jsx", "a.mjs", "a.cjs"):
            self.assertTrue(js.claims(path), path)
        for path in ("a.ts", "a.tsx", "a.py", "a.json"):
            self.assertFalse(js.claims(path), path)


class ImportsTest(unittest.TestCase):
    def test_esm_from_with_its_line(self):
        self.assertEqual(imports("a.js", "import os from 'os'\n\nimport b from './b'\n"), [(("b",), 3)])

    def test_side_effect_require_and_dynamic_import(self):
        src = "import './b'\nconst x = require('./pkg/x')\nawait import('./pkg/sub')\n"
        self.assertEqual(imports("a.js", src), [(("b",), 1), (("pkg", "x"), 2), (("pkg", "sub"), 3)])

    def test_export_from_and_type_import(self):
        src = "export { n } from './b'\nexport * from './pkg'\n"
        self.assertEqual(imports("a.js", src), [(("b",), 1), (("pkg",), 2)])

    def test_relative_parent_and_js_suffix(self):
        self.assertEqual(imports("pkg/sub/deep.js", "import x from '../x.js'\nimport y from '../../b.js'\n"),
                         [(("pkg", "x"), 1), (("b",), 2)])

    def test_index_directory_import(self):
        self.assertEqual(imports("a.js", "import p from './pkg'\n"), [(("pkg",), 1)])

    def test_root_prefix_still_resolves(self):
        known = {("app", "cart"), ("app", "web")}
        got = list(js.imports("src/app/web.js", ("app", "web"), "import c from './cart'\n", known))
        self.assertEqual(got, [(("app", "cart"), 1)])

    def test_bare_path_under_root_and_third_party_dropped(self):
        self.assertEqual(imports("a.js", "import c from 'app/cart'\nimport r from 'react'\n"), [(("app", "cart"), 1)])

    def test_comments_are_not_imports(self):
        src = "// import b from './b'\n/* import b from './b' */\nconst s = 'import b from \"./b\"'\n"
        self.assertEqual(imports("a.js", src), [])

    def test_multiline_named_import(self):
        src = "import {\n  n,\n} from './b'\n"
        self.assertEqual(imports("a.js", src), [(("b",), 1)])


if __name__ == "__main__":
    unittest.main()
