"""research_page.py: research.md drawn as one page; every template section rendered, a missing section
shown as missing, content escaped, option letters in their own column, and no text the record lacks."""
import html
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

from util import SCRIPTS, run

spec = importlib.util.spec_from_file_location("research_page", SCRIPTS / "research_page.py")
research_page = importlib.util.module_from_spec(spec)
spec.loader.exec_module(research_page)

# A synthetic research.md: a made-up decision about caching report queries.
GOOD = """# report-cache: research

Author: Quill Tester

Written 2030-01-15. Every source below was fetched, its title matched and its summary checked against the abstract or page.

## Decision

**Recommendation:** Medium confidence: adopt the shelf store (option C) for nightly reports, keeping the rollup job as it is [1][2].

**Confidence:** medium. Crux 1 is strong; Crux 2 is thin.

**Runner-up:** option B, the rollup job extended, because it needs no new parts [3].

**Strongest case against:** a shelf store adds a moving part the team has not run before [2].

**What would change it:**
- If reports must be fresher than an hour, B wins.
- Doing nothing wins if fewer than ten reports a day are slow.

**Holds for:** one analytics team, forty reports a night, through autumn 2030.

**Adopt:** none

## Plan of action

1. **Agree the freshness target** (decision; 1 hour, estimate): the owner picks a freshness target. *Done when:* the target is written down.
2. **Trial the shelf store** (gate; 2 days, estimate; after 1): run nightly reports through it [1]. *Done when:* every report renders from the store. *If it fails:* fall back to B.
3. **Move all reports** (rollout; 1 week, estimate; after 2): switch the rest [L1]. *Done when:* the slow-report alarm stays quiet for a week.

**Not doing:** a hosted warehouse; it comes back if reports pass two hundred a night.

## Problem and frame

Should nightly reports read from a shelf store instead of the live tables? Put as a decision: whether and how to cache report queries.

- **Problem:** nightly reports time out twice a week, for the analytics team.
- **Scope:** nightly reports only; ad hoc queries are out.
- **Scale:** forty reports a night now, eighty expected (estimate).
- **Timeline:** needed by spring 2030; lasts three years.
- **Better means:** fewer timeouts, then less upkeep.

## Requirements

1. Requirement 1: no timeouts: every nightly report finishes (your answer).
2. Requirement 2: low upkeep: one person can run it (inferred).

## Options

- Do nothing (A): keep the live tables and the timeouts.
- Reuse the rollup job (B): extend the rollup job in `jobs/rollup` to cover every report.
- Adopt a shelf store (C): put a shelf store between the reports and the tables.

## Cruxes

1. Crux 1: does a shelf store keep forty nightly reports under a minute each? (decides: B, C; rank: high)
2. Crux 2: can one person keep the store running? (decides: A, C; rank: high)
3. Crux 3 (local): how many reports are slow today? (decides: A; rank: high; answered in the interview)

### Not researched

Report styling: it would not change the decision.

## Evidence by crux

| Crux | Rank | Sources | Read in full | Agree or conflict | Strength | Leans to | Valid until |
|---|---|---|---|---|---|---|---|
| Crux 1: speed under load | high | 1, 2 | 1 yes; 2 yes | agree: both measured sub-minute reads | strong | C | 2030-04-15 |
| Crux 2: upkeep | high | 3 | 3 yes | one practitioner report | thin | neither | 2032-01-15 |
| Crux 3 (local) | high | – | – | Local: answered in the interview | none | – | 2030-04-15 |

### What the research could not establish

- **Crux 2:** no second account of running a shelf store with one person.

## Comparison table

| Approach | Maturity | Requirement 1: no timeouts | Requirement 2: low upkeep | Cost to borrow | Sources |
|---|---|---|---|---|---|
| Do nothing (A) | production | no: timeouts stay | meets | none | – |
| Standard library / in-house: the rollup job (B) | production | partial: slow reports remain | meets: already run | a week | 3 |
| Shelf store (C) | production | meets: sub-minute reads | unknown: one account | trial | 1, 2 |

Every approach meets the audit rule alike.

## Borrow-or-adopt detail

Borrow the warm-up idea from the shelf store's guide [1].

## Literature

- Read-through caches cut report latency in one study [1].

## Articles and news

- A practitioner ran a shelf store for a year with one person [3].

## Open source

| Project | Maturity | Bus factor | Legitimacy | Security | Licence | Last release | Maintenance | Size | Dependencies | Runtime support | How it solves it | Cost to borrow | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| shelfstore | production | organisation | ok | no open advisory | MIT | 4.1 (2029-11-02) | active | medium | none | yes: Linux | read-through cache | trial | [2] |

## Open questions for the interview

- What freshness do report readers need?

## In-house evidence

L1. jobs/rollup/run.py:10-12 "the rollup runs at two each night"

## Sources

1. [peer-reviewed] A. Writer, B. Writer. "Read-Through Caching for Reports." Journal of Examples, 2028. https://example.org/papers/read-through
2. [official-docs] Shelfstore project. "Operations Guide." Read 2030-01. https://example.org/shelfstore/ops
3. [personal-blog] C. Blogger. "A Year with a Shelf Store." 2029-06-01. https://example.org/blog/year
"""


def render(text):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "research.md", Path(tmp) / "research.html"
        src.write_text(text, encoding="utf-8")
        code, stdout, stderr = run("research_page.py", "--research", src, "--html", out)
        page = out.read_text(encoding="utf-8") if out.exists() else ""
    return code, stdout, stderr, page


def visible(page):
    """The page's text as a reader sees it: no style, script, tags or attributes."""
    body = re.sub(r"<(style|script)\b.*?</\1>", " ", page, flags=re.S)
    body = re.sub(r"<head>.*?</head>", " ", body, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", body))


def words(text):
    return {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z']*", text)}  # a hyphen splits: [peer-reviewed] shows as peer reviewed


def drop(text, title):
    """research.md without one "## title" section."""
    return re.sub(rf"^## {re.escape(title)}\s*$.*?(?=^## |\Z)", "", text, flags=re.M | re.S)


class ResearchPage(unittest.TestCase):
    def test_every_section_renders(self):
        code, stdout, stderr, page = render(GOOD)
        self.assertEqual(code, 0, stderr)
        self.assertIn("0 sections missing", stdout)
        text = " ".join(visible(page).split())
        for piece in ("Should nightly reports read from a shelf store instead of the live tables?",  # h1
                      "Quill Tester",                                       # author
                      "Adopt the shelf store for nightly reports, keeping the rollup job as it is",  # short answer
                      "option B, the rollup job extended",                  # runner-up
                      "a shelf store adds a moving part",                   # strongest case against
                      "If reports must be fresher than an hour, B wins.",   # what would change it
                      "one analytics team, forty reports a night",          # holds for
                      "Trial the shelf store", "fall back to B",            # plan of action
                      "a hosted warehouse",                                 # not doing
                      "nightly reports time out twice a week",              # problem
                      "every nightly report finishes",                      # requirements
                      "extend the rollup job in",                           # options
                      "does a shelf store keep forty nightly reports under a minute each?",  # cruxes
                      "Speed under load", "both measured sub-minute reads", # evidence
                      "Report styling",                                     # not researched
                      "no second account of running a shelf store",         # could not establish
                      "timeouts stay", "Every approach meets the audit rule alike.",  # comparison
                      "warm-up idea", "Read-through caches cut", "ran a shelf store for a year",
                      "read-through cache",                                 # open source
                      "What freshness do report readers need?",             # open questions
                      "the rollup runs at two each night",                  # in-house
                      "Read-Through Caching for Reports", "Operations Guide"):  # sources
            self.assertIn(piece, text)
        self.assertIn('<h1>Should nightly reports read', page)
        self.assertRegex(page, r'<p class="byline">By <b>Quill Tester</b>')
        self.assertIn('href="https://example.org/papers/read-through"', page)
        self.assertIn('id="s-1"', page)
        self.assertIn('href="#s-1"', page)
        self.assertIn('id="l-1"', page)
        self.assertIn('<details class="src">', page)  # sources are collapsible
        self.assertRegex(page, r'<div class="c meets"><b>meets</b>sub-minute reads')
        self.assertRegex(page, r'<div class="c partial"><b>partial</b>')
        self.assertRegex(page, r'<div class="c no"><b>no</b>timeouts stay')
        self.assertRegex(page, r'<div class="c unknown"><b>unknown</b>')
        self.assertRegex(page, r'<span class="pill strong">strong</span>')
        self.assertRegex(page, r'<span class="pill thin">thin</span>')
        self.assertRegex(page, r'<span class="pill local">local</span>')
        self.assertIn("Leans to: <b>C</b>", page)
        self.assertRegex(page, r'<li class="gate"><div class="sn">2</div>')

    def test_summary_strip_has_no_bare_letter(self):
        _, _, _, page = render(GOOD)
        strip = re.search(r'<div class="stats">(.*?)</div></div>(?=<nav)', page, re.S).group(1)
        values = re.findall(r"<strong>(.*?)</strong>", strip)
        self.assertEqual(values[0], "Adopt the shelf store for nightly reports, keeping the rollup job as it is")
        self.assertEqual(values[1], "Medium: 1 of 2 high-rank questions strong")
        self.assertEqual(values[3], "2030-04-15")
        for value in values:
            self.assertNotRegex(value, r"(?<![\w-])[A-Z](?![\w-])", "a bare option letter in the strip")

    def test_short_answer_line_wins(self):
        text = GOOD.replace("**Confidence:**", "**Short answer:** Cache the nightly reports.\n\n**Confidence:**")
        _, _, _, page = render(text)
        self.assertIn("<span>Short answer</span>Cache the nightly reports.</p>", page)

    def test_short_answer_line_is_never_cut(self):
        for line in ("Stay with the rollup job. Keep the schedule; change what it reads from.",
                     "Cache the reports: the shelf store, not the warehouse, because upkeep matters."):
            with self.subTest(line=line):
                text = GOOD.replace("**Confidence:**", f"**Short answer:** {line}\n\n**Confidence:**")
                _, _, _, page = render(text)
                shown = html.escape(line, quote=True)
                self.assertIn(f"<span>Short answer</span>{shown}</p>", page)
                strip = re.search(r'<div class="stats">(.*?)</div></div>(?=<nav)', page, re.S).group(1)
                self.assertEqual(re.findall(r"<strong>(.*?)</strong>", strip)[0], shown)

    def test_fallback_cuts_at_the_first_sentence_only(self):
        text = GOOD.replace(
            "**Recommendation:** Medium confidence: adopt the shelf store (option C) for nightly reports, keeping the rollup job as it is [1][2].",
            "**Recommendation:** Medium confidence: adopt the shelf store (option C); keep the rollup job: it works [1]. Then review in spring.")
        _, _, _, page = render(text)
        self.assertIn("<span>Short answer</span>Adopt the shelf store; keep the rollup job: it works</p>", page)

    def test_question_and_requirements_come_first(self):
        _, _, _, page = render(GOOD)
        h1 = page.index("<h1>")
        byline = page.index('class="byline"')
        question = page.index("Should nightly reports read from a shelf store instead of the live tables? "
                              "Put as a decision: whether and how to cache report queries.", byline)
        reqs = page.index('<ol class="reqs">')
        answer = page.index('<p class="answer">')
        strip = page.index('<div class="stats">')
        decision = page.index('id="decision"')
        self.assertTrue(h1 < byline < question < reqs < answer < strip < decision)
        self.assertIn('<p class="jl">Judged against these requirements:</p>', page)
        listed = re.findall(r'<li value="(\d+)"><b>(.*?)</b> (.*?)</li>', page[reqs:answer])
        # number and short name in bold, then the rest of the line; the origin in brackets is dropped
        self.assertEqual(listed, [("1", "No timeouts:", "every nightly report finishes"),
                                  ("2", "Low upkeep:", "one person can run it")])

    def test_missing_requirements_show_as_missing_up_front(self):
        _, _, _, page = render(drop(GOOD, "Requirements"))
        note = '<p class="missing">research.md has no section &ldquo;Requirements&rdquo;.</p>'
        self.assertLess(page.index(note), page.index('<p class="answer">'))
        self.assertNotIn('<ol class="reqs">', page)

    def test_option_letters_in_their_own_column(self):
        _, _, _, page = render(GOOD)
        rows = re.findall(r'<tr class="(\w*)"><td class="opt">([A-Z]?)</td><td class="ap">(.*?)</td>', page)
        self.assertEqual([(cls, letter) for cls, letter, _ in rows], [("", "A"), ("", "B"), ("lead", "C")])
        for _, _, name in rows:
            self.assertNotRegex(name, r"\([A-Z]\)")
        self.assertIn("Shelf store<small>production · recommended</small>", page)
        self.assertIn("runner-up", rows[1][2])

    def test_missing_section_shows_as_missing(self):
        for title in ("Cruxes", "Comparison table", "Sources", "Plan of action", "Decision", "Open source"):
            with self.subTest(title=title):
                code, stdout, _, page = render(drop(GOOD, title))
                self.assertEqual(code, 0)
                self.assertIn(f"no section {title!r}", stdout)
                self.assertIn(f'<p class="missing">research.md has no section &ldquo;{html.escape(title)}&rdquo;.</p>', page)

    def test_empty_section_shows_as_empty(self):
        text = GOOD.replace("- What freshness do report readers need?", "<!-- the template's guidance -->")
        _, stdout, _, page = render(text)
        self.assertIn("section 'Open questions for the interview' is empty", stdout)
        self.assertIn("This section of research.md is empty: &ldquo;Open questions for the interview&rdquo;", page)
        self.assertNotIn("the template's guidance", page)

    def test_missing_frame_falls_back_to_title_and_author_is_optional(self):
        text = drop(GOOD, "Problem and frame").replace("Author: Quill Tester\n", "")
        _, _, _, page = render(text)
        self.assertIn("<h1>report-cache: research</h1>", page)
        self.assertNotIn('class="byline"', page)

    def test_decision_sentence_becomes_question(self):
        text = GOOD.replace("Should nightly reports read from a shelf store instead of the live tables? Put as a decision: ", "")
        _, _, _, page = render(text)
        self.assertIn("<h1>Whether and how to cache report queries?</h1>", page)

    def test_html_is_escaped(self):
        text = (GOOD.replace("keep the live tables and the timeouts", "keep <script>alert(1)</script> & \"quotes\"")
                .replace("timeouts stay", "timeouts <b>stay</b> & <img src=x onerror=alert(2)>")
                .replace("Author: Quill Tester", "Author: Q <i>&</i> T")
                .replace('"Operations Guide."', '"Ops <guide> & more."'))
        _, _, _, page = render(text)
        self.assertNotIn("<script>alert(1)", page)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn("<b>stay</b>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;quotes&quot;", page)
        self.assertIn("&lt;img src=x onerror=alert(2)&gt;", page)
        self.assertIn("Q &lt;i&gt;&amp;&lt;/i&gt; T", page)
        self.assertIn("Ops &lt;guide&gt; &amp; more", page)

    def test_no_text_the_record_lacks(self):
        _, _, _, page = render(GOOD)
        allowed = words(GOOD) | words(" ".join(research_page.LABELS.values()))
        extra = words(visible(page)) - allowed
        self.assertEqual(extra, set(), f"page words not in research.md or the fixed labels: {sorted(extra)}")

    def test_nothing_from_other_spec_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "research.md").write_text(GOOD, encoding="utf-8")
            (folder / "plan.md").write_text("# report-cache: plan\n\nPLANSENTINEL milestone\n", encoding="utf-8")
            (folder / "requirements.md").write_text("# report-cache\n\nREQSENTINEL goal\n", encoding="utf-8")
            code, _, _ = run("research_page.py", "--research", folder / "research.md", "--html", folder / "research.html")
            page = (folder / "research.html").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertNotIn("PLANSENTINEL", page)
        self.assertNotIn("REQSENTINEL", page)

    def test_template_renders_without_inventing(self):
        template = (SCRIPTS.parent / "assets" / "research_template.md").read_text(encoding="utf-8")
        code, _, _, page = render(template)
        self.assertEqual(code, 0)
        self.assertNotIn("<!--", visible(page))
        self.assertNotIn("The option, in one sentence", page)  # template guidance stays out

    def test_same_record_same_bytes(self):
        # republishing is skipped when research.html's SHA-256 matches the last published one
        first, second = render(GOOD)[3], render(GOOD)[3]
        self.assertTrue(first)
        self.assertEqual(first, second)

    def test_missing_file(self):
        code, _, stderr = run("research_page.py", "--research", "no-such-research.md", "--html", "x.html")
        self.assertEqual(code, 2)
        self.assertIn("not found", stderr)


if __name__ == "__main__":
    unittest.main()
