"""The GitHub Action entry and the files a consumer CI job copies."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ACTION = ROOT / "bin" / "branch-graph-action"
sys.path.insert(0, str(HERE))

from test_cli import commit, git  # noqa: E402

CI_KEYS = (
    "BRANCH_GRAPH_BASE",
    "GITHUB_BASE_REF",
    "CI_MERGE_REQUEST_DIFF_BASE_SHA",
    "CI_MERGE_REQUEST_TARGET_BRANCH_NAME",
    "CI_DEFAULT_BRANCH",
    "CHANGE_TARGET",
    "BG_BASE",
    "BG_ROOT",
    "BG_DEPTH",
    "BG_RULES",
    "BG_COVERAGE",
    "BG_NOTES",
    "BG_FAIL_ON_DRIFT",
    "BG_OUT",
    "GITHUB_OUTPUT",
    "GITHUB_STEP_SUMMARY",
    "GITHUB_WORKSPACE",
)


def action_env(tmp: Path, repo: Path, **extra: str) -> tuple[dict[str, str], Path, Path]:
    env = {k: v for k, v in os.environ.items() if k not in CI_KEYS}
    output = Path(tmp, "github_output")
    summary = Path(tmp, "step_summary")
    output.write_text("")
    summary.write_text("")
    env.update({
        "GITHUB_WORKSPACE": str(repo),
        "GITHUB_OUTPUT": str(output),
        "GITHUB_STEP_SUMMARY": str(summary),
        "BG_OUT": str(Path(tmp, "out")),
        **extra,
    })
    return env, output, summary


def outputs(path: Path) -> dict[str, str]:
    found = {}
    for line in path.read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            found[key] = value
    return found


def _composite_run(text: str, step_id: str) -> str:
    marker = f"- id: {step_id}\n"
    start = text.index(marker)
    rest = text[start:]
    run_at = rest.index("run: |\n")
    lines = []
    for line in rest[run_at + len("run: |\n"):].splitlines():
        if line.startswith("        "):
            lines.append(line[8:])
        elif line.strip() == "":
            lines.append("")
        else:
            break
    return "\n".join(lines) + "\n"


class ActionFilesTest(unittest.TestCase):
    def test_action_yml_runs_the_cli_and_uploads_the_page(self):
        text = (ROOT / "action.yml").read_text()
        self.assertIn("bin/branch-graph-action", text)
        self.assertIn("actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", text)
        self.assertIn("actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02", text)
        self.assertIn("fail-on-drift", text)
        self.assertIn("Needs an import-rules block", text)
        self.assertIn("id: artifact", text)
        self.assertIn('dir="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/branch-graph"', text)
        self.assertIn('echo "branch-graph action produced no output directory" > "$dir/status.txt"', text)
        self.assertIn("path: ${{ steps.artifact.outputs.dir }}", text)
        self.assertIn("value: ${{ steps.artifact.outputs.dir }}", text)

    def test_artifact_step_falls_back_when_the_run_dir_is_empty(self):
        text = (ROOT / "action.yml").read_text()
        script = _composite_run(text, "artifact")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output = tmp_path / "github_output"
            output.write_text("")
            runner_temp = tmp_path / "runner-temp"
            runner_temp.mkdir()
            env = {
                **{k: v for k, v in os.environ.items() if k not in CI_KEYS},
                "BG_DIR": "",
                "RUNNER_TEMP": str(runner_temp),
                "GITHUB_OUTPUT": str(output),
            }
            run = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            fallback = runner_temp / "branch-graph"
            self.assertEqual(outputs(output)["dir"], str(fallback))
            self.assertEqual(
                (fallback / "status.txt").read_text(),
                "branch-graph action produced no output directory\n",
            )

    def test_ci_snippets_name_the_real_entry_points(self):
        github = (ROOT / "ci" / "github.yml").read_text()
        gitlab = (ROOT / "ci" / "gitlab.yml").read_text()
        self.assertIn("COMMIT_SHA", github)
        self.assertIn("illideristudios/branch-graph@COMMIT_SHA", github)
        self.assertNotIn("illideristudios/branch-graph@main", github)
        self.assertIn("fetch-depth: 0", github)
        self.assertIn("persist-credentials: false", github)
        self.assertIn("COMMIT_SHA", gitlab)
        self.assertNotIn("checkout main", gitlab)
        self.assertIn("GIT_DEPTH: 0", gitlab)
        self.assertIn("bin/branch-graph", gitlab)
        self.assertIn("CI_MERGE_REQUEST_TARGET_BRANCH_NAME", gitlab)
        self.assertIn('git fetch origin -- "$CI_MERGE_REQUEST_TARGET_BRANCH_NAME"', gitlab)
        self.assertIn("branch-graph-out", gitlab)
        self.assertIn("if [ -L branch-graph-out ]; then", gitlab)
        self.assertIn('echo "branch-graph-out is a symlink"', gitlab)
        self.assertIn("      - branch-graph-out/page.html", gitlab)
        self.assertIn("      - branch-graph-out/page.mmd", gitlab)
        self.assertIn("      - branch-graph-out/summary.json", gitlab)
        self.assertIn("--fail-on-drift", gitlab)
        self.assertIn('extra=""', gitlab)
        self.assertRegex(gitlab, r'if python3 .*rules')
        self.assertIn('extra="--fail-on-drift"', gitlab)
        self.assertIn("$extra", gitlab)


class ActionRunTest(unittest.TestCase):
    def test_writes_the_page_and_fails_on_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "import b\n", "b.py": "X = 1\n"}, "base")
            git(repo, "tag", "base")
            commit(repo, {"c.py": "import a\nimport b\n", "b.py": "X = 2\n"}, "head")
            (repo / "ARCHITECTURE.md").write_text("```import-rules\nc -> b\n```\n")
            out = tmp_path / "out"
            env, output, summary = action_env(
                tmp_path, repo, BG_BASE="base", BG_ROOT=".", BG_DEPTH="2", BG_FAIL_ON_DRIFT="true",
            )
            run = subprocess.run([sys.executable, str(ACTION)], capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 1, run.stderr + run.stdout)
            self.assertTrue((out / "page.html").is_file())
            data = json.loads((out / "summary.json").read_text())
            self.assertEqual(data["drift"], 1)
            written = outputs(output)
            self.assertEqual(written["page"], str((out / "page.html").resolve()))
            self.assertEqual(written["json"], str((out / "summary.json").resolve()))
            self.assertEqual(written["summary"], str((out / "summary.json").resolve()))
            self.assertEqual(written["dir"], str(out.resolve()))
            self.assertEqual(written["drift"], "1")
            self.assertIn("## branch-graph", summary.read_text())

    def test_omitted_fail_on_drift_defaults_to_failing_when_rules_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "import b\n", "b.py": "X = 1\n"}, "base")
            git(repo, "tag", "base")
            commit(repo, {"c.py": "import a\nimport b\n", "b.py": "X = 2\n"}, "head")
            (repo / "ARCHITECTURE.md").write_text("```import-rules\nc -> b\n```\n")
            env, output, summary = action_env(tmp_path, repo, BG_BASE="base", BG_ROOT=".")
            self.assertNotIn("BG_FAIL_ON_DRIFT", env)
            run = subprocess.run([sys.executable, str(ACTION)], capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 1, run.stderr + run.stdout)
            self.assertTrue((tmp_path / "out" / "page.html").is_file())
            self.assertEqual(json.loads((tmp_path / "out" / "summary.json").read_text())["drift"], 1)
            self.assertEqual(outputs(output)["drift"], "1")
            self.assertIn("## branch-graph", summary.read_text())

    def test_without_rules_the_job_still_writes_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "repo"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "X = 1\n"}, "base")
            git(repo, "tag", "base")
            commit(repo, {"a.py": "X = 2\n"}, "head")
            out = tmp_path / "out"
            env, output, summary = action_env(
                tmp_path, repo, BG_BASE="base", BG_FAIL_ON_DRIFT="true",
            )
            run = subprocess.run([sys.executable, str(ACTION)], capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            self.assertTrue((out / "page.html").is_file())
            written = outputs(output)
            self.assertEqual(written["page"], str((out / "page.html").resolve()))
            self.assertEqual(written["json"], str((out / "summary.json").resolve()))
            self.assertEqual(written["dir"], str(out.resolve()))
            self.assertIn("## branch-graph", summary.read_text())

    def test_github_base_ref_uses_origin_ref_when_bg_base_is_omitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            origin = tmp_path / "origin.git"
            repo = tmp_path / "repo"
            origin.mkdir()
            git(origin, "init", "-q", "--bare")
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            commit(repo, {"a.py": "import b\n", "b.py": "X = 1\n"}, "base")
            git(repo, "remote", "add", "origin", str(origin))
            git(repo, "push", "-q", "origin", "main")
            git(repo, "fetch", "-q", "origin")
            commit(repo, {"c.py": "import a\nimport b\n", "b.py": "X = 2\n"}, "head")
            env, output, summary = action_env(
                tmp_path, repo, GITHUB_BASE_REF="main", BG_ROOT=".",
            )
            self.assertNotIn("BG_BASE", env)
            run = subprocess.run([sys.executable, str(ACTION)], capture_output=True, text=True, env=env)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            self.assertTrue((tmp_path / "out" / "page.html").is_file())
            data = json.loads((tmp_path / "out" / "summary.json").read_text())
            expected = subprocess.run(
                ["git", "-C", str(repo), "merge-base", "origin/main", "HEAD"],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
            self.assertEqual(data["base"], expected)
            written = outputs(output)
            self.assertEqual(written["page"], str((tmp_path / "out" / "page.html").resolve()))
            self.assertEqual(written["json"], str((tmp_path / "out" / "summary.json").resolve()))
            self.assertEqual(written["dir"], str((tmp_path / "out").resolve()))
            self.assertIn("## branch-graph", summary.read_text())


if __name__ == "__main__":
    unittest.main()
