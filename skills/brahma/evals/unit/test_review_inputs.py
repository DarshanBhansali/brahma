"""Review inputs and outputs: snapshot screening, the page doctype, tests off for PRs, traceability."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from util import SCRIPTS, SKILL, jout, run

sys.path.insert(0, str(SCRIPTS))
import scope


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], stderr=subprocess.PIPE, text=True).strip()


class ReviewInputsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "fixture@example.invalid")
        git(self.repo, "config", "user.name", "Fixture")
        git(self.repo, "config", "core.autocrlf", "false")
        (self.repo / ".git/info/exclude").write_text(".claude/reviews/\n")
        (self.repo / "app.py").write_text('print("base")\n')
        (self.repo / "data.csv").write_text("id,value\n1,2\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "baseline")
        self.base = git(self.repo, "rev-parse", "HEAD")

    def capture(self, ref):
        manifest = self.repo / ".claude/reviews/run/inputs.json"
        return run("snapshot.py", "--repo", self.repo, "--base", self.base, "--ref", ref,
                   "--manifest", manifest, "--materialize"), manifest.parent

    def test_unchanged_screened_file_is_left_out_and_listed(self):
        (self.repo / "app.py").write_text('print("head")\n')
        git(self.repo, "commit", "-qam", "change app")
        (code, out, err), run_dir = self.capture(git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(code, 0, err)
        manifest = jout(out)["input"]
        self.assertEqual(manifest["screened_out"], ["data.csv"])
        self.assertNotIn("data.csv", manifest["target_files"])
        self.assertFalse((run_dir / "target/data.csv").exists())
        self.assertTrue((run_dir / "target/app.py").exists())

    def test_materialized_bytes_match_the_commit(self):
        # Blobs are read in one batch; empty, CRLF and newline-free files must come out exact.
        samples = {"empty.txt": b"", "nonl.py": b"x = 1", "dir/two.py": b"y\r\nz\n"}
        for name, data in samples.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_bytes(data)
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "samples")
        (code, _, err), run_dir = self.capture(git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(code, 0, err)
        for name, data in {**samples, "app.py": (self.repo / "app.py").read_bytes()}.items():
            self.assertEqual((run_dir / "target" / name).read_bytes(), data, name)

    def test_changed_screened_file_still_stops_the_capture(self):
        (self.repo / "data.csv").write_text("id,value\n1,3\n")
        git(self.repo, "commit", "-qam", "change data")
        (code, _, err), run_dir = self.capture(git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(code, 2, err)
        self.assertIn("private path screening", err)
        self.assertFalse((run_dir / "inputs.json").exists())

    def test_review_page_starts_with_doctype(self):
        result = Path(self.temp.name) / "review.json"
        result.write_text(json.dumps({"meta": {"input_id": "test", "branch": "main"}, "confirmed": []}))
        page = Path(self.temp.name) / "review.html"
        code, _, err = run("render_artifact.py", result, "--out", page)
        self.assertEqual(code, 0, err)
        self.assertTrue(page.read_text(encoding="utf-8").lstrip().lower().startswith("<!doctype html>"))

    def test_tests_none_runs_no_tests(self):
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_app.py").write_text("def test_app():\n    assert False\n")
        code, out, err = run("lint_changed.py", "--repo", self.repo, "--files", "tests/test_app.py", "--tests", "none")
        self.assertIn(code, (0, 1), err)
        report = jout(out)
        self.assertEqual(report["pytest"]["output"], "tests not run (--tests none)")
        self.assertFalse(report["pytest"]["ran"])

    def test_traceability_needs_a_design_source(self):
        dims = scope.load_dims(SKILL / "assets/dimensions.json")
        files = {"python": ["app.py"]}
        applicable, inapplicable = scope.evaluate(dims, ["app.py"], files, False)
        self.assertIn("traceability", inapplicable)
        self.assertNotIn("traceability", [d["key"] for d in applicable])
        applicable, _ = scope.evaluate(dims, ["app.py"], files, True)
        self.assertIn("traceability", [d["key"] for d in applicable])

    def test_local_config_overlays_personal_settings(self):
        sys.path.insert(0, str(SCRIPTS))
        import config_io
        folder = Path(self.temp.name)
        base, local = folder / "config.json", folder / "local.json"
        base.write_text(json.dumps({"team_rules": {}, "library_sources": {"a": "x"}, "caps": {"min_confidence": 2}}))
        local.write_text(json.dumps({"team_rules": {"org/repo": ["origin/main:rules.md"]}, "library_sources": {"b": "y"}}))
        merged = config_io.load(base, local)
        self.assertEqual(merged["team_rules"], {"org/repo": ["origin/main:rules.md"]})
        self.assertEqual(merged["library_sources"], {"a": "x", "b": "y"})
        self.assertEqual(merged["caps"], {"min_confidence": 2})
        self.assertEqual(config_io.load(base, folder / "none.json")["library_sources"], {"a": "x"})
        local.write_text("[]")
        with self.assertRaises(ValueError):
            config_io.load(base, local)
        local.write_text("  \n")  # an empty overlay is no overlay
        self.assertEqual(config_io.load(base, local)["library_sources"], {"a": "x"})
        local.write_text("{")
        with self.assertRaisesRegex(ValueError, "local config"):
            config_io.load(base, local)

    def test_skill_ships_no_personal_settings(self):
        config = json.loads((SKILL / "assets/config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["team_rules"], {})
        self.assertEqual(config["library_sources"], {})
        home = re.compile(r"(?i)\b[a-z]:[/\\]users[/\\](?!public\b|<)[^/\\\s\"'<>]+|(?<![\w.])/home/(?!<)[^/\s\"']+")
        shipped = [SKILL / "SKILL.md", *SKILL.glob("assets/**/*"), *SKILL.glob("scripts/*.py"),
                   *SKILL.glob("evals/*.json"), *SKILL.glob("evals/fixtures/**/*"), SKILL / "memory/decisions.md"]
        for path in shipped:
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                self.assertIsNone(home.search(path.read_text(encoding="utf-8", errors="replace")), path.as_posix())


if __name__ == "__main__":
    unittest.main()
