"""research_check.py: the decision, frame and options are filled in; every crux has an evidence row;
citations come from captures; sources carry a kind; strong rows need two sources read in full and not
only vendor, blog or forum; open-source rows carry a maturity; only production projects are adopted."""
import json
import tempfile
import unittest
from pathlib import Path

from util import jout, run

RESEARCH = """# logs: research

## Decision

**Recommendation:** borrow the rotation idea and build it in-house; the evidence on cost is strong.

**Confidence:** medium (stable, but retention is thin)

**Runner-up:** adopt bigloglib, if building costs more than estimated.

**Strongest case against:** retention rules may need per-record deletes [1].

**What would change it:** if retention rules need per-record deletes, adopt bigloglib instead.

**Holds for:** the scope, scale and timeline below, and the requirements as of today.

**Adopt:** none

## Plan of action

1. **Settle retention** (decision; an hour, estimate): which records must be kept and how long. *Done when:* answered in the interview.
2. **Pilot tiered storage** (gate; two days, estimate; after 1): move one job's logs to cold storage [2]. *Done when:* the job's logs are readable from cold storage. *If it fails:* adopt bigloglib.
3. **Rotate in-house** (three days, estimate; after 2): reuse the rotation helper [L1] with tiering [3]. *Done when:* all 40 jobs rotate daily.

**Not doing:** per-record deletes, unless retention rules require them.

## Problem and frame

Whether and how to share log handling across jobs. Jobs lose logs today.

- **Scope:** batch jobs of one team.
- **Scale:** 40 jobs, about 10,000 records a day (estimate).
- **Timeline:** unknown

## Options

- Do nothing: keep per-job logging.
- Reuse: nothing found.
- Build: in-house handlers.
- Adopt: bigloglib.

## Cruxes

1. Crux 1: does tiered storage cut cost at this scale? (decides: build, adopt; rank: high)
2. Crux 2: do retention rules allow file rotation? (decides: build; rank: high)

### Not researched

3. Crux 3: log colours (rank: low)

## Evidence by crux

| Crux | Rank | Sources | Read in full | Agree or conflict | Strength | Leans to | Valid until |
|---|---|---|---|---|---|---|---|
| Crux 1: cost | high | [2], [3] | yes | agree | strong | build | 2029-12-07 |
| Crux 2: retention | high | [1] | abstract only | n/a | thin | neither | 2027-03-07 |

## Literature

Retention policies vary by regulation [1]. Tiered storage cuts cost [2, 3]. Handlers rotate files [4].

## Open source

| Project | Maturity | Legitimacy | Security | Runtime support | Licence | Source |
|---|---|---|---|---|---|---|
| bigloglib | production | ok | no open advisory; Scorecard 7 | meets 3.9 | MIT | [4] |
| tinylog | hobby | unconfirmed | none checked | meets 3.9 | MIT | [4] |
| bigl0glib | production | suspicious | none | meets 3.9 | MIT | [4] |

## In-house evidence

L1. libs/logkit/rotate.py:2-3 "def rotate(path): keep = 7"

## Sources

1. [personal-blog] A. Author, Log retention in practice, 2024. https://blog.example.com/retention
2. [peer-reviewed] B. Author, Tiered log storage, 2023. DOI 10.1145/1234567.7654321
3. [preprint] C. Author, Cold logs, 2025. arXiv:2501.01234
4. [code] D. Author, bigloglib handlers, 2025. https://raw.githubusercontent.com/o/bigloglib/main/h.py
"""


class ResearchCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.captures = self.root / "captures" / "001"
        self.captures.mkdir(parents=True)
        (self.captures / "002.json").write_text('{"doi": "10.1145/1234567.7654321"}', encoding="utf-8")
        (self.captures / "005.pdf").write_bytes(b"%PDF-1.7 /Subject (doi:10.1145/7777777.0000001) stream")
        index = [{"n": 1, "url": "https://blog.example.com/retention/", "status": "captured", "body": "001.html",
                  "text": "001.extracted.txt"},
                 {"n": 2, "url": "https://api.openalex.org/works?search=tiered", "status": "captured",
                  "body": "002.json"},
                 {"n": 3, "url": "https://arxiv.org/abs/2501.01234", "status": "captured", "body": "003.html"},
                 {"n": 4, "url": "https://raw.githubusercontent.com/o/bigloglib/main/h.py", "status": "captured",
                  "body": "004.txt"},
                 {"n": 5, "url": "https://papers.example.org/p.pdf", "status": "captured", "body": "005.pdf"},
                 {"n": 6, "url": "https://never.example.com/x", "status": "unavailable"}]
        (self.captures / "index.json").write_text(json.dumps(index), encoding="utf-8")
        (self.captures / "001.extracted.txt").write_text("retention text", encoding="utf-8")
        self.research = self.root / "research.md"
        self.results = self.root / "results"
        self.claims = self.root / "claims.json"
        (self.root / "libs/logkit").mkdir(parents=True)
        (self.root / "libs/logkit/rotate.py").write_text("import os\ndef rotate(path):\n    keep = 7\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, text, results=False, claims=None):
        self.research.write_text(text, encoding="utf-8")
        args = ["--research", self.research, "--captures", self.root / "captures", "--repo", self.root]
        if results:
            args += ["--results", self.results]
        if claims is not None:
            self.claims.write_text(json.dumps({"claims": claims}), encoding="utf-8")
            args += ["--claims", self.claims]
        code, out, err = run("research_check.py", *args)
        return code, jout(out)

    def test_captured_sources_pass(self):
        code, report = self.check(RESEARCH)
        self.assertEqual(code, 0, report)
        self.assertEqual(report["sources"], 4)

    def test_a_source_needs_one_captured_identifier(self):
        code, report = self.check(RESEARCH.replace("https://blog.example.com/retention", "https://never.example.com/x"))
        self.assertEqual(code, 1)
        self.assertEqual(report["unfetched"][0]["source"], 1)
        # a DOI seen only inside a captured PDF counts as fetched
        text = RESEARCH.replace("DOI 10.1145/1234567.7654321", "DOI 10.1145/7777777.0000001")
        code, report = self.check(text)
        self.assertEqual(code, 0, report)

    def test_kind_identifier_and_citation_are_required(self):
        text = RESEARCH.replace("3. [preprint] C. Author, Cold logs, 2025. arXiv:2501.01234", "3. C. Author, Cold logs, 2025.")
        code, report = self.check(text.replace("[1].", "[1] [7]."))
        self.assertEqual(code, 1)
        self.assertEqual((report["no_kind"], report["no_identifier"], report["unknown_citations"]), ([3], [3], [7]))

    def test_strong_rows_need_two_sources_read_in_full(self):
        for cell, problem in (("| [2] | yes |", "fewer than two"), ("| [2], [3] | abstract only |", "not read in full"),
                              ("| [2], [3] | not read |", "not read in full")):
            code, report = self.check(RESEARCH.replace("| [2], [3] | yes |", cell))
            self.assertEqual(code, 1, cell)
            self.assertIn(problem, report["strength_violations"][0]["problem"])

    def test_read_in_full_is_judged_per_source(self):
        # an abstract-only extra source does not void a strong row that still has two read in full
        text = RESEARCH.replace("| [2], [3] | yes |", "| [2], [3], [1] | yes for 2, 3; 1 abstract only |")
        code, report = self.check(text)
        self.assertEqual(report["strength_violations"], [], report)
        text = RESEARCH.replace("| [2], [3] | yes |", "| [2], [3] | yes for 2; 3 abstract only |")
        code, report = self.check(text)
        self.assertEqual(code, 1)
        self.assertIn("not read in full", report["strength_violations"][0]["problem"])

    def test_a_strong_row_cannot_say_its_sources_conflict(self):
        code, report = self.check(RESEARCH.replace("| yes | agree | strong |", "| yes | conflict: 2 says yes, 3 no | strong |"))
        self.assertEqual(code, 1)
        self.assertIn("sources conflict", report["strength_violations"][0]["problem"])

    def test_the_plan_of_action_is_required_and_checked(self):
        start, end = RESEARCH.index("## Plan of action"), RESEARCH.index("## Problem and frame")
        code, report = self.check(RESEARCH[:start] + RESEARCH[end:])
        self.assertEqual(code, 1)
        self.assertEqual(report["plan"], [{"problem": "no Plan of action"}])
        for old, new, problem in (
                (" [2]. *Done when:* the job's", ". *Done when:* the job's", "cites no source"),
                (" *If it fails:* adopt bigloglib.", "", "If it fails"),
                ("(gate; two days", "(two days", "no gate step"),
                ("**Not doing:** per-record deletes, unless retention rules require them.", "", "Not doing"),
                ("*Done when:* all 40 jobs rotate daily.", "", "no Done when")):
            code, report = self.check(RESEARCH.replace(old, new))
            self.assertEqual(code, 1, problem)
            self.assertIn(problem, json.dumps(report["plan"]), problem)
        # a do-nothing plan has a decision step and says why there is no gate
        plan = ("## Plan of action\n\n1. **Confirm nothing hurts** (decision; an hour, estimate): ask the owners. "
                "*Done when:* answered.\n\n**No gate:** nothing is built.\n\n**Not doing:** everything else.\n\n")
        code, report = self.check(RESEARCH[:start] + plan + RESEARCH[end:])
        self.assertEqual(report["plan"], [], report)

    def test_the_last_reader_must_be_able_to_act(self):
        reader = self.root / "reader_1.json"

        def check_with(payload):
            if payload is not None:
                reader.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
            self.research.write_text(RESEARCH, encoding="utf-8")
            code, out, _ = run("research_check.py", "--research", self.research, "--captures", self.root / "captures",
                               "--repo", self.root, "--reader", reader)
            return code, jout(out)

        ok = {"first_action": {"answer": "settle retention", "where": "Plan step 1"}, "done_signal": {},
              "questions_before_starting": [], "gaps": [{"section": "Options", "problem": "wordy", "blocks": False}],
              "can_act": True}
        code, report = check_with(ok)
        self.assertEqual((code, report["reader"]), (0, []), report)
        code, report = check_with(dict(ok, can_act=False))
        self.assertEqual(code, 1)
        self.assertIn("could not act", report["reader"][0]["problem"])
        code, report = check_with(dict(ok, gaps=[{"section": "Plan of action", "problem": "no gate", "blocks": True}]))
        self.assertEqual(code, 1)
        self.assertIn("blocks acting", report["reader"][0]["problem"])
        for bad in ("not json", {"gaps": []}):                    # fails closed
            code, report = check_with(bad)
            self.assertEqual(code, 1, bad)
        reader.unlink()
        code, report = check_with(None)
        self.assertEqual(code, 1)
        self.assertIn("cannot be read", report["reader"][0]["problem"])

    def test_an_unknown_problem_needs_a_do_nothing_answer(self):
        text = RESEARCH.replace("- **Scope:** batch jobs of one team.", "- **Problem:** unknown\n- **Scope:** batch jobs of one team.")
        code, report = self.check(text)
        self.assertEqual(code, 1)
        self.assertIn("problem is unknown", report["decision"][0]["problem"])
        code, report = self.check(text.replace("adopt bigloglib instead.", "adopt bigloglib instead. If no one is hurt today, doing nothing wins."))
        self.assertEqual(code, 0, report)

    def test_strong_rows_cannot_rest_on_vendor_blog_or_forum_only(self):
        text = RESEARCH.replace("[peer-reviewed] B.", "[vendor] B.").replace("[preprint] C.", "[forum] C.")
        code, report = self.check(text)
        self.assertEqual(code, 1)
        self.assertIn("vendor, blog or forum", report["strength_violations"][0]["problem"])

    def test_researcher_records_must_say_full_for_strong_rows(self):
        self.results.mkdir()
        (self.results / "1-1-literature.json").write_text(json.dumps({"sources": [
            {"url": "https://arxiv.org/abs/2501.01234", "doi": "10.1145/1234567.7654321", "read": "abstract"}]}),
            encoding="utf-8")
        code, report = self.check(RESEARCH, results=True)
        self.assertEqual(code, 1)
        self.assertIn("not read in full per the researcher", report["strength_violations"][0]["problem"])
        (self.results / "1-1-literature.json").write_text(json.dumps({"sources": [
            {"doi": "10.1145/1234567.7654321", "read": "full"}, {"url": "https://arxiv.org/abs/2501.01234", "read": "full"}]}),
            encoding="utf-8")
        code, report = self.check(RESEARCH, results=True)
        self.assertEqual(code, 0, report)

    def test_open_source_rows_need_a_maturity_and_only_production_is_adopted(self):
        code, report = self.check(RESEARCH.replace("| tinylog | hobby |", "| tinylog | maybe |"))
        self.assertEqual(code, 1)
        self.assertIn("is not one of", report["maturity"][0]["problem"])
        code, report = self.check(RESEARCH.replace("**Adopt:** none", "**Adopt:** tinylog"))
        self.assertEqual(code, 1)
        self.assertIn("not listed as production", report["maturity"][0]["problem"])
        code, report = self.check(RESEARCH.replace("**Adopt:** none", "**Adopt:** bigl0glib"))
        self.assertEqual(code, 1)                                   # production but suspicious
        self.assertIn("legitimacy ok", report["maturity"][0]["problem"])
        code, report = self.check(RESEARCH.replace("**Adopt:** none", "**Adopt:** bigloglib"))
        self.assertEqual(code, 0, report)
        # production and ok, but not on the target runtime or with an open advisory
        for old, new, why in (("| meets 3.9 | MIT | [4] |\n| tinylog", "| no: needs 3.10 | MIT | [4] |\n| tinylog", "Runtime support"),
                              ("| no open advisory; Scorecard 7 |", "| GHSA-xxxx open |", "Security")):
            code, report = self.check(RESEARCH.replace("**Adopt:** none", "**Adopt:** bigloglib").replace(old, new))
            self.assertEqual(code, 1, why)
            self.assertIn(why, report["maturity"][0]["problem"])
        code, report = self.check(RESEARCH.replace("**Adopt:** none\n", ""))
        self.assertIn("no **Adopt:** line", report["maturity"][0]["problem"])
        self.assertIn("no Adopt line", report["decision"][0]["problem"])

    def test_the_decision_needs_every_line_filled(self):
        for old, new, problem in (
                ("**Confidence:** medium (stable, but retention is thin)", "**Confidence:** maybe", "not one of"),
                ("**What would change it:** if retention rules need per-record deletes, adopt bigloglib instead.",
                 "**What would change it:**", "What would change it line is empty"),
                ("**Holds for:** the scope, scale and timeline below, and the requirements as of today.\n", "",
                 "no Holds for line")):
            code, report = self.check(RESEARCH.replace(old, new))
            self.assertEqual(code, 1, old)
            self.assertIn(problem, report["decision"][0]["problem"])

    def test_the_frame_needs_scope_scale_and_timeline_and_options_do_nothing(self):
        code, report = self.check(RESEARCH.replace("- **Scale:** 40 jobs, about 10,000 records a day (estimate).", "- **Scale:**"))
        self.assertEqual(code, 1)
        self.assertIn("scale", report["decision"][0]["problem"])
        code, report = self.check(RESEARCH.replace("- Do nothing: keep per-job logging.\n", ""))
        self.assertEqual(code, 1)
        self.assertIn("do nothing", report["decision"][0]["problem"])

    def test_every_crux_needs_an_evidence_row(self):
        code, report = self.check(RESEARCH.replace("| Crux 2: retention | high | [1] | abstract only | n/a | thin | neither | 2027-03-07 |\n", ""))
        self.assertEqual(code, 1)
        self.assertEqual(report["cruxes"], [{"crux": 2, "problem": "no row in Evidence by crux"}])

    def test_runner_up_and_strongest_case_against_are_required(self):
        code, report = self.check(RESEARCH.replace("**Runner-up:** adopt bigloglib, if building costs more than estimated.\n", ""))
        self.assertEqual(code, 1)
        self.assertIn("no Runner-up line", report["decision"][0]["problem"])

    def test_every_crux_row_needs_a_valid_until_date(self):
        code, report = self.check(RESEARCH.replace("| neither | 2027-03-07 |", "| neither | soon |"))
        self.assertEqual(code, 1)
        self.assertEqual(report["valid_until"][0]["row"], "Crux 2: retention")

    def test_legitimacy_is_required_for_open_source_rows(self):
        code, report = self.check(RESEARCH.replace("| tinylog | hobby | unconfirmed |", "| tinylog | hobby | fine |"))
        self.assertEqual(code, 1)
        self.assertIn("legitimacy 'fine'", report["maturity"][0]["problem"])

    def test_in_house_quotes_must_be_at_their_lines(self):
        text = RESEARCH.replace("| high | [2], [3] | yes |", "| high | [2], [L1] | yes |")
        code, report = self.check(text)
        self.assertEqual(code, 0, report)
        self.assertEqual(report["in_house"], [])
        code, report = self.check(text.replace('"def rotate(path): keep = 7"', '"keep = 30"'))
        self.assertEqual(report["in_house"][0]["problem"], "the quote is not in those lines")
        code, report = self.check(text.replace("rotate.py:2-3", "rotate.py:2-9"))
        self.assertIn("outside the file", report["in_house"][0]["problem"])
        code, report = self.check(text.replace("[2], [L1]", "[2], [L2]"))
        self.assertIn("L2", report["unknown_citations"])

    def test_the_claim_check_must_admit_two_sources_and_refute_nothing(self):
        def claim(cite, disposition, crux="Crux 1"):
            return {"claim": "tiered storage cuts cost", "crux": crux, "cites": [cite],
                    "checks": [{"cite": cite, "disposition": disposition, "capture": "x", "why": ""}]}
        code, report = self.check(RESEARCH, claims=[claim("2", "admit"), claim("3", "admit")])
        self.assertEqual(code, 0, report)
        code, report = self.check(RESEARCH, claims=[claim("2", "admit"), claim("3", "abstain")])
        self.assertEqual(code, 1)
        self.assertIn("admitted by the claim check", report["strength_violations"][0]["problem"])
        code, report = self.check(RESEARCH, claims=[claim("2", "admit"), claim("3", "admit"),
                                                    claim("1", "refute", "Decision")])
        self.assertEqual(code, 1)
        self.assertEqual(report["claims"][0]["problem"], "refuted by the claim check")

    def test_uncited_source_is_reported_but_passes(self):
        code, report = self.check(RESEARCH + "5. [official-docs] E. Org, Also read, 2024. https://blog.example.com/retention\n")
        self.assertEqual(code, 0, report)
        self.assertEqual(report["uncited"], [5])


if __name__ == "__main__":
    unittest.main()
