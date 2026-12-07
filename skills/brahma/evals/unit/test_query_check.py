"""query_check.py: dropped terms are caught; missing input fails closed."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from util import SCRIPTS, run

sys.path.insert(0, str(SCRIPTS))
import query_check


class QueryCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.terms = base / "do_not_use.txt"
        self.terms.write_text("acme university\n", encoding="utf-8")
        self.results = base / "r.json"

    def tearDown(self):
        self.tmp.cleanup()

    def write_results(self, payload):
        self.results.write_text(json.dumps(payload), encoding="utf-8")

    def test_hit_fails(self):
        self.write_results({"queries": ["Acme-University data warehouse"]})
        code, _, _ = run("query_check.py", "--terms", self.terms, "--results", self.results)
        self.assertEqual(code, 1)

    def test_clean_passes(self):
        self.write_results({"queries": ["generic data warehouse design"]})
        code, _, _ = run("query_check.py", "--terms", self.terms, "--results", self.results)
        self.assertEqual(code, 0)

    def test_missing_queries_fails_closed(self):
        self.write_results({"sources": []})
        code, _, _ = run("query_check.py", "--terms", self.terms, "--results", self.results)
        self.assertEqual(code, 2)

    def test_unreadable_results_fails_closed(self):
        self.results.write_text("not json", encoding="utf-8")
        code, _, _ = run("query_check.py", "--terms", self.terms, "--results", self.results)
        self.assertEqual(code, 2)


class OutboundRoutesTest(unittest.TestCase):
    def test_scholarly_routes_are_approved(self):
        for url in ("https://api.semanticscholar.org/graph/v1/paper/search?query=log+retention&limit=20",
                    "https://api.semanticscholar.org/graph/v1/paper/DOI:10.1145/1/citations?limit=20",
                    "https://api2.openreview.net/notes/search?term=log+retention&type=terms&content=all&source=forum",
                    "https://api.openalex.org/works?search=log+retention&filter=type:conference-paper"):
            self.assertEqual(query_check.validate_outbound(url, []), url)

    def test_unlisted_routes_are_refused(self):
        for url in ("https://dblp.org/search/publ/api?q=log",
                    "https://api.semanticscholar.org/graph/v1/author/search?query=x",
                    "https://scholar.google.com/scholar?q=log",
                    "http://api2.openreview.net/notes/search?term=log"):
            with self.assertRaises(ValueError):
                query_check.validate_outbound(url, [])

    def test_advisories_are_one_package_per_request(self):
        url = "https://api.github.com/advisories?ecosystem=pip&affects=structlog"
        self.assertEqual(query_check.validate_outbound(url, []), url)
        with self.assertRaises(ValueError):
            query_check.validate_outbound("https://api.github.com/advisories?ecosystem=pip&affects=structlog,loguru", [])

    def test_a_term_with_separators_fuses_within_a_token_only(self):
        for query in ("acme_log", "AcmeLogger setup", "https://x.org/acme-log.py", "the acme log viewer"):
            self.assertTrue(query_check.matches("acme_log", query), query)
        for query in ("batch acme logging", "https://x.org/?q=batch+acme+logging", "acme logs"):
            self.assertFalse(query_check.matches("acme_log", query), query)

    def test_a_name_written_as_words_also_matches_its_plural_and_possessive(self):
        for term, query in (("pat example", "pat examples blog"), ("acme university", "acme universitys logs"),
                            ("acme university", "acme universities logging"), ("acme university", "acme university's logs"),
                            ("acme university", "https://x.org/?q=acme+universities")):
            self.assertTrue(query_check.matches(term, query), query)
        for term, query in (("pat example", "pat exampled"), ("acme university", "acme universityx"),
                            ("secret-proj", "secret projects")):
            self.assertFalse(query_check.matches(term, query), query)

    def test_markdown_pages_are_saved_as_md(self):
        self.assertEqual(query_check.extension("text/markdown; charset=UTF-8"), ".md")

    def test_web_search_is_plain_words_without_withheld_terms(self):
        self.assertEqual(query_check.validate_search("structured log retention post-mortem", []),
                         "structured log retention post-mortem")
        for bad in ("acme university log retention", "https://example.com logs", "site:example.com logs",
                    "logs\x00retention", "", "x" * 401):
            with self.assertRaises(ValueError):
                query_check.validate_search(bad, ["acme university"])

    def test_semantic_scholar_key_goes_in_a_header_only(self):
        seen = {}

        class Opener:
            def open(self, request, timeout):
                seen["url"], seen["headers"] = request.full_url, dict(request.header_items())
                raise OSError("no network in tests")

        url = "https://api.semanticscholar.org/graph/v1/paper/search?query=logs"
        with patch.dict(os.environ, {"SEMANTIC_SCHOLAR_API_KEY": "test-key"}), self.assertRaises(OSError):
            query_check.fetch_outbound(url, [], Opener())
        self.assertEqual(seen["headers"].get("X-api-key"), "test-key")
        self.assertNotIn("test-key", seen["url"])
        with patch.dict(os.environ, {"SEMANTIC_SCHOLAR_API_KEY": "test-key"}), self.assertRaises(OSError):
            query_check.fetch_outbound("https://api.crossref.org/works?query=logs", [], Opener())
        self.assertNotIn("X-api-key", seen["headers"])


if __name__ == "__main__":
    unittest.main()
