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
        self.assertEqual(names, ["ferry", "notebook", "planner", "shop", "storefront"])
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
            self.assertNotIn("Click an arrow to open the line", page)
            self.assertNotIn("Dashed boxes list", page)

    def test_each_example_page_shows_diff_coverage(self):
        for example in build.examples():
            self.assertTrue((example / "coverage.lcov").is_file(), example.name)
            page = (self.site / example.name / "page.html").read_text()
            metrics = page[page.find('<section id="metrics">'):]
            self.assertNotIn("lizard:", metrics)
            self.assertNotIn("radon:", metrics)
            self.assertNotIn("coverage.lcov", metrics)
            rows = re.findall(r"<tr><td>.*?</tr>", metrics)
            self.assertTrue(rows, example.name)
            for row in rows:
                cells = re.findall(r'<td class="num[^"]*">(.*?)</td>', row)
                # A removed function has no lines in the head revision to cover.
                expected = r"^—$" if 'class="pill removed"' in row else r"^\d+%$"
                self.assertRegex(cells[-1], expected, f"{example.name}: {row}")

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

    def test_the_shop_catalog_module_expands_to_its_code(self):
        page = (self.site / "shop" / "page.html").read_text()
        panel = re.search(r'<details id="n-\d+"><summary><span class="mono">shop\.catalog</span>.*?</details>', page, re.S)
        self.assertIsNotNone(panel)
        self.assertNotIn("No changes in this module", panel.group(0))
        block = re.search(r'<div class="file" id="f\d+"><button[^>]*>shop/catalog\.py.*?</div>', panel.group(0), re.S)
        self.assertIsNotNone(block)
        self.assertIn(">show<", block.group(0))
        self.assertIn("PRODUCTS", block.group(0))
        self.assertNotIn('class="diff hunks"', block.group(0))

    def test_the_planner_store_is_one_module_across_js_and_ts(self):
        nodes = self.built["planner"]["summary"]["nodes"]
        self.assertIn("store", nodes["changed"])
        page = (self.site / "planner" / "page.html").read_text()
        panel = re.search(r'<details id="n-\d+"><summary><span class="mono">store</span>.*?</details>', page, re.S).group(0)
        self.assertIn("src/store.js", panel)
        self.assertIn("src/store.ts", panel)
        self.assertIn('<span class="kw">import</span>', panel)

    def test_the_site_has_a_tab_and_a_panel_for_every_example(self):
        site = (ROOT / "site" / "index.html").read_text()
        for example in build.examples():
            self.assertRegex(site, rf'role="tab"[^>]*data-example="{example.name}"')
            self.assertIn(f'<article class="example" data-example="{example.name}"', site)
            self.assertIn(f'src="examples/{example.name}/page.html"', site)
            self.assertTrue((ROOT / "site" / "img" / f"{example.name}.png").is_file(), example.name)

    def test_the_readme_and_site_explain_use_with_existing_tools_and_agents(self):
        readme = (ROOT / "README.md").read_text()
        site = (ROOT / "site" / "index.html").read_text()
        for text in (readme, site):
            self.assertIn("illideristudios/branch-graph", text)
            self.assertIn("bin/branch-graph", text)
            self.assertIn("skills/branch-graph/SKILL.md", text)
            self.assertIn("SKILL.md", text)
            self.assertIn("--repo", text)
            self.assertIn("--coverage", text)
            self.assertIn("--fail-on-drift", text)
            self.assertIn("claude plugin install", text)
            self.assertIn(".agents/skills/", text)
            self.assertIn("branch-graph-notes.json", text)
            self.assertIn("ARCHITECTURE.md", text)
            self.assertIn("COMMIT_SHA", text)
            self.assertNotIn("illideristudios/branch-graph@main", text)
            self.assertIn("fetch-depth: 0", text)
        self.assertNotIn("locriani/branch-graph", readme)
        self.assertIn("ci/github.yml", readme)
        self.assertIn("ci/gitlab.yml", readme)
        self.assertIn("action.yml", readme)
        self.assertIn('id="use"', site)
        self.assertIn('id="agents"', site)
        self.assertIn('href="#use"', site)
        self.assertIn('href="#agents"', site)
        skill = (ROOT / "skills" / "branch-graph" / "SKILL.md").read_text()
        self.assertIn("branch-graph-notes.json", skill)
        self.assertNotIn("Publish", skill)
        self.assertNotIn("publishing", skill)
        self.assertNotIn("Publish the page", skill)
        self.assertNotIn("mermaid-check.py", skill)

    def test_a_rebuild_keeps_the_same_commit_shas(self):
        with tempfile.TemporaryDirectory() as tmp:
            with redirect_stdout(io.StringIO()):
                again = {row["id"]: row["summary"] for row in build.build_all(Path(tmp))}
        for name, row in self.built.items():
            self.assertEqual(again[name]["base"], row["summary"]["base"], name)
            self.assertEqual(again[name]["head"], row["summary"]["head"], name)


if __name__ == "__main__":
    unittest.main()
