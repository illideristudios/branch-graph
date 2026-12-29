"""The feature-site examples: each language's before/after tree draws the graph the site claims."""

from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "lib"))

SPEC = importlib.util.spec_from_file_location("example_build", ROOT / "examples" / "build.py")
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)


class ExampleBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.site = Path(cls.tmp.name)
        with redirect_stdout(io.StringIO()):
            cls.built = {row["id"]: row for row in build.build_all(cls.site)}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_example_ships_a_page_and_a_summary(self):
        names = [p.name for p in build.examples()]
        self.assertEqual(names, ["ferry", "notebook", "shop", "storefront"])
        index = json.loads((self.site / "index.json").read_text())
        self.assertEqual([row["id"] for row in index], names)
        for name in names:
            self.assertTrue((self.site / name / "page.html").is_file(), name)
            self.assertTrue((self.site / name / "page.mmd").is_file(), name)
            self.assertTrue((self.site / name / "summary.json").is_file(), name)

    def test_each_example_matches_its_expected_summary(self):
        for example in build.examples():
            meta = json.loads((example / "example.json").read_text())
            summary = self.built[example.name]["summary"]
            expect = meta["expect"]
            self.assertEqual(summary["nodes"], expect["nodes"], example.name)
            self.assertEqual(summary["drift"], expect["drift"], example.name)
            added = [{"src": e["src"], "dst": e["dst"], "verdict": e["verdict"]} for e in summary["edges"]["added"]]
            self.assertEqual(added, expect["edges_added"], example.name)

    def test_the_page_uses_the_example_title(self):
        for example in build.examples():
            meta = json.loads((example / "example.json").read_text())
            page = (self.site / example.name / "page.html").read_text()
            self.assertIn(f"<title>{meta['title']}</title>", page)
            self.assertIn("drift", page)

    def test_each_example_page_shows_diff_coverage(self):
        for example in build.examples():
            self.assertTrue((example / "coverage.lcov").is_file(), example.name)
            page = (self.site / example.name / "page.html").read_text()
            metrics = page[page.find('<section id="metrics">'):]
            self.assertIn("coverage.lcov", metrics)
            rows = re.findall(r"<tr><td>.*?</tr>", metrics)
            self.assertTrue(rows, example.name)
            for row in rows:
                cells = re.findall(r'<td class="num[^"]*">(.*?)</td>', row)
                self.assertRegex(cells[-1], r"^\d+%$", f"{example.name}: {row}")

    def test_the_shop_page_expands_web_py_past_the_hunk(self):
        page = (self.site / "shop" / "page.html").read_text()
        block = re.search(r'<div class="file" id="f\d+"><button[^>]*>shop/web\.py.*?</div>', page, re.S)
        self.assertIsNotNone(block)
        hunks = re.search(r'<pre class="diff hunks">(.*?)</pre>', block.group(0), re.S).group(1)
        full = re.search(r'<pre class="diff full">(.*?)</pre>', block.group(0), re.S).group(1)
        # The change is at the bottom of the file; the catalog import sits above the hunk's context.
        self.assertNotIn('data-n="1"', hunks)
        self.assertIn('data-n="1"', full)
        self.assertIn('<span class="kw">from</span> shop.catalog', full)
        self.assertIn('aria-expanded="false"', block.group(0))

    def test_a_rebuild_keeps_the_same_commit_shas(self):
        with tempfile.TemporaryDirectory() as tmp:
            with redirect_stdout(io.StringIO()):
                again = {row["id"]: row["summary"] for row in build.build_all(Path(tmp))}
        for name, row in self.built.items():
            self.assertEqual(again[name]["base"], row["summary"]["base"], name)
            self.assertEqual(again[name]["head"], row["summary"]["head"], name)


if __name__ == "__main__":
    unittest.main()
