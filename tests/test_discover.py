"""Default base, and the files a run reads when the matching flags are omitted."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BIN = ROOT / "bin" / "branch-graph"
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(HERE))

from branch_graph import discover  # noqa: E402
from branch_graph.git_source import GitSource  # noqa: E402
from test_cli import commit, git  # noqa: E402

CI_KEYS = (
    "BRANCH_GRAPH_BASE",
    "GITHUB_BASE_REF",
    "CI_MERGE_REQUEST_DIFF_BASE_SHA",
    "CI_MERGE_REQUEST_TARGET_BRANCH_NAME",
    "CI_DEFAULT_BRANCH",
    "CHANGE_TARGET",
)


def clean_env(**overrides: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in CI_KEYS}
    env.update(overrides)
    return env


def cleaned_process_env(**overrides: str):
    cleaned = clean_env(**overrides)
    return patch.dict(os.environ, cleaned, clear=True)


def sha(repo: Path, rev: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "rev-parse", f"{rev}^{{commit}}"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def merge_base(repo: Path, a: str, b: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "merge-base", a, b],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def seed(repo: Path) -> None:
    git(repo, "init", "-q", "-b", "main")
    commit(repo, {"a.py": "import b\n", "b.py": "X = 1\n"}, "base")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    commit(repo, {"c.py": "import os\nimport a\nimport b\n", "b.py": "X = 2\n"}, "head")


def re_metrics(page: str) -> str:
    match = re.search(r'<section id="metrics">.*?</section>', page, re.S)
    if match is None:
        raise AssertionError("metrics section missing")
    return match.group(0)


def json_run(repo: Path, out: Path, report: Path, *extra, env=None, check=True):
    argv = [sys.executable, str(BIN), "--repo", str(repo), "--out", str(out), "--json", str(report), *extra]
    return subprocess.run(argv, capture_output=True, text=True, check=check, env=env or clean_env())


class DefaultBaseTest(unittest.TestCase):
    def test_origin_main_when_no_ci_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            seed(repo)
            source = GitSource(str(repo))
            with cleaned_process_env():
                base = discover.default_base(source, "HEAD")
            self.assertEqual(source.rev(base), merge_base(repo, "origin/main", "HEAD"))
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--out", str(Path(tmp, "page.html"))]
            run = subprocess.run(argv, capture_output=True, text=True, env=clean_env())
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("c -> a", run.stdout)

    def test_omitted_base_uses_merge_base_when_origin_main_advanced(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "import b\n", "b.py": "X = 1\n"}, "fork")
            git(repo, "tag", "fork")
            git(repo, "checkout", "-q", "-b", "topic")
            commit(repo, {"c.py": "import a\nimport b\n", "b.py": "X = 2\n"}, "topic work")
            git(repo, "checkout", "-q", "main")
            commit(repo, {"main_only.py": "Z = 1\n"}, "main advanced")
            git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
            git(repo, "checkout", "-q", "topic")
            expected = merge_base(repo, "origin/main", "HEAD")
            tip = sha(repo, "origin/main")
            self.assertEqual(expected, sha(repo, "fork"))
            self.assertNotEqual(expected, tip)
            report = Path(tmp, "summary.json")
            json_run(repo, Path(tmp, "page.html"), report)
            data = json.loads(report.read_text())
            self.assertEqual(data["base"], expected)
            self.assertNotEqual(data["base"], tip)

    def test_github_base_ref(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "develop")
            commit(repo, {"a.py": "X = 1\n"}, "base")
            git(repo, "update-ref", "refs/remotes/origin/develop", "HEAD")
            commit(repo, {"a.py": "X = 2\n"}, "head")
            source = GitSource(str(repo))
            with cleaned_process_env(GITHUB_BASE_REF="develop"):
                base = discover.default_base(source, "HEAD")
            self.assertEqual(source.rev(base), merge_base(repo, "origin/develop", "HEAD"))
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--out", str(Path(tmp, "page.html"))]
            run = subprocess.run(argv, capture_output=True, text=True, env=clean_env(GITHUB_BASE_REF="develop"))
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_missing_github_base_ref_errors_and_does_not_use_origin_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            seed(repo)
            report = Path(tmp, "summary.json")
            run = json_run(
                repo, Path(tmp, "page.html"), report,
                env=clean_env(GITHUB_BASE_REF="release"),
                check=False,
            )
            self.assertEqual(run.returncode, 2)
            self.assertIn("GITHUB_BASE_REF", run.stderr)
            self.assertIn("release", run.stderr)
            self.assertFalse(report.exists())
            self.assertNotIn("c -> a", run.stdout)

    def test_missing_base_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "topic")
            commit(repo, {"a.py": "X = 1\n"}, "only")
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--out", str(Path(tmp, "page.html"))]
            run = subprocess.run(argv, capture_output=True, text=True, env=clean_env())
            self.assertEqual(run.returncode, 2)
            self.assertIn("no base revision", run.stderr)

    def test_origin_master_when_main_is_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "master")
            commit(repo, {"a.py": "X = 1\n"}, "base")
            git(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
            commit(repo, {"a.py": "X = 2\n"}, "head")
            report = Path(tmp, "summary.json")
            run = json_run(repo, Path(tmp, "page.html"), report)
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(report.read_text())
            self.assertEqual(data["base"], merge_base(repo, "origin/master", "HEAD"))
            self.assertEqual(data["nodes"]["changed"], ["a"])
            self.assertIn("~1", run.stdout.splitlines()[0])

    def test_ci_env_vars_select_the_expected_merge_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "X = 1\n"}, "fork")
            git(repo, "tag", "fork")
            git(repo, "checkout", "-q", "-b", "develop")
            commit(repo, {"d.py": "D = 1\n"}, "develop")
            git(repo, "update-ref", "refs/remotes/origin/develop", "HEAD")
            git(repo, "checkout", "-q", "-b", "topic")
            commit(repo, {"a.py": "X = 2\n"}, "topic")
            git(repo, "checkout", "-q", "main")
            commit(repo, {"m.py": "M = 1\n"}, "main advanced")
            git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
            git(repo, "checkout", "-q", "topic")
            develop_base = merge_base(repo, "origin/develop", "HEAD")
            main_base = merge_base(repo, "origin/main", "HEAD")
            self.assertNotEqual(develop_base, main_base)
            cases = (
                ("BRANCH_GRAPH_BASE", "develop", develop_base),
                ("CI_MERGE_REQUEST_DIFF_BASE_SHA", sha(repo, "origin/develop"), develop_base),
                ("CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "develop", develop_base),
                ("CI_DEFAULT_BRANCH", "develop", develop_base),
                ("CHANGE_TARGET", "develop", develop_base),
            )
            for key, value, expected in cases:
                with self.subTest(key=key):
                    report = Path(tmp, f"{key}.json")
                    run = json_run(
                        repo, Path(tmp, f"{key}.html"), report,
                        env=clean_env(**{key: value}),
                    )
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertEqual(json.loads(report.read_text())["base"], expected)

    def test_explicit_base_wins_over_github_base_ref(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "X = 1\n"}, "fork")
            git(repo, "tag", "fork")
            git(repo, "checkout", "-q", "-b", "develop")
            commit(repo, {"d.py": "D = 1\n"}, "develop")
            git(repo, "update-ref", "refs/remotes/origin/develop", "HEAD")
            git(repo, "checkout", "-q", "-b", "topic")
            commit(repo, {"a.py": "X = 2\n"}, "topic")
            report = Path(tmp, "summary.json")
            json_run(
                repo, Path(tmp, "page.html"), report, "--base", "fork",
                env=clean_env(GITHUB_BASE_REF="develop"),
            )
            data = json.loads(report.read_text())
            develop_base = merge_base(repo, "origin/develop", "HEAD")
            self.assertEqual(data["base"], sha(repo, "fork"))
            self.assertNotEqual(data["base"], develop_base)

    def test_bad_head_errors_about_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            seed(repo)
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--head", "no-such-rev",
                    "--out", str(Path(tmp, "page.html"))]
            run = subprocess.run(argv, capture_output=True, text=True, env=clean_env())
            self.assertEqual(run.returncode, 2)
            self.assertIn("--head", run.stderr)
            self.assertIn("no-such-rev", run.stderr)
            self.assertNotIn("no base revision", run.stderr)

    def test_branch_graph_base_unrelated_history_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "X = 1\n"}, "main")
            git(repo, "checkout", "-q", "--orphan", "other")
            git(repo, "rm", "-rf", "-q", ".")
            commit(repo, {"b.py": "Y = 1\n"}, "other")
            argv = [sys.executable, str(BIN), "--repo", str(repo), "--head", "other",
                    "--out", str(Path(tmp, "page.html"))]
            run = subprocess.run(
                argv, capture_output=True, text=True,
                env=clean_env(BRANCH_GRAPH_BASE="main"),
            )
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertIn("BRANCH_GRAPH_BASE", run.stderr)
            self.assertNotIn("Traceback", run.stderr)
            self.assertNotIn("Traceback", run.stdout)


class DefaultRootTest(unittest.TestCase):
    def test_omitted_root_finds_src_layout_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            (repo / "src" / "shop").mkdir(parents=True)
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {
                "src/shop/__init__.py": "",
                "src/shop/web.py": "X = 1\n",
                "src/shop/api.py": "Y = 1\n",
            }, "base")
            git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
            Path(repo, "src/shop/api.py").write_text("from shop.web import X\nY = 1\n")
            git(repo, "add", "-A")
            git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "head")
            omitted = subprocess.run(
                [sys.executable, str(BIN), "--repo", str(repo), "--out", str(Path(tmp, "auto.html"))],
                capture_output=True, text=True, env=clean_env(),
            )
            self.assertEqual(omitted.returncode, 0, omitted.stderr)
            self.assertIn("shop.api -> shop.web", omitted.stdout)
            dotted = subprocess.run(
                [sys.executable, str(BIN), "--repo", str(repo), "--root", ".",
                 "--out", str(Path(tmp, "dot.html"))],
                capture_output=True, text=True, env=clean_env(),
            )
            self.assertEqual(dotted.returncode, 0, dotted.stderr)
            self.assertNotIn("shop.api -> shop.web", dotted.stdout)
            self.assertNotIn("src.shop.api -> src.shop.web", dotted.stdout)


class DetectFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name, "repo")
        self.repo.mkdir()
        seed(self.repo)
        self.out = Path(self.tmp.name, "page.html")
        self.env = clean_env()

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra, check=True):
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--out", str(self.out), *extra]
        return subprocess.run(argv, capture_output=True, text=True, check=check, env=self.env)

    def test_architecture_md_supplies_rules_and_fail_on_drift(self):
        (self.repo / "ARCHITECTURE.md").write_text("```import-rules\nc -> b\n```\n")
        run = self.run_cli("--fail-on-drift", check=False)
        self.assertEqual(run.returncode, 1)
        self.assertIn("c -> a  c.py:2  drift", run.stdout)

    def test_architecture_without_a_fence_is_ignored(self):
        (self.repo / "ARCHITECTURE.md").write_text("No fence here.\n")
        run = self.run_cli("--fail-on-drift", check=False)
        self.assertEqual(run.returncode, 2)
        self.assertIn("import-rules", run.stderr)

    def test_empty_import_rules_fence_is_ignored(self):
        (self.repo / "ARCHITECTURE.md").write_text("```import-rules\n```\n")
        run = self.run_cli("--fail-on-drift", check=False)
        self.assertEqual(run.returncode, 2)
        self.assertIn("import-rules", run.stderr)
        self.assertNotIn("drift=2", run.stdout)

    def test_no_detect_skips_architecture_md(self):
        (self.repo / "ARCHITECTURE.md").write_text("```import-rules\nc -> b\n```\n")
        run = self.run_cli("--no-detect", "--fail-on-drift", check=False)
        self.assertEqual(run.returncode, 2)
        self.assertNotIn("ARCHITECTURE.md", run.stderr)

    def test_no_detect_plus_explicit_rules_still_works(self):
        (self.repo / "ARCHITECTURE.md").write_text("```import-rules\nc -> b\n```\n")
        rules = Path(self.tmp.name, "explicit.md")
        rules.write_text("```import-rules\nc -> a\nc -> b\n```\n")
        run = self.run_cli("--no-detect", "--rules", str(rules), "--fail-on-drift", check=False)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("c -> a  c.py:2  allowed", run.stdout)
        self.assertIn("c -> b  c.py:3  allowed", run.stdout)

    def test_explicit_rules_win_over_auto_detected_file(self):
        (self.repo / "ARCHITECTURE.md").write_text("```import-rules\nc -> b\n```\n")
        rules = Path(self.tmp.name, "explicit.md")
        rules.write_text("```import-rules\nc -> a\nc -> b\n```\n")
        run = self.run_cli("--rules", str(rules), "--fail-on-drift", check=False)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("c -> a  c.py:2  allowed", run.stdout)
        self.assertIn("c -> b  c.py:3  allowed", run.stdout)
        self.assertNotIn("  drift", run.stdout)

    def test_known_coverage_report_is_read(self):
        (self.repo / "coverage.lcov").write_text(
            f"SF:{self.repo}/b.py\nDA:1,1\nend_of_record\nSF:c.py\nDA:1,1\nDA:2,1\nDA:3,1\nend_of_record\n")
        self.run_cli()
        self.assertRegex(self.out.read_text(), r"cov \d+%")

    def test_newest_coverage_report_wins(self):
        older = self.repo / "coverage.xml"
        newer = self.repo / "coverage.lcov"
        older.write_text(
            '<?xml version="1.0" ?><coverage><packages><package><classes>'
            '<class filename="b.py"><lines><line number="1" hits="0"/></lines></class>'
            '<class filename="c.py"><lines>'
            '<line number="1" hits="0"/><line number="2" hits="0"/><line number="3" hits="0"/>'
            "</lines></class></classes></package></packages></coverage>\n"
        )
        newer.write_text(
            f"SF:{self.repo}/b.py\nDA:1,1\nend_of_record\n"
            f"SF:c.py\nDA:1,1\nDA:2,1\nDA:3,1\nend_of_record\n"
        )
        now = time.time()
        os.utime(older, (now - 60, now - 60))
        os.utime(newer, (now, now))
        self.run_cli()
        metrics = re_metrics(self.out.read_text())
        self.assertRegex(metrics, r">b</a>.*?<td class=\"num\">100%</td>")
        self.assertNotRegex(metrics, r">b</a>.*?<td class=\"num\">0%</td>")

    def test_explicit_coverage_wins_over_auto_detected_file(self):
        (self.repo / "coverage.lcov").write_text(
            f"SF:{self.repo}/b.py\nDA:1,0\nend_of_record\nSF:c.py\nDA:1,0\nDA:2,0\nDA:3,0\nend_of_record\n")
        other = Path(self.tmp.name, "explicit.lcov")
        other.write_text(
            f"SF:{self.repo}/b.py\nDA:1,1\nend_of_record\nSF:c.py\nDA:1,1\nDA:2,1\nDA:3,1\nend_of_record\n")
        self.run_cli("--coverage", str(other))
        metrics = re_metrics(self.out.read_text())
        self.assertRegex(metrics, r">b</a>.*?<td class=\"num\">100%</td>")
        self.assertNotRegex(metrics, r">b</a>.*?<td class=\"num\">0%</td>")

    def test_no_detect_skips_coverage(self):
        (self.repo / "coverage.lcov").write_text(
            f"SF:{self.repo}/b.py\nDA:1,1\nend_of_record\n")
        self.run_cli("--no-detect")
        self.assertNotIn("coverage.lcov", self.out.read_text())
        self.assertNotRegex(self.out.read_text(), r"cov \d+%")

    def test_notes_file_fills_the_why_column(self):
        (self.repo / "branch-graph-notes.json").write_text('{"c -> a": "c reads a\'s settings"}')
        self.run_cli()
        self.assertIn("c reads a&#x27;s settings", self.out.read_text())

    def test_explicit_notes_win_over_the_default_file(self):
        (self.repo / "branch-graph-notes.json").write_text('{"c -> a": "from the default file"}')
        other = Path(self.tmp.name, "other.json")
        other.write_text('{"c -> a": "from the flag"}')
        self.run_cli("--notes", str(other))
        page = self.out.read_text()
        self.assertIn("from the flag", page)
        self.assertNotIn("from the default file", page)

    def test_auto_detect_ignores_symlinks_that_resolve_outside_the_repo(self):
        outside = Path(self.tmp.name, "outside")
        outside.mkdir()
        (outside / "ARCHITECTURE.md").write_text("```import-rules\nc -> b\n```\n")
        (outside / "branch-graph-notes.json").write_text('{"c -> a": "from outside the repo"}')
        (outside / "coverage.lcov").write_text(
            f"SF:{self.repo}/b.py\nDA:1,1\nend_of_record\n")
        (self.repo / "ARCHITECTURE.md").symlink_to(outside / "ARCHITECTURE.md")
        (self.repo / "branch-graph-notes.json").symlink_to(outside / "branch-graph-notes.json")
        (self.repo / "coverage.lcov").symlink_to(outside / "coverage.lcov")
        run = self.run_cli("--fail-on-drift", check=False)
        self.assertEqual(run.returncode, 2)
        self.assertIn("import-rules", run.stderr)
        self.run_cli()
        page = self.out.read_text()
        self.assertNotIn("from outside the repo", page)
        self.assertNotRegex(page, r"cov \d+%")

    def test_notes_must_be_an_object_of_strings(self):
        notes = Path(self.tmp.name, "notes.json")
        for payload, label in (("not json", "invalid"), ("[]", "list"), ('{"c -> a": 1}', "non-string")):
            with self.subTest(label=label):
                notes.write_text(payload)
                run = self.run_cli("--notes", str(notes), "--no-detect", check=False)
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertNotIn("Traceback", run.stderr)
                self.assertTrue(run.stderr.strip())

    def test_auto_detected_invalid_notes_are_a_usage_error(self):
        (self.repo / "branch-graph-notes.json").write_text("[]")
        run = self.run_cli(check=False)
        self.assertEqual(run.returncode, 2)
        self.assertIn("notes must be a JSON object", run.stderr)

    def test_out_and_json_replace_a_symlink_instead_of_writing_through_it(self):
        page_target = Path(self.tmp.name, "page-target.html")
        json_target = Path(self.tmp.name, "json-target.json")
        page_target.write_text("original page\n")
        json_target.write_text("original json\n")
        self.out.symlink_to(page_target)
        report = Path(self.tmp.name, "summary.json")
        report.symlink_to(json_target)
        self.run_cli("--json", str(report), "--no-detect")
        self.assertFalse(self.out.is_symlink())
        self.assertFalse(report.is_symlink())
        self.assertTrue(self.out.is_file())
        self.assertTrue(report.is_file())
        self.assertEqual(page_target.read_text(), "original page\n")
        self.assertEqual(json_target.read_text(), "original json\n")
        self.assertIn("<html", self.out.read_text().lower())
        json.loads(report.read_text())

    def test_defaults_write_branch_graph_html_in_the_cwd(self):
        argv = [sys.executable, str(BIN), "--repo", str(self.repo), "--base", "origin/main"]
        run = subprocess.run(argv, capture_output=True, text=True, cwd=self.tmp.name, env=self.env)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue(Path(self.tmp.name, "branch-graph.html").is_file())
        self.assertTrue(Path(self.tmp.name, "branch-graph.mmd").is_file())

    def test_default_out_without_base_or_out_writes_branch_graph_html(self):
        argv = [sys.executable, str(BIN), "--repo", str(self.repo)]
        run = subprocess.run(argv, capture_output=True, text=True, cwd=self.tmp.name, env=self.env)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue(Path(self.tmp.name, "branch-graph.html").is_file())


class DiscoverUnitTest(unittest.TestCase):
    def test_coverage_skips_a_file_that_is_not_a_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "coverage.xml").write_text("not a report\n")
            (repo / "lcov.info").write_text("SF:a.py\nDA:1,1\nend_of_record\n")
            found = discover.coverage(repo)
            self.assertEqual([p.name for p in found], ["lcov.info"])

    def test_coverage_skips_an_oversized_or_dtd_report(self):
        from branch_graph import coverage_report
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            oversized = repo / "coverage.xml"
            with oversized.open("wb") as handle:
                handle.truncate(coverage_report.MAX_REPORT_BYTES + 1)
            dtd = repo / "clover.xml"
            dtd.write_text(
                '<?xml version="1.0"?>\n<!DOCTYPE coverage [<!ENTITY x "a.py">]>\n'
                '<coverage><project><file name="&x;"><line num="1" type="stmt" count="1"/></file></project></coverage>\n'
            )
            (repo / "lcov.info").write_text("SF:a.py\nDA:1,1\nend_of_record\n")
            found = discover.coverage(repo)
            self.assertEqual([p.name for p in found], ["lcov.info"])
            oversized.unlink()
            dtd.unlink()
            (repo / "lcov.info").unlink()
            with (repo / "coverage.xml").open("wb") as handle:
                handle.truncate(coverage_report.MAX_REPORT_BYTES + 1)
            self.assertEqual(discover.coverage(repo), [])
            (repo / "coverage.xml").write_text(
                '<?xml version="1.0"?>\n<!DOCTYPE coverage [<!ENTITY x "a.py">]>\n'
                '<coverage><packages><package><classes>'
                '<class filename="&x;"><lines><line number="1" hits="1"/></lines></class>'
                "</classes></package></packages></coverage>\n"
            )
            self.assertEqual(discover.coverage(repo), [])

    def test_rules_need_a_fence(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "ARCHITECTURE.md").write_text("plain\n")
            self.assertIsNone(discover.rules(repo))
            (repo / "docs").mkdir()
            (repo / "docs" / "ARCHITECTURE.md").write_text("```import-rules\na -> b\n```\n")
            self.assertEqual(discover.rules(repo), repo / "docs" / "ARCHITECTURE.md")

    def test_empty_fence_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "ARCHITECTURE.md").write_text("```import-rules\n```\n")
            self.assertIsNone(discover.rules(repo))


if __name__ == "__main__":
    unittest.main()
