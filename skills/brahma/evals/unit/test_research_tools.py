"""save_return.py saves an agent's return verbatim and never overwrites; research_brief.py renders
briefs from public_brief.json, hides option names from the second opinion and compares crux views."""
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

from util import SCRIPTS, jout, run

sys.path.insert(0, str(SCRIPTS))
import research_brief

BRIEF = {
    "decision": "whether and how to standardize logging across many batch jobs",
    "frame": ["Scope: one team's jobs.", "Scale: 40 jobs, 10,000 records a day (estimate)."],
    "options": [{"id": "A", "text": "Do nothing."}, {"id": "B", "text": "An existing in-house library that writes files."},
                {"id": "C", "text": "Build a thin layer."}, {"id": "D", "text": "Adopt a package."}],
    "cruxes": [{"n": 1, "rank": "high", "decides": "B, C vs D", "text": "Is the standard library enough?"},
               {"n": 2, "rank": "medium", "decides": "how", "text": "Partition drop or batched DELETE?"}],
    "not_researched": ["import time"],
    "requirements": ["Runs on Python 3.9."],
    "user_sources": ["https://raw.githubusercontent.com/python/cpython/3.9/Doc/library/logging.rst"],
    "avoid_terms": ["VendorDB"],
}


def transcript(path, final):
    lines = [{"message": {"role": "user", "content": [{"type": "text", "text": "brief"}]}},
             {"message": {"role": "assistant", "content": [{"type": "text", "text": "thinking aloud"}]}},
             {"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "SubagentHandback",
                                                            "input": {"report": final}}]}}]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")


class SaveReturnTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.projects = self.root / "projects"

    def test_the_final_handback_is_saved_verbatim_once(self):
        body = '{"sources": [{"n": 1}], "next_reads": []}'
        transcript(self.projects / "p" / "s" / "subagents" / "agent-abc.jsonl", "```json\n" + body + "\n```")
        out = self.root / "results" / "1-0-literature.json"
        code, stdout, _ = run("save_return.py", "--agent", "abc", "--projects-dir", self.projects, "--out", out)
        self.assertEqual(code, 0, stdout)
        self.assertEqual(out.read_text(encoding="utf-8"), body)
        self.assertEqual(jout(stdout)["sources"], 1)
        code, stdout, _ = run("save_return.py", "--agent", "abc", "--projects-dir", self.projects, "--out", out)
        self.assertEqual(code, 1)
        self.assertIn("never overwritten", jout(stdout)["error"])

    def test_a_return_that_is_not_json_is_refused(self):
        path = self.projects / "p" / "s" / "subagents" / "agent-bad.jsonl"
        transcript(path, "Here are my findings: none.")
        code, stdout, _ = run("save_return.py", "--transcript", path, "--out", self.root / "x.json")
        self.assertEqual(code, 1)
        self.assertFalse((self.root / "x.json").exists())
        code, stdout, _ = run("save_return.py", "--agent", "missing", "--projects-dir", self.projects,
                              "--out", self.root / "y.json")
        self.assertEqual(code, 2)


class ResearchBriefTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.brief = self.root / "public_brief.json"
        self.brief.write_text(json.dumps(BRIEF), encoding="utf-8")

    def test_render_fills_every_placeholder_once(self):
        text, key = research_brief.render(BRIEF, "literature", "PLANNING PASS")
        self.assertIsNone(key)
        self.assertNotIn("{{", text)
        self.assertEqual(text.count("Is the standard library enough?"), 1)
        self.assertIn("- B. An existing in-house library", text)
        self.assertIn("Not researched (low): import time", text)
        self.assertIn("VendorDB", text)

    def test_second_opinion_sees_high_cruxes_and_neutral_shuffled_options(self):
        text, key = research_brief.render(BRIEF, "literature, articles, open_source", "", second=True,
                                          rng=random.Random(3))
        self.assertEqual(sorted(key), ["A", "B", "C", "D"])
        self.assertNotIn("- B. ", text)
        self.assertIn("Approach 1.", text)
        self.assertNotIn("Partition drop", text)
        self.assertIn(f"decides {key['B']}, {key['C']} vs {key['D']}", text)

    def test_render_refuses_withheld_terms_and_needs_a_key_file(self):
        terms = self.root / "do_not_use.txt"
        terms.write_text("in-house library\n", encoding="utf-8")
        code, stdout, _ = run("research_brief.py", "render", "--brief", self.brief, "--type", "literature",
                              "--terms", terms, "--out", self.root / "b.md")
        self.assertEqual(code, 1)
        self.assertFalse((self.root / "b.md").exists())
        code, stdout, _ = run("research_brief.py", "render", "--brief", self.brief, "--type", "literature",
                              "--second-opinion", "--out", self.root / "s.md")
        self.assertEqual(code, 2)

    def test_views_flag_a_second_opinion_that_leans_elsewhere(self):
        results = self.root / "results"
        results.mkdir()
        (results / "1-2-literature.json").write_text(json.dumps({"crux_views": [
            {"crux": "Crux 1", "favours": "B", "confidence": "high"}]}), encoding="utf-8")
        (results / "1-2-second.json").write_text(json.dumps({"crux_views": [
            {"crux": "Crux 1", "favours": "D", "confidence": "medium"}]}), encoding="utf-8")
        report = research_brief.views(results)
        self.assertEqual(report["Crux 1"]["second_opinion_differs"], ["1-2-second"])


if __name__ == "__main__":
    unittest.main()
