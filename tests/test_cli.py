"""End to end: `branch-graph` on a throwaway git repo, no checkout of either revision."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN = HERE.parent / "bin" / "branch-graph"


def git(repo, *args):
    subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)


def commit(repo, files, msg):
    for name, text in files.items():
        Path(repo, name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name, "repo")
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        commit(self.repo, {"a.py": "import b\n", "b.py": "X = 1\n"}, "base")
        git(self.repo, "tag", "base")
        commit(self.repo, {"c.py": "import os\nimport a\nimport b\n", "b.py": "X = 2\nY = '<x>'\n"}, "head")
        self.out = Path(self.tmp.name, "page.html")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra):
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect", *extra]
        return subprocess.run(argv, capture_output=True, text=True, check=True).stdout

    def test_summary_and_new_edges(self):
        lines = self.run_cli().splitlines()
        self.assertEqual(lines[0], "nodes +1 −0 ~1 edges +2 −0 drift=0")
        self.assertEqual(sorted(lines[1:]), ["c -> a  c.py:2  no rules", "c -> b  c.py:3  no rules"])

    def test_title_names_the_page(self):
        self.run_cli("--title", "shop review")
        page = self.out.read_text()
        self.assertIn("<title>shop review</title>", page)
        self.assertIn("<h1>shop review</h1>", page)
        self.assertIn("Drawing the module graph", page)
        self.assertIn('name="viewport"', page)
        self.assertTrue(page.lstrip().lower().startswith("<!doctype html>"))

    def test_page_links_every_node_to_its_hunks(self):
        self.run_cli()
        page = self.out.read_text()
        mmd = self.out.with_suffix(".mmd").read_text()
        hrefs = set(re.findall(r'click \S+ href "#(n-\d+)"', mmd))
        self.assertEqual(len(hrefs), 3)
        for anchor in hrefs:
            self.assertIn(f'<details id="{anchor}"', page)
        self.assertIn("&#x27;&lt;x&gt;&#x27;", page)
        self.assertIn('<span class="str">&#x27;&lt;x&gt;&#x27;</span>', page)
        self.assertIn("securityLevel", page)

    def panel(self, page, module):
        m = re.search(rf'<details id="(n-\d+)"><summary><span class="mono">{re.escape(module)}</span>.*?</details>', page, re.S)
        self.assertIsNotNone(m, module)
        return m.group(1), m.group(0)

    def test_new_edge_links_to_the_line_that_created_it(self):
        self.run_cli()
        page = self.out.read_text()
        anchor = re.search(r'href="#([\w-]+)"[^>]*>c\.py:2<', page).group(1)
        self.assertRegex(page, rf'id="{anchor}"[^>]*>.*?<span class="kw">import</span> a</span>')

    def test_diff_is_split_per_file_with_line_numbers(self):
        self.run_cli()
        _, b = self.panel(self.out.read_text(), "b")
        self.assertIn("b.py", b)
        self.assertRegex(b, r'<span class="l add"[^>]*><i></i><i>2</i>\+')
        self.assertIn('<span class="ty">Y</span> = ', b)
        self.assertRegex(b, r'<span class="l del"[^>]*><i>1</i><i></i>-')
        self.assertIn('<span class="ty">X</span> = <span class="num">1</span>', b)
        self.assertIn('aria-expanded="false"', b)
        self.assertIn('<pre class="diff full">', b)

    def test_panel_lists_connections_both_ways(self):
        self.run_cli()
        page = self.out.read_text()
        a_id, a = self.panel(page, "a")
        b_id, _ = self.panel(page, "b")
        c_id, c = self.panel(page, "c")
        self.assertIn(f'href="#{a_id}"', c)
        self.assertIn(f'href="#{b_id}"', c)
        self.assertIn(f'href="#{c_id}"', a)
        self.assertIn("Imported by", a)

    def test_every_drawn_edge_has_a_target_on_the_page(self):
        self.run_cli()
        page = self.out.read_text()
        mmd = self.out.with_suffix(".mmd").read_text()
        data = json.loads(re.search(r'<script type="application/json" id="bg-data">(.*?)</script>', page, re.S).group(1))
        self.assertEqual(len(data["links"]), len(re.findall(r" (?:-->|==>|-\.->) ", mmd)))
        for link in data["links"]:
            self.assertIn(f'id="{link["href"]}"', page)
            self.assertIn(" -> ", link["title"])

    def test_colors_override_the_page_and_the_diagram_follows(self):
        colors = Path(self.tmp.name, "colors.json")
        colors.write_text('{"light": {"add": "#00aa55"}, "dark": {"bg": "#000000"}}')
        self.run_cli("--colors", str(colors))
        page = self.out.read_text()
        self.assertIn("--add: #00aa55;", page)
        self.assertIn("--bg: #000000;", page)
        self.assertIn(".node.added rect { fill: var(--add-bg) !important; stroke: var(--add) !important; }", page)
        self.assertNotRegex(self.out.with_suffix(".mmd").read_text(), r"#[0-9a-f]{3,6}\b|var\(")

    def test_bad_colors_file_is_a_usage_error(self):
        colors = Path(self.tmp.name, "colors.json")
        colors.write_text('{"light": {"grene": "#0f0"}}')
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect", "--colors", str(colors)]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("unknown token 'grene'", run.stderr)

    def test_coverage_report_gives_diff_coverage_per_module(self):
        lcov = Path(self.tmp.name, "lcov.info")
        lcov.write_text(f"SF:{self.repo}/b.py\nDA:1,1\nDA:2,0\nend_of_record\nSF:c.py\nDA:1,1\nDA:2,1\nDA:3,1\nend_of_record\n")
        self.run_cli("--coverage", str(lcov))
        page = self.out.read_text()
        metrics = re.search(r'<section id="metrics">.*?</section>', page, re.S).group(0)
        self.assertRegex(metrics, r'>b</a>.*?50%')
        self.assertRegex(metrics, r'>c</a>.*?100%')
        self.assertNotIn("lcov.info", metrics)
        self.assertNotIn("lizard:", metrics)

    def test_a_bad_coverage_report_is_a_usage_error(self):
        bad = Path(self.tmp.name, "cov.txt")
        bad.write_text("nothing here\n")
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect", "--coverage", str(bad)]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("not a Cobertura, Clover or LCOV", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    def test_an_oversized_coverage_report_is_a_usage_error(self):
        sys.path.insert(0, str(HERE.parent / "lib"))
        from branch_graph import coverage_report
        big = Path(self.tmp.name, "coverage.xml")
        with big.open("wb") as handle:
            handle.truncate(coverage_report.MAX_REPORT_BYTES + 1)
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect", "--coverage", str(big)]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("larger than", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    def test_a_coverage_report_with_a_dtd_is_a_usage_error(self):
        dtd = Path(self.tmp.name, "coverage.xml")
        dtd.write_text(
            '<?xml version="1.0"?>\n<!DOCTYPE coverage [<!ENTITY x "b.py">]>\n'
            '<coverage><packages><package><classes>'
            '<class filename="&x;"><lines><line number="1" hits="1"/></lines></class>'
            "</classes></package></packages></coverage>\n"
        )
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect", "--coverage", str(dtd)]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("DOCTYPE or ENTITY", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    @unittest.skipUnless(importlib.util.find_spec("lizard"), "lizard not installed")
    def test_touched_functions_with_complexity_before_and_after(self):
        commit(self.repo, {"b.py": "X = 2\nY = '<x>'\n\ndef pick(a):\n    if a:\n        return 1\n    return 2\n"}, "more")
        self.run_cli()
        _, b = self.panel(self.out.read_text(), "b")
        self.assertRegex(b, r'<td[^>]*>.*pick.*</td><td[^>]*>— → 2</td>')

    def test_without_a_tool_the_section_says_what_to_install(self):
        hidden = Path(self.tmp.name, "hidden")
        hidden.mkdir()
        for name in ("lizard", "radon"):
            (hidden / f"{name}.py").write_text('raise ImportError("hidden for this test")\n')
        env = {**os.environ, "PYTHONPATH": str(hidden) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect"]
        subprocess.run(argv, capture_output=True, text=True, check=True, env=env)
        self.assertIn("pip install lizard", self.out.read_text())

    def test_rules_and_notes(self):
        rules = Path(self.tmp.name, "ARCH.md")
        rules.write_text("```import-rules\nc -> b\n```\n")
        notes = Path(self.tmp.name, "notes.json")
        notes.write_text('{"c -> a": "c reads a\'s settings"}')
        lines = self.run_cli("--rules", str(rules), "--notes", str(notes)).splitlines()
        self.assertEqual(lines[0], "nodes +1 −0 ~1 edges +2 −0 drift=1")
        self.assertIn("c -> a  c.py:2  drift", lines)
        page = self.out.read_text()
        self.assertIn("c reads a&#x27;s settings", page)
        self.assertIn('"kind": "drift"', page)

    def test_json_summary(self):
        report = Path(self.tmp.name, "summary.json")
        stdout = self.run_cli("--json", str(report))
        data = json.loads(report.read_text())
        self.assertEqual(set(data), {"base", "head", "nodes", "edges", "drift", "excluded", "views", "outside"})
        self.assertEqual(data["outside"], [])
        self.assertEqual(data["nodes"], {"added": ["c"], "removed": [], "changed": ["b"]})
        self.assertEqual(data["edges"]["added"], [
            {"src": "c", "dst": "a", "file": "c.py", "line": 2, "verdict": "no rules"},
            {"src": "c", "dst": "b", "file": "c.py", "line": 3, "verdict": "no rules"},
        ])
        self.assertEqual(stdout.splitlines()[1:], [
            f'{edge["src"]} -> {edge["dst"]}  {edge["file"]}:{edge["line"]}  {edge["verdict"]}'
            for edge in data["edges"]["added"]
        ])
        self.assertEqual(data["edges"]["removed"], [])
        self.assertEqual(data["drift"], 0)
        self.assertIsNone(data["excluded"])
        self.assertIsNone(data["views"])
        for key, revision in (("base", "base"), ("head", "HEAD")):
            sha = subprocess.run(["git", "-C", str(self.repo), "rev-parse", revision],
                                 capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(data[key], sha)

    def test_changed_files_outside_the_graph_are_reported(self):
        Path(self.repo, "docs").mkdir()
        Path(self.repo, "logo.png").write_bytes(b"\x89PNG\x00\x01")
        commit(self.repo, {"notes.md": "one\ntwo\n", "docs/d.py": "import a\n"}, "outside")
        report = Path(self.tmp.name, "summary.json")
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", "docs", "--out", str(self.out), "--no-detect",
                "--json", str(report)]
        lines = subprocess.run(argv, capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(lines[0], "nodes +1 −0 ~0 edges +0 −0 drift=0 outside=4")
        self.assertEqual(json.loads(report.read_text())["outside"], [
            {"path": "b.py", "added": 2, "removed": 1},
            {"path": "c.py", "added": 3, "removed": 0},
            {"path": "logo.png", "added": None, "removed": None},
            {"path": "notes.md", "added": 2, "removed": 0},
        ])
        page = self.out.read_text()
        self.assertIn("4 changed files outside the graph", page)
        self.assertNotIn("not under the import root", page)
        self.assertIn('<span class="mono">notes.md</span> <span class="mono muted">+2 −0</span>', page)
        self.assertIn('<span class="mono">logo.png</span> <span class="mono muted">binary</span>', page)

    def test_json_shas_are_commits_for_an_annotated_tag(self):
        base_sha = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "base^{commit}"],
                                  capture_output=True, text=True, check=True).stdout.strip()
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "tag", "-a", "v1", "-m", "v1", base_sha)
        report = Path(self.tmp.name, "summary.json")
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "v1", "--root", ".", "--out", str(self.out), "--no-detect",
                "--json", str(report)]
        subprocess.run(argv, capture_output=True, text=True, check=True)
        data = json.loads(report.read_text())
        for key, revision in (("base", "v1^{commit}"), ("head", "HEAD^{commit}")):
            sha = subprocess.run(["git", "-C", str(self.repo), "rev-parse", revision],
                                 capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(data[key], sha)
        tag_sha = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "v1"],
                                 capture_output=True, text=True, check=True).stdout.strip()
        self.assertNotEqual(data["base"], tag_sha)

    def test_json_drift_edge_and_verdict(self):
        rules = Path(self.tmp.name, "ARCH.md")
        rules.write_text("```import-rules\nc -> b\n```\n")
        report = Path(self.tmp.name, "summary.json")
        self.run_cli("--rules", str(rules), "--json", str(report))
        data = json.loads(report.read_text())
        self.assertEqual(data["drift"], 1)
        self.assertEqual(data["edges"]["added"], [
            {"src": "c", "dst": "a", "file": "c.py", "line": 2, "verdict": "drift"},
            {"src": "c", "dst": "b", "file": "c.py", "line": 3, "verdict": "allowed"},
        ])

    def test_stdout_unchanged_by_json(self):
        stdout = self.run_cli()
        report = Path(self.tmp.name, "summary.json")
        self.assertEqual(self.run_cli("--json", str(report)), stdout)

    def test_fail_on_drift_exits_1_when_drift(self):
        rules = Path(self.tmp.name, "ARCH.md")
        rules.write_text("```import-rules\nc -> b\n```\n")
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect",
                "--rules", str(rules), "--fail-on-drift"]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout.splitlines(), [
            "nodes +1 −0 ~1 edges +2 −0 drift=1",
            "c -> a  c.py:2  drift",
            "c -> b  c.py:3  allowed",
        ])
        self.assertTrue(self.out.is_file())

    def test_a_missing_rules_file_is_a_usage_error(self):
        rules = Path(self.tmp.name, "missing-rules.md")
        for fail_on_drift in (False, True):
            with self.subTest(fail_on_drift=fail_on_drift):
                argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect",
                        "--rules", str(rules)]
                if fail_on_drift:
                    argv.append("--fail-on-drift")
                run = subprocess.run(argv, capture_output=True, text=True)
                self.assertEqual(run.returncode, 2)
                self.assertIn(str(rules), run.stderr)

    def test_fail_on_drift_without_rules_is_a_usage_error(self):
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect",
                "--fail-on-drift"]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("--fail-on-drift needs an import-rules block", run.stderr)

    def test_fail_on_drift_with_a_rules_file_without_a_fence_is_a_usage_error(self):
        rules = Path(self.tmp.name, "ARCH.md")
        rules.write_text("This document describes the project architecture.\n")
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect",
                "--rules", str(rules), "--fail-on-drift"]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("no import-rules block", run.stderr)

    def test_fail_on_drift_exits_0_when_every_new_edge_is_allowed(self):
        rules = Path(self.tmp.name, "ARCH.md")
        rules.write_text("```import-rules\nc -> a\nc -> b\n```\n")
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect",
                "--rules", str(rules), "--fail-on-drift"]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stdout.splitlines(), [
            "nodes +1 −0 ~1 edges +2 −0 drift=0",
            "c -> a  c.py:2  allowed",
            "c -> b  c.py:3  allowed",
        ])

    def test_default_exit_is_0_with_drift(self):
        rules = Path(self.tmp.name, "ARCH.md")
        rules.write_text("```import-rules\nc -> b\n```\n")
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect",
                "--rules", str(rules)]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stdout.splitlines(), [
            "nodes +1 −0 ~1 edges +2 −0 drift=1",
            "c -> a  c.py:2  drift",
            "c -> b  c.py:3  allowed",
        ])


class ExcludeAndViewsCliTest(unittest.TestCase):
    """Test modules fan into the branch; `--exclude` drops them and `--max-nodes` splits the rest into page-K.mmd views."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name, "repo")
        (self.repo / "tests").mkdir(parents=True)
        git(self.repo, "init", "-q", "-b", "main")
        commit(self.repo, {"a.py": "import b\n", "b.py": "X = 1\n", "tests/test_a.py": "import a\n", "tests/test_b.py": "import b\n"}, "base")
        git(self.repo, "tag", "base")
        commit(self.repo, {"c.py": "import a\nimport b\n", "b.py": "X = 2\n", "tests/test_c.py": "import c\n",
                           "x.py": "import y\n", "y.py": "Y = 1\n"}, "head")
        self.out = Path(self.tmp.name, "page.html")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra):
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "base", "--root", ".", "--out", str(self.out), "--no-detect", *extra]
        return subprocess.run(argv, capture_output=True, text=True, check=True).stdout.splitlines()

    def views(self):
        return sorted(self.out.parent.glob("page-*.mmd"), key=lambda p: int(p.stem.split("-")[1]))

    def test_without_the_flags_output_is_unchanged(self):
        lines = self.run_cli()
        self.assertEqual(lines[0], "nodes +4 −0 ~1 edges +4 −0 drift=0")
        self.assertIn("tests.test_c -> c  tests/test_c.py:1  no rules", lines)
        self.assertTrue(self.out.with_suffix(".mmd").exists())
        self.assertEqual(self.views(), [])

    def test_exclude_is_repeatable_and_counted(self):
        lines = self.run_cli("--exclude", "tests.*", "--exclude", "y")
        self.assertEqual(lines[0], "nodes +2 −0 ~1 edges +2 −0 drift=0 excluded=4")
        self.assertEqual(sorted(lines[1:]), ["c -> a  c.py:1  no rules", "c -> b  c.py:2  no rules"])
        page, mmd = self.out.read_text(), self.out.with_suffix(".mmd").read_text()
        self.assertNotIn("tests.", mmd)
        self.assertNotIn("test_c", page)
        self.assertRegex(page, r"\b4 (?:modules? )?excluded\b")

    def test_json_binds_excluded_views_and_removed_edges(self):
        commit(self.repo, {"a.py": "X = 1\n"}, "remove a's import of b")
        report = Path(self.tmp.name, "summary.json")
        lines = self.run_cli("--exclude", "tests.*", "--max-nodes", "5", "--json", str(report))
        data = json.loads(report.read_text())
        self.assertIs(type(data["excluded"]), int)
        self.assertGreater(data["excluded"], 0)
        excluded = re.search(r"\bexcluded=(\d+)\b", lines[0])
        self.assertIsNotNone(excluded)
        self.assertEqual(data["excluded"], int(excluded.group(1)))
        views = re.search(r"\bviews=(\d+)\b", lines[0])
        self.assertIsNotNone(views)
        self.assertEqual(data["views"], int(views.group(1)))
        self.assertTrue(data["edges"]["removed"])
        for edge in data["edges"]["removed"]:
            self.assertEqual(set(edge), {"src", "dst", "file", "line"})
            self.assertEqual(edge, {"src": "a", "dst": "b", "file": "a.py", "line": 1})

    def test_views_replace_page_mmd(self):
        lines = self.run_cli("--exclude", "tests.*", "--max-nodes", "5")
        self.assertEqual(lines[0], "nodes +3 −0 ~1 edges +3 −0 drift=0 excluded=3 views=2")
        self.assertEqual(sorted(lines[1:]), ["c -> a  c.py:1  no rules", "c -> b  c.py:2  no rules", "x -> y  x.py:1  no rules"])
        self.assertFalse(self.out.with_suffix(".mmd").exists())
        views = self.views()
        self.assertEqual([p.name for p in views], ["page-1.mmd", "page-2.mmd"])
        page = self.out.read_text()
        self.assertRegex(page, r"\b3 (?:modules? )?excluded\b")
        at = -1
        for view in views:
            mmd = view.read_text()
            first = mmd.splitlines()[0]
            self.assertRegex(first, r"^%% view: \S+( and \d+ more)?$")
            self.assertNotIn("tests.", mmd)
            clicks = re.findall(r'^\s+click \S+ href "#([\w-]+)"', mmd, re.M)
            self.assertLessEqual(len(clicks), 5)
            for anchor in clicks:
                self.assertIn(f'id="{anchor}"', page)
            title = first.removeprefix("%% view: ")
            self.assertGreater(page.find(escape(title), at + 1), at, f"{title} out of order")
            at = page.find(escape(title), at + 1)


class FullFileCliTest(unittest.TestCase):
    """The expansion header carries lines git's default context leaves out of the hunk."""

    def test_full_file_deleted_file_and_escaped_markup(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            body = "above = 'only-above-the-hunk'\n" + "\n".join(f"line_{i} = {i}" for i in range(2, 12)) + "\nbelow = 'only-below-the-hunk'\n"
            commit(repo, {
                "long.py": body,
                "gone.py": "secret = '<gone>'\n",
                "keep.py": "import long\n",
            }, "base")
            git(repo, "tag", "base")
            changed = body.replace("line_7 = 7", "line_7 = 70")
            Path(repo, "gone.py").unlink()
            commit(repo, {"long.py": changed, "keep.py": "import long\n"}, "head")
            out = Path(tmp, "page.html")
            subprocess.run([sys.executable, str(BIN), "--repo", str(repo), "--base", "base", "--root", ".", "--out", str(out), "--no-detect"],
                           check=True, capture_output=True, text=True)
            page = out.read_text()
            long = re.search(r'<div class="file" id="f\d+"><button[^>]*>long\.py.*?</div>', page, re.S).group(0)
            hunks = re.search(r'<pre class="diff hunks">(.*?)</pre>', long, re.S).group(1)
            full = re.search(r'<pre class="diff full">(.*?)</pre>', long, re.S).group(1)
            self.assertNotIn("only-above-the-hunk", hunks)
            self.assertNotIn("only-below-the-hunk", hunks)
            self.assertIn("only-above-the-hunk", full)
            self.assertIn("only-below-the-hunk", full)
            self.assertIn("line_7", full)
            self.assertIn('aria-expanded="false"', long)
            gone = re.search(r'<div class="file" id="f\d+"><button[^>]*>gone\.py.*?</div>', page, re.S).group(0)
            self.assertIn("secret", gone)
            self.assertIn("&lt;gone&gt;", gone)
            self.assertNotIn("<gone>", gone)
            self.assertIn('<span class="l del"', re.search(r'<pre class="diff full">(.*?)</pre>', gone, re.S).group(1))
            self.assertIn("setOpen(file, !file.classList.contains(\"open\"))", page)

    def test_an_unchanged_module_expands_to_its_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"keep.py": "marker = 'still-here'\n", "edit.py": "import keep\n"}, "base")
            git(repo, "tag", "base")
            commit(repo, {"edit.py": "import keep\nVALUE = 1\n"}, "head")
            out = Path(tmp, "page.html")
            subprocess.run([sys.executable, str(BIN), "--repo", str(repo), "--base", "base", "--root", ".", "--out", str(out), "--no-detect"],
                           check=True, capture_output=True, text=True)
            page = out.read_text()
            panel = re.search(r'<details id="n-\d+"><summary><span class="mono">keep</span>.*?</details>', page, re.S).group(0)
            self.assertNotIn("No changes in this module", panel)
            block = re.search(r'<div class="file" id="f\d+"><button[^>]*>keep\.py.*?</div>', panel, re.S).group(0)
            self.assertIn(">show<", block)
            self.assertIn(">hide<", block)
            self.assertIn("still-here", block)
            self.assertNotIn('class="diff hunks"', block)
            self.assertIn('aria-expanded="false"', block)


class SwiftCliTest(unittest.TestCase):
    """Two packages can both have a target named App; each import stays inside its package."""

    def test_shared_target_names_stay_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            base = {
                "ios/Package.swift": '// swift-tools-version: 5.9\nimport PackageDescription\nlet package = Package(name: "Phone")\n',
                "ios/Sources/App/App.swift": "import Foundation\n",
                "ios/Sources/Core/Core.swift": "let n = 1\n",
                "mac/Package.swift": '// swift-tools-version: 5.9\nimport PackageDescription\nlet package = Package(name: "Desktop")\n',
                "mac/Sources/App/App.swift": "import Foundation\n",
                "mac/Sources/Core/Core.swift": "let n = 1\n",
            }
            for name, text in base.items():
                Path(repo, name).parent.mkdir(parents=True, exist_ok=True)
                Path(repo, name).write_text(text)
            git(repo, "add", "-A")
            git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
            git(repo, "tag", "base")
            head = {
                "ios/Sources/App/App.swift": "import Core\n",
                "mac/Sources/App/App.swift": "import Core\n",
            }
            for name, text in head.items():
                Path(repo, name).write_text(text)
            git(repo, "add", "-A")
            git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "head")
            out = Path(tmp, "page.html")
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--base", "base", "--root", ".", "--depth", "2", "--out", str(out), "--no-detect"]
            lines = subprocess.run(argv, capture_output=True, text=True, check=True).stdout.splitlines()
            self.assertEqual(lines[0], "nodes +0 −0 ~2 edges +2 −0 drift=0")
            self.assertEqual(sorted(lines[1:]), [
                "Desktop.App -> Desktop.Core  mac/Sources/App/App.swift:1  no rules",
                "Phone.App -> Phone.Core  ios/Sources/App/App.swift:1  no rules",
            ])


class PhpCliTest(unittest.TestCase):
    """Namespaced files are named by namespace, legacy ones by path, and a `use` links them; a .py file rides along."""

    def test_legacy_file_using_namespaced_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            (repo / "src").mkdir(parents=True)
            (repo / "legacy").mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {
                "src/Db.php": "<?php\nnamespace App;\n\nclass Db {}\n",
                "src/Web.php": "<?php\nnamespace App;\nuse App\\Db;\n\nclass Web {}\n",
                "tool.py": "import os\n",
            }, "base")
            git(repo, "tag", "base")
            commit(repo, {
                "src/Db.php": "<?php\nnamespace App;\n\nclass Db { const X = 1; }\n",
                "legacy/page.php": "<?php\nuse App\\Web;\nuse App\\Db;\nuse Symfony\\Yaml\\Yaml;\n",
            }, "head")
            out = Path(tmp, "page.html")
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--base", "base", "--root", ".", "--out", str(out), "--no-detect"]
            lines = subprocess.run(argv, capture_output=True, text=True, check=True).stdout.splitlines()
            self.assertEqual(lines[0], "nodes +1 −0 ~1 edges +2 −0 drift=0")
            self.assertEqual(sorted(lines[1:]), ["legacy.page -> App.Db  legacy/page.php:3  no rules", "legacy.page -> App.Web  legacy/page.php:2  no rules"])


class CliHelpTest(unittest.TestCase):
    def test_help_documents_omitted_root_default_out_and_fail_on_drift(self):
        run = subprocess.run(
            [sys.executable, str(BIN), "--help"],
            capture_output=True, text=True, check=True,
        )
        help_text = " ".join(run.stdout.split())
        self.assertIn("Omitted: . , or src when language modules live only under src/.", help_text)
        self.assertIn("(default: branch-graph.html)", help_text)
        self.assertIn("needs an import-rules block", help_text)


class JsTsCliTest(unittest.TestCase):
    """A TypeScript checkout talking to a JavaScript module; a package import is dropped."""

    def test_relative_imports_across_js_and_ts(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            (repo / "src").mkdir(parents=True)
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {
                "src/cart.js": "export const n = 1\n",
                "src/web.ts": "import { n } from './cart.js'\nexport const w = n\n",
            }, "base")
            git(repo, "tag", "base")
            commit(repo, {
                "src/pay.ts": "import { w } from './web'\nimport React from 'react'\nexport const p = w\n",
                "src/cart.js": "export const n = 2\n",
            }, "head")
            out = Path(tmp, "page.html")
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--base", "base", "--root", "src", "--out", str(out), "--no-detect"]
            lines = subprocess.run(argv, capture_output=True, text=True, check=True).stdout.splitlines()
            self.assertEqual(lines[0], "nodes +1 −0 ~1 edges +1 −0 drift=0")
            self.assertEqual(lines[1:], ["pay -> web  src/pay.ts:1  no rules"])


if __name__ == "__main__":
    unittest.main()
