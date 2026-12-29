"""The JavaScript language module: path modules, ESM and CommonJS specifiers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))

from branch_graph.languages import _js  # noqa: E402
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

    def test_every_suffix_and_an_explicit_index(self):
        for path in ("a.js", "a.jsx", "a.mjs", "a.cjs"):
            self.assertEqual(imports(path, "import './b.mjs'\nrequire('./pkg/index.js')\n"), [(("b",), 1), (("pkg",), 2)], path)

    def test_a_missing_file_is_no_edge_never_a_near_one(self):
        # Neither the root's own b nor the package's index is what these name.
        for path, module in (("app/web.js", ("app", "web")), ("src/app/web.js", ("app", "web"))):
            self.assertEqual(list(js.imports(path, module, "import './b'\n", KNOWN)), [], path)
        self.assertEqual(imports("a.js", "import 'pkg/nope'\nimport './pkg/nope'\nimport '../b'\n"), [])

    def test_index_files_resolve_from_their_directory_under_any_root(self):
        known = {("index",), ("pkg",), ("pkg", "x")}
        for prefix in ("", "src/"):
            got = list(js.imports(f"{prefix}pkg/index.js", ("pkg",), "import './x'\nimport '..'\n", known))
            self.assertEqual(got, [(("pkg", "x"), 1), (("index",), 2)], prefix)
            got = list(js.imports(f"{prefix}index.js", ("index",), "import './pkg'\n", known))
            self.assertEqual(got, [(("pkg",), 1)], prefix)

    def test_a_single_name_is_a_package_even_beside_a_file_of_that_name(self):
        self.assertEqual(imports("a.js", "import b from 'b'\n"), [])

    def test_edges_come_in_source_order(self):
        self.assertEqual(imports("a.js", "const b = require('./b')\nexport { n } from './b'\n"), [(("b",), 1), (("b",), 2)])


class ScannerTest(unittest.TestCase):
    """What could hide an import from the scanner, or look like one."""

    def specs(self, source):
        masked = _js.mask(source)
        self.assertEqual([len(s) for s in masked.split("\n")], [len(s) for s in source.split("\n")])
        return list(_js.specifiers(source))

    def test_an_import_after_a_quote_in_a_regex_or_jsx_text(self):
        for line in ("s.replace(/\"/g, '')", "s.replace(/'/g, '')", "x = /[/'`]/", "if (x) /`/.test(x)", "return /`/",
                     "const p = <p>don't</p>", "const n = a / b / c", "const t = `it's ${a ? `\"` : '}'} \\``", "const e = <br />"):
            for stmt in ("export { n } from './b'", "require('./b')", "import('./b')"):
                self.assertEqual(self.specs(f"{line}\n{stmt}\n"), [("./b", 2)], line)

    def test_calls(self):
        src = "x = {...require('./b')}\nimport(/* chunk: 'c' */ `./c`)\ny = `${require('./d')}`\nimport('./e', {})\n"
        self.assertEqual(self.specs(src), [("./b", 1), ("./c", 2), ("./d", 3), ("./e", 4)])

    def test_not_imports(self):
        for src in ("foo.require('./b')", "module.import('./b')", "x = <div>import b from './b'</div>", "x = /import '.b'/",
                    "import(`./${x}`)", "import('./' + x)", "require(x)", "export const from = './b'", "x = `import './b'`",
                    "import.meta.url", "`\nimport './b'\n`"):
            self.assertEqual(self.specs(src + "\n"), [], src)

    def test_static_forms_without_semicolons_keep_their_own_lines(self):
        src = "import './a'\nimport b, { c as d } from './b'\nimport * as e from './e'\nexport * as f from './f'\nimport{g}from'./g'\n"
        self.assertEqual(self.specs(src), [("./a", 1), ("./b", 2), ("./e", 3), ("./f", 4), ("./g", 5)])


if __name__ == "__main__":
    unittest.main()
