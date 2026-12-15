"""render_report.py: renders a valid workflow result; fails loudly on unknown shapes (lesson 1)."""
import json
import tempfile
import unittest
from pathlib import Path

from util import run

RESULT = {
    "meta": {"branch": "feat", "base": "origin/main", "range": "a..b"},
    "numbers": {},
    "confirmed": [{
        "dimension": "functional_correctness", "title": "Off-by-one",
        "file": "x.py", "lines": "10-12", "severity": "high",
        "claim": "UNIQUE-CLAIM-TEXT loop drops the last row.",
        "evidence": "for i in range(n-1):", "votes": "3-0",
        "reasons": ["ran"],
    }],
    "refuted": [],
    "design_questions": [],
    "edge_cases": [],
    "tables": [{"dimension": "traceability", "table": "| a |\n|---|\n| b |"}],
    "notes": [{"dimension": "security", "notes": "nothing ran"}],
    "dropped": [],
}


class RenderReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def render(self, result):
        src = self.base / "result.json"
        out = self.base / "report.md"
        src.write_text(json.dumps(result), encoding="utf-8")
        code, stdout, stderr = run("render_report.py", src, "--out", out)
        return code, out, stderr

    def test_valid_result_renders(self):
        code, out, stderr = self.render(RESULT)
        self.assertEqual(code, 0, stderr)
        text = out.read_text(encoding="utf-8")
        self.assertIn("UNIQUE-CLAIM-TEXT", text)
        self.assertIn("| a |", text)

    def test_unknown_shape_is_loud(self):
        bad = json.loads(json.dumps(RESULT))
        bad["tables"] = [{"dimension": "traceability", "tbl": "wrong key"}]
        code, out, stderr = self.render(bad)
        self.assertEqual(code, 1)  # rendered, but named the entry on stderr
        self.assertTrue(stderr.strip())
        self.assertTrue(out.exists())

    def test_bad_input_writes_nothing(self):
        src = self.base / "result.json"
        src.write_text("not json", encoding="utf-8")
        out = self.base / "report.md"
        code, _, _ = run("render_report.py", src, "--out", out)
        self.assertEqual(code, 2)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
