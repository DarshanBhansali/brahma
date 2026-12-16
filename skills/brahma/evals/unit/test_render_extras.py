"""render_report.py milestone-3 additions: scanner section, suppressed section, severity bar."""
import json
import tempfile
import unittest
from pathlib import Path

from util import run

RESULT = {
    "meta": {"branch": "feat", "base": "origin/main", "range": "a..b"},
    "numbers": {},
    "confirmed": [
        {"dimension": "functional_correctness", "title": "HIGH-FINDING", "file": "x.py",
         "lines": "10", "severity": "high", "claim": "High claim.", "evidence": "e",
         "votes": "3-0", "reasons": []},
        {"dimension": "functional_correctness", "title": "LOW-FINDING", "file": "x.py",
         "lines": "20", "severity": "low", "claim": "Low claim.", "evidence": "e",
         "votes": "3-0", "reasons": []},
    ],
    "refuted": [], "design_questions": [], "edge_cases": [],
    "tables": [], "notes": [], "dropped": [],
    "suppressed": [
        {"dimension": "data_secrets_hygiene", "title": "SUPPRESSED-FINDING", "file": "d.md",
         "lines": "5", "severity": "low", "claim": "Declined before.", "from": "confirmed",
         "matched": {"title": "Old decline", "date": "2026-12-01", "similarity": 0.7,
                     "reason": "stop-gap"}},
    ],
    "below_confidence": [
        {"dimension": "hunt:logic_state", "title": "LONELY-HUNCH", "file": "y.py", "lines": "4",
         "severity": "medium", "claim": "Only one pass saw it.", "confidence": 1, "needed": 2},
    ],
    "arbiter": {
        "ran": True, "final_read": True,
        "rulings": [{"title": "HIGH-FINDING", "file": "x.py", "before": "partly",
                     "ruling": "confirm", "note": "The corrected claim holds."}],
        "observations": [{"title": "ARBITER-OBS", "file": "z.py", "lines": "1",
                          "note": "Same mistake in two files."}],
        "note": "Sound overall.",
    },
}
SCAN = {"hits": [{"class": "secrets", "file": "a.py", "line": 3, "pattern": "p"}],
        "counts": {"secrets": 1}}


class RenderExtrasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def render(self, *extra):
        src = self.base / "result.json"
        out = self.base / "report.md"
        src.write_text(json.dumps(RESULT), encoding="utf-8")
        code, _, stderr = run("render_report.py", src, "--out", out, *extra)
        return code, (out.read_text(encoding="utf-8") if out.exists() else ""), stderr

    def test_scanner_and_suppressed_sections(self):
        scan = self.base / "scan.json"
        scan.write_text(json.dumps(SCAN), encoding="utf-8")
        code, text, stderr = self.render("--scanner", scan)
        self.assertEqual(code, 0, stderr)
        self.assertIn("**secrets** a.py:3", text)
        self.assertIn("SUPPRESSED-FINDING", text)
        self.assertIn("Old decline", text)

    def test_no_scanner_says_not_run(self):
        code, text, stderr = self.render()
        self.assertEqual(code, 0, stderr)
        self.assertIn("_Scanner not run._", text)

    def test_arbiter_and_confidence_sections(self):
        code, text, stderr = self.render()
        self.assertEqual(code, 0, stderr)
        self.assertIn("partly -> confirm", text)
        self.assertIn("ARBITER-OBS", text)
        self.assertIn("UNVERIFIED", text)
        self.assertIn("LONELY-HUNCH", text)
        self.assertIn("[1 of 2 passes]", text)

    def test_no_arbiter_says_so(self):
        import json as _json
        bare = {k: v for k, v in RESULT.items() if k not in ("arbiter", "below_confidence")}
        src = self.base / "result.json"
        out = self.base / "report.md"
        src.write_text(_json.dumps(bare), encoding="utf-8")
        code, _, stderr = run("render_report.py", src, "--out", out)
        self.assertEqual(code, 0, stderr)
        text = out.read_text(encoding="utf-8")
        self.assertIn("_Arbiter did not run._", text)
        self.assertIn("_None._", text)

    def test_min_severity_moves_low_below_bar(self):
        code, text, stderr = self.render("--min-severity", "medium")
        self.assertEqual(code, 0, stderr)
        table_part, _, below = text.partition("Below the severity bar")
        self.assertIn("HIGH-FINDING", table_part)
        self.assertNotIn("LOW-FINDING", table_part)
        self.assertIn("LOW-FINDING", below)

    def test_default_shows_everything_in_table(self):
        code, text, stderr = self.render()
        self.assertEqual(code, 0, stderr)
        self.assertIn("LOW-FINDING", text)
        self.assertNotIn("Below the severity bar", text)


if __name__ == "__main__":
    unittest.main()
