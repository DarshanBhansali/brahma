"""suppress.py: declined findings are stored and their look-alikes shelved."""
import json
import tempfile
import unittest
from pathlib import Path

from util import jout, run

FINDING = {
    "dimension": "data_secrets_hygiene", "title": "Home path in deploy doc",
    "file": "deploy/README.md", "lines": "10",
    "severity": "low", "claim": "A personal home path appears in the deploy README example.",
}


class SuppressTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / ".claude").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, **over):
        entry = {**FINDING, **over}
        code, out, err = run(
            "suppress.py", "add", "--repo", self.repo, "--file", entry["file"],
            "--dimension", entry["dimension"], "--title", entry["title"],
            "--claim", entry["claim"], "--reason", "known stop-gap",
        )
        self.assertEqual(code, 0, err)
        return jout(out)

    def apply(self, result):
        path = self.repo / "result.json"
        path.write_text(json.dumps(result), encoding="utf-8")
        code, out, err = run("suppress.py", "apply", "--repo", self.repo, "--result", path)
        self.assertEqual(code, 0, err)
        return jout(out), json.loads(path.read_text(encoding="utf-8"))

    def test_add_dedupes(self):
        self.assertTrue(self.add()["added"])
        self.assertFalse(self.add()["added"])

    def test_lookalike_suppressed_other_kept(self):
        self.add()
        near = {**FINDING, "claim": "The deploy README example still shows a personal home path."}
        other = {**FINDING, "title": "Unrelated off-by-one", "file": "x.py",
                 "claim": "The loop misses the final row of the batch."}
        summary, result = self.apply(
            {"numbers": {}, "confirmed": [near, other], "design_questions": []})
        self.assertEqual(summary["suppressed"], 1)
        self.assertEqual(len(result["confirmed"]), 1)
        self.assertEqual(result["confirmed"][0]["title"], "Unrelated off-by-one")
        self.assertEqual(result["suppressed"][0]["from"], "confirmed")
        self.assertIn("similarity", result["suppressed"][0]["matched"])
        self.assertEqual(result["numbers"]["suppressed"], 1)

    def test_same_words_different_file_needs_more(self):
        self.add()
        moved = {**FINDING, "file": "other/doc.md",
                 "claim": "A different note about paths in documentation."}
        summary, result = self.apply(
            {"numbers": {}, "confirmed": [moved], "design_questions": []})
        self.assertEqual(summary["suppressed"], 0)
        self.assertEqual(len(result["confirmed"]), 1)

    def test_empty_store_is_noop(self):
        summary, result = self.apply(
            {"numbers": {}, "confirmed": [FINDING], "design_questions": []})
        self.assertEqual(summary["suppressed"], 0)
        self.assertEqual(result["suppressed"], [])


if __name__ == "__main__":
    unittest.main()
