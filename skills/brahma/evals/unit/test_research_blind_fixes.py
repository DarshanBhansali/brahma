"""Fixes from the blind run: second-opinion labels map back, split routes render, planning returns
pass the query check, PDFs get text, web searches save without retyping, and watched packages are
re-checked."""
import datetime
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

from util import SCRIPTS
from test_research_tools import BRIEF

sys.path.insert(0, str(SCRIPTS))
import query_check
import research_brief
import research_recheck


class SecondOpinionLabelsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.spec = Path(self.tmp.name)
        self.results = self.spec / "results"
        self.results.mkdir()
        (self.results / "1-2-literature.json").write_text(json.dumps({"crux_views": [
            {"crux": "Crux 1", "favours": "C", "confidence": "high"}]}), encoding="utf-8")
        (self.results / "1-2-second.json").write_text(json.dumps({"crux_views": [
            {"crux": "Crux 1", "favours": "Approach 2", "confidence": "high"}]}), encoding="utf-8")

    def test_neutral_labels_are_mapped_back_with_the_key(self):
        report = research_brief.views(self.results, {"A": "Approach 1", "C": "Approach 2"})
        self.assertEqual(report["Crux 1"]["views"]["1-2-second"]["favours"], "C")
        self.assertEqual(report["Crux 1"]["second_opinion_differs"], [])

    def test_the_key_is_found_beside_the_results_by_default(self):
        (self.spec / "run").mkdir()
        (self.spec / "run/second_key.json").write_text(json.dumps({"C": "Approach 1", "D": "Approach 2"}),
                                                       encoding="utf-8")
        self.assertEqual(research_brief.views(self.results)["Crux 1"]["second_opinion_differs"], ["1-2-second"])


class RoutesTest(unittest.TestCase):
    def test_a_split_assignment_gets_its_routes(self):
        text, _ = research_brief.render(BRIEF, "literature", routes="arXiv and Semantic Scholar only")
        self.assertIn("Your routes for this assignment", text)
        self.assertIn("arXiv and Semantic Scholar only", text)
        self.assertNotIn("{{ROUTES}}", research_brief.render(BRIEF, "literature")[0])


class ReturnQueriesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "r.json"

    def check(self, payload):
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        return query_check.check_file(self.path, ["acme university"])

    def test_a_planning_return_with_no_queries_is_checked_by_its_proposed_reads(self):
        entry = self.check({"queries": [], "sources": [], "next_reads": [
            {"request": "https://export.arxiv.org/api/query?search_query=all:logging"},
            {"request": {"web_search": "acme university logging"}}]})
        self.assertIsNone(entry["error"])
        self.assertEqual(entry["checked"], 2)
        self.assertEqual([h["query"] for h in entry["hits"]], [2])

    def test_empty_queries_with_sources_still_fail_closed(self):
        self.assertIsNotNone(self.check({"queries": [], "sources": [{"n": 1}]})["error"])
        self.assertIsNotNone(self.check({"queries": [], "sources": []})["error"])  # nothing to check at all


def tiny_pdf(text_ops):
    stream = zlib.compress(text_ops)
    head = b"%PDF-1.4\n1 0 obj << /Length " + str(len(stream)).encode() + b" /Filter /FlateDecode >>\nstream\n"
    return head + stream + b"\nendstream\nendobj\n2 0 obj << /Length 4 >>\nstream\n\x00\x01\x02\x03\nendstream\nendobj\n%%EOF\n"


class PdfTextTest(unittest.TestCase):
    def test_text_shown_in_content_streams_is_extracted(self):
        sentence = b"Logging practices in open source projects show frequent changes to log statements"
        ops = (b"BT /F1 10 Tf (" + sentence + b") Tj T* [(Rotating)-300(files)] TJ ET\n") * 5
        text = query_check.pdf_text(tiny_pdf(ops))
        self.assertIn("Logging practices in open source", text)
        self.assertIn("Rotating files", text)

    def test_unreadable_or_short_text_gives_none(self):
        self.assertIsNone(query_check.pdf_text(tiny_pdf(b"BT (x) Tj ET")))
        self.assertIsNone(query_check.pdf_text(tiny_pdf(b"BT (\x01\x02\x03\x04\x05\x06\x07) Tj ET\n" * 60)))


class SaveSearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        (self.repo / ".git/info/exclude").write_text(".claude/specs/\n", encoding="utf-8")
        self.captures = self.repo / ".claude/specs/logs/captures"
        self.captures.mkdir(parents=True)
        self.request = self.captures / "s01.json"
        self.request.write_text(json.dumps({"web_search": "structured logging retention"}), encoding="utf-8")
        self.approval = hashlib.sha256(self.request.read_bytes()).hexdigest()
        self.output = self.repo / "host.txt"
        self.output.write_text('Web search results for query: "structured logging retention"\n\nLinks: '
                               '[{"title":"Log retention","url":"https://example.com/a"},{"title":"B","url":"https://example.org/b"}]'
                               '\n\nA summary of what the results say.', encoding="utf-8")

    def test_the_host_output_becomes_a_search_batch(self):
        result = query_check.save_search(self.repo, self.captures / "s01", self.request, self.output, [],
                                         approval=self.approval)
        self.assertEqual(result, {"query": "structured logging retention", "results": 2})
        saved = json.loads((self.captures / "s01/001.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["results"][1]["url"], "https://example.org/b")
        self.assertIn("A summary of what the results say.", saved["host_summary"])
        index = json.loads((self.captures / "s01/index.json").read_text(encoding="utf-8"))
        self.assertEqual(index[0]["status"], "search")              # leads, never counted as fetched

    def test_a_withheld_term_or_a_url_request_is_refused(self):
        with self.assertRaises(ValueError):
            query_check.save_search(self.repo, self.captures / "s02", self.request, self.output, ["retention"],
                                    approval=self.approval)
        with self.assertRaisesRegex(ValueError, "approved bytes"):
            query_check.save_search(self.repo, self.captures / "s04", self.request, self.output, [])
        self.request.write_text(json.dumps("https://example.com/a"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not a web search"):
            query_check.save_search(self.repo, self.captures / "s03", self.request, self.output, [])


class WatchRecheckTest(unittest.TestCase):
    def test_watched_packages_are_reported_apart_from_adopted_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "index.json").write_text(json.dumps([
                {"n": 1, "url": "https://api.github.com/advisories?ecosystem=pip&affects=ecs-logging",
                 "status": "captured", "body": "001.json"}]), encoding="utf-8")
            (folder / "001.json").write_text(json.dumps([{"ghsa_id": "GHSA-new"}]), encoding="utf-8")
            recheck = {"valid_until": "2027-03-07", "packages": [],
                       "watch": [{"name": "ecs-logging", "ecosystem": "pip", "advisories": []}]}
            report = research_recheck.compare(recheck, folder, datetime.date(2027, 1, 1))
            self.assertEqual(report["watch_new_advisories"], {"ecs-logging": ["GHSA-new"]})
            self.assertEqual(report["new_advisories"], {})


if __name__ == "__main__":
    unittest.main()
