"""plan_check.py: the phased plan shape, its waves and drawing; example headings are not milestones;
reused or renumbered IDs, dependency cycles and file paths fail."""
import re
import tempfile
import unittest
from pathlib import Path

from util import SKILL, jout, run

GOOD = """# sample: plan

Plan size: phased plan because two parts change.
Requirements: requirements.md, checks 1-4.

<!-- An example the template carries, never a milestone:
| ID | Outcome |
| P9-M9 | example |
### P9-M9: example
- [ ] a checkbox -->

## Phases

| Phase | Goal | Checkpoint | Detail |
|---|---|---|---|
| P1 | The logger records the run's packages | Checks 1-2 pass | detailed |
| P2 | The report shows what changed | Check 3 and check 4 pass | outline |

## Milestones

| ID | Outcome | Needs | Uses if present | Parallel | Size | Checks |
|---|---|---|---|---|---|---|
| P1-M1 | A run records its packages | - | - | yes | S | 1 |
| P1-M2 | The logger release names the new field | P1-M1 | - | no | | 2 |
| P2-M1 | Two runs are compared field by field | - | P1-M1 | yes | M | 3 |
| P2-M2 | The report shows what changed | P2-M1 | - | yes | L | 4 |

## Waves

| Wave | Milestones |
|---|---|
| 1 | |

## Steps

### P1-M1: A run records its packages

1. Write the failing test for check 1, then record the list.

### P1-M2: The logger release names the new field

1. Name the field in the docs. Serves check 2.
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def plan(self, text, name="plan.md"):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def check(self, text, *extra):
        code, out, err = run("plan_check.py", "--plan", self.plan(text), "--json", *extra)
        self.assertIn(code, (0, 1), err)
        return code, jout(out)

    def problems(self, report):
        return " | ".join(f"{p['where']}: {p['problem']}" for p in report["problems"])


class PlanCheckTest(Base):
    def test_good_plan_passes_with_waves(self):
        code, report = self.check(GOOD)
        self.assertEqual(code, 0, self.problems(report))
        self.assertEqual(report["milestones"], 4)
        self.assertEqual(report["waves"], [["P1-M1"], ["P1-M2"], ["P2-M1"], ["P2-M2"]])  # phase by phase

    def test_example_headings_and_checkboxes_are_not_milestones(self):
        _, report = self.check(GOOD)
        self.assertNotIn("P9-M9", self.problems(report))
        self.assertEqual(report["milestones"], 4)

    def test_fenced_block_is_reported_not_parsed(self):
        text = GOOD.replace("## Steps", "```\n| P8-M1 | not a milestone | - | - | yes | | 1 |\n```\n\n## Steps")
        code, report = self.check(text)
        self.assertEqual(code, 1)
        self.assertIn("fenced code block", self.problems(report))
        self.assertEqual(report["milestones"], 4)

    def test_planted_cycle_fails(self):
        text = GOOD.replace("| P1-M1 | A run records its packages | - |", "| P1-M1 | A run records its packages | P1-M2 |")
        code, report = self.check(text)
        self.assertEqual(code, 1)
        self.assertIn("cycle", self.problems(report))

    def test_planted_file_path_fails(self):
        text = GOOD.replace("then record the list.", "then edit src/logger/job_log.py.")
        code, report = self.check(text)
        self.assertEqual(code, 1)
        self.assertIn("job_log.py", self.problems(report))

    def test_planted_renumber_fails_against_the_previous_plan(self):
        previous = self.plan(GOOD, "previous.md")
        swapped = (GOOD.replace("| P2-M1 | Two runs are compared field by field |", "| P2-M9 | Two runs are compared field by field |")
                       .replace("| P2-M2 | The report shows what changed | P2-M1 |", "| P2-M2 | The report shows what changed | P2-M9 |"))
        code, report = self.check(swapped, "--previous", previous)
        self.assertEqual(code, 1)
        self.assertIn("renumbered", self.problems(report))

    def test_changed_outcome_is_a_warning(self):
        previous = self.plan(GOOD, "previous.md")
        code, report = self.check(GOOD.replace("Two runs are compared field by field", "Runs are compared"),
                                  "--previous", previous)
        self.assertEqual(code, 0, self.problems(report))
        self.assertEqual([w["where"] for w in report["warnings"]], ["P2-M1"])

    def test_structure_errors(self):
        cases = {
            "duplicate milestone ID": GOOD.replace("| P2-M2 | The report", "| P2-M1 | The report"),
            "not a milestone": GOOD.replace("| - | P1-M1 | yes | M | 3 |", "| - | P1-M7 | yes | M | 3 |"),
            "later phase": GOOD.replace("| P1-M2 | The logger release names the new field | P1-M1 |",
                                        "| P1-M2 | The logger release names the new field | P2-M1 |"),
            "no milestone of this phase claims": GOOD.replace("Checks 1-2 pass", "Checks 1-3 pass"),
            "has steps but its phase is an outline": GOOD + "\n### P2-M1: Two runs are compared field by field\n\n1. Do it.\n",
            "no steps": GOOD.replace("### P1-M2: The logger release names the new field\n\n1. Name the field in the docs. Serves check 2.\n", ""),
            "Parallel is not yes or no": GOOD.replace("| P1-M1 | A run records its packages | - | - | yes |", "| P1-M1 | A run records its packages | - | - | maybe |"),
            "Size is not S, M, L or blank": GOOD.replace("| yes | L | 4 |", "| yes | 3 days | 4 |"),
            "not phase + number": GOOD.replace("| P2-M2 | The report", "| M12 | The report"),
        }
        for expected, text in cases.items():
            with self.subTest(expected):
                code, report = self.check(text)
                self.assertEqual(code, 1)
                self.assertIn(expected, self.problems(report))

    def test_write_fills_waves_and_draws_the_plan(self):
        path = self.plan(GOOD)
        code, _, err = run("plan_check.py", "--plan", path, "--write")
        self.assertEqual(code, 0, err)
        text = path.read_text(encoding="utf-8")
        self.assertIn("| 1 | P1-M1 |", text)
        self.assertIn("| 3 | P2-M1 |", text)
        self.assertIn("### P1-M1: A run records its packages", text)
        svg = path.with_suffix(".svg").read_text(encoding="utf-8")
        self.assertTrue(svg.startswith("<svg"))
        for mid in ("P1-M1", "P1-M2", "P2-M1", "P2-M2"):
            self.assertIn(mid, svg)
        self.assertIn('class="uses"', svg)  # P2-M1 uses P1-M1 if present
        self.assertIn('class="card outline"', svg)  # P2 is an outline phase

    def test_html_page_shows_status_and_escapes_text(self):
        path = self.plan(GOOD.replace("A run records its packages", "A run records its <packages>"))
        progress = self.dir / "progress.md"
        progress.write_text("# p\n\n## Done\n\n- P1-M1: recorded\n\n## Next\n\n- P1-M2\n", encoding="utf-8")
        page = self.dir / "plan.html"
        code, _, err = run("plan_check.py", "--plan", path, "--write", "--html", page, "--progress", progress)
        self.assertEqual(code, 0, err)
        html = page.read_text(encoding="utf-8")
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn('<meta name="claude:search"', html)
        self.assertEqual(html.count("<details"), 4)
        self.assertIn("&lt;packages&gt;", html)
        self.assertNotIn("<packages>", html)
        self.assertIn('Can start now</span><div class="ids mono">P1-M2</div>', html)
        self.assertIn('<details class="row" id="P1-M1"><summary><i class="dot done">', html)
        self.assertIn('<span class="st outline">outline</span>', html)  # P2 is an outline phase
        self.assertIn("light-dark(", html)  # reads in light and dark themes
        self.assertIn("<svg", html)
        self.assertNotIn('class="draft"', html)  # an approved plan carries no draft banner

    def test_draft_page_says_it_awaits_approval(self):
        path, page = self.plan(GOOD), self.dir / "plan.html"
        code, _, err = run("plan_check.py", "--plan", path, "--write", "--html", page, "--draft")
        self.assertEqual(code, 0, err)
        html = page.read_text(encoding="utf-8")
        self.assertIn('<p class="draft" role="note"><strong>Draft, awaiting your approval.</strong>', html)
        self.assertIn("brahma plan · draft</div>", html)
        self.assertIn('Can start once approved</span><div class="ids mono">P1-M1</div>', html)
        self.assertNotIn("Can start now", html)

    def test_draft_over_built_work_says_only_the_changes_await_approval(self):
        path, page = self.plan(GOOD), self.dir / "plan.html"
        progress = self.dir / "progress.md"
        progress.write_text("# p\n\n## Done\n\n- P1-M1: recorded\n", encoding="utf-8")
        code, _, err = run("plan_check.py", "--plan", path, "--write", "--html", page, "--progress", progress, "--draft")
        self.assertEqual(code, 0, err)
        html = page.read_text(encoding="utf-8")
        self.assertIn("<strong>Draft: the changes on this page await your approval.</strong>", html)
        self.assertNotIn("Nothing here is approved", html)
        self.assertIn('id="P1-M1"><summary><i class="dot done">', html)

    def test_draft_without_write_and_html_is_a_usage_error(self):
        path = self.plan(GOOD)
        for extra in ((), ("--write",)):
            code, _, err = run("plan_check.py", "--plan", path, "--draft", *extra)
            self.assertEqual(code, 2, err)
            self.assertIn("--draft needs --write and --html", err)

    def test_a_milestone_not_parallel_gets_its_own_wave(self):
        text = GOOD.replace("| P2-M2 | The report shows what changed | P2-M1 | - | yes |", "| P2-M2 | The report shows what changed | - | - | yes |")
        text = text.replace("| P2-M1 | Two runs are compared field by field | - | P1-M1 | yes |", "| P2-M1 | Two runs are compared field by field | - | P1-M1 | no |")
        _, report = self.check(text)
        self.assertEqual(report["waves"], [["P1-M1"], ["P1-M2"], ["P2-M2"], ["P2-M1"]])

    def test_lettered_checks_count_as_their_number(self):
        text = (GOOD.replace("| P1-M2 | The logger release names the new field | P1-M1 | - | no | | 2 |",
                             "| P1-M2 | The logger release names the new field | P1-M1 | - | no | | 2a, 2b, 12 |")
                    .replace("Checks 1-2 pass", "Checks 1 and 2b pass, and Check 12's lint is clean"))
        code, report = self.check(text)
        self.assertEqual(code, 0, self.problems(report))

    def test_a_check_claimed_in_two_phases_warns(self):
        text = GOOD.replace("| P2-M1 | Two runs are compared field by field | - | P1-M1 | yes | M | 3 |",
                            "| P2-M1 | Two runs are compared field by field | - | P1-M1 | yes | M | 1, 3 |")
        code, report = self.check(text)
        self.assertEqual(code, 0, self.problems(report))
        self.assertEqual([w["where"] for w in report["warnings"]], ["Check 1"])

    def test_requirements_coverage_is_written_and_gaps_fail(self):
        req = self.dir / "requirements.md"
        req.write_text("# r\n\n## Checks\n\n| Check | What | How | Expected | Test |\n|---|---|---|---|---|\n"
                       "| Check 1: one | a | b | c | test_check1 |\n| Check 2a: two | a | b | c | test_check2a |\n"
                       "| Check 3: three | a | b | c | test_check3 |\n| Check 4: four | a | b | c | run |\n"
                       "| Check 5: five | a | b | c | test_check5 |\n\n## Constraints\n", encoding="utf-8")
        path = self.plan(GOOD)
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write", "--json")
        self.assertEqual(code, 1)
        # P1-M2 claims the bare Check 2, which requirements.md splits into 2a: a finding, not coverage
        # P1's checkpoint names Check 2 too, which requirements.md splits into 2a
        self.assertEqual([p["where"] for p in jout(out)["problems"]], ["P1-M2", "P1", "Check 2a", "Check 5"])
        self.assertEqual(path.read_text(encoding="utf-8"), GOOD)  # nothing written while a check fails
        fixed = GOOD.replace("| P1-M1 | - | no | | 2 |", "| P1-M1 | - | no | | 2a |").replace(
            "| P2-M2 | The report shows what changed | P2-M1 | - | yes | L | 4 |",
            "| P2-M2 | The report shows what changed | P2-M1 | - | yes | L | 4, 5 |")
        path = self.plan(fixed.replace("check 2.", "check 2a.").replace("Checks 1-2 pass", "Checks 1 and 2a pass"))
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write", "--json")
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding="utf-8")
        self.assertIn("| Check 2a: two | P1-M2 step 1 | test_check2a |", text)
        self.assertIn("| Check 4: four | P2-M2 | b |", text)  # a manual check's proof is how to check it

    def test_bundled_sample_plan_passes(self):
        code, report = self.check((SKILL / "evals/fixtures/healthcheck/plan.md").read_text(encoding="utf-8"))
        self.assertEqual(code, 0, self.problems(report))
        self.assertEqual(report["waves"], [["P1-M1"], ["P1-M2", "P1-M3"]])


class ReviewFindingsTest(Base):
    """One test per checker finding of the 2026-12-14 review (numbers as in the review)."""

    def fails_with(self, text, expected, *extra):
        code, report = self.check(text, *extra)
        self.assertEqual(code, 1, expected)
        self.assertIn(expected, self.problems(report))

    def test_5_bullet_requirements_and_lettered_checkpoints(self):
        code, report = self.check((SKILL / "evals/fixtures/healthcheck/plan.md").read_text(encoding="utf-8"),
                                  "--requirements", SKILL / "evals/fixtures/healthcheck/requirements.md")
        self.assertEqual(code, 0, self.problems(report))
        req = self.dir / "requirements.md"
        req.write_text("## Checks\n\n- Check 1: one\n- Check 2: two\n- Check 3: three\n- Check 4: four\n- Check 9: nine\n",
                       encoding="utf-8")
        self.fails_with(GOOD, "Check 9: no milestone claims it", "--requirements", req)
        lettered = GOOD.replace("| P1-M2 | The logger release names the new field | P1-M1 | - | no | | 2 |",
                                "| P1-M2 | The logger release names the new field | P1-M1 | - | no | | 2a |")
        self.fails_with(lettered.replace("Checks 1-2 pass", "Checks 1 and 2b pass"), "check(s) 2b")

    def test_9_unusable_detailed_phase(self):
        self.fails_with(GOOD.replace("| Checks 1-2 pass | detailed |", "|  | detailed |"), "P1: no checkpoint")
        self.fails_with(GOOD.replace("1. Name the field in the docs. Serves check 2.\n", ""), "has no numbered steps")
        self.fails_with(GOOD + "\n### P1-M1: again\n\n1. More.\n", "the same step heading appears twice")
        self.fails_with(GOOD.replace("| P1-M1 | - | no | | 2 |", "| P1-M1 | - | no | |  |"), "names no check")

    def test_10_phase_table_and_order(self):
        rows = ("| P1 | The logger records the run's packages | Checks 1-2 pass | detailed |\n"
                "| P2 | The report shows what changed | Check 3 and check 4 pass | outline |")
        self.fails_with(GOOD.replace(rows, rows + "\n| P2 | again | Check 4 pass | outline |"), "phase ID appears twice")
        swapped = "\n".join(reversed(rows.split("\n")))
        self.fails_with(GOOD.replace(rows, swapped), "not in phase order")
        self.fails_with(GOOD.replace("Plan size: phased plan", "Plan size: short plan"), "a short plan has one phase")

    def test_11_stable_ids(self):
        previous = self.plan(GOOD, "previous.md")
        renumbered = (GOOD.replace("| P2-M1 | Two runs are compared field by field | - | P1-M1 |",
                                   "| P2-M1 | Runs are compared | - | P1-M1 |"))
        retired = GOOD + "\n## Retired\n\n- P2-M1: an old outcome\n"
        self.fails_with(retired, "listed under Retired")
        gone = GOOD.replace("| P2-M2 | The report shows what changed | P2-M1 | - | yes | L | 4 |\n", "").replace(
            "Check 3 and check 4 pass", "Check 3 passes")
        self.fails_with(gone, "not listed under", "--previous", previous)
        reused = GOOD.replace("| P2-M2 | The report shows what changed |", "| P2-M3 | The report shows what changed |") \
            .replace("| P2-M2 |", "| P2-M3 |")
        self.fails_with(reused + "\n## Retired\n\n- P2-M2: The report shows what changed\n", "renumbered", "--previous", previous)
        code, report = self.check(renumbered, "--previous", previous)
        self.assertEqual(code, 0, self.problems(report))
        self.assertEqual([w["where"] for w in report["warnings"]], ["P2-M1"])
        older = self.plan(GOOD.replace("| P2-M2 | The report", "| P2-M5 | The report").replace("| P2-M1 | - | yes | L | 4 |",
                          "| P2-M1 | - | yes | L | 4 |"), "older.md")
        self.fails_with(GOOD + "\n## Retired\n\n- P2-M5: old\n", "number was used before", "--previous", older)

    def test_12_nothing_written_when_a_check_fails(self):
        path = self.plan(GOOD.replace("| P1-M1 | - | no | | 2 |", "| P1-M1 | - | no | | 2 |\n| P1-M1 | dup | - | - | yes | | 1 |"))
        before = path.read_text(encoding="utf-8")
        page = self.dir / "page.html"
        code, _, _ = run("plan_check.py", "--plan", path, "--write", "--html", page)
        self.assertEqual(code, 1)
        self.assertEqual(path.read_text(encoding="utf-8"), before)
        self.assertFalse(page.exists())
        self.assertFalse(path.with_suffix(".svg").exists())

    def test_13_coverage_keeps_steps_and_escaped_pipes(self):
        req = self.dir / "requirements.md"
        req.write_text("## Checks\n\n| Check | What | How to check | Expected | Test |\n|---|---|---|---|---|\n"
                       "| Check 1: one | a | `ls \\| wc -l` | c | run |\n| Check 2: two | a | b | c | test_two |\n"
                       "| Check 3: three | a | b | c | t3 |\n| Check 4: four | a | b | c | t4 |\n", encoding="utf-8")
        path = self.plan(GOOD)
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write")
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding="utf-8")
        self.assertIn("| Check 1: one | P1-M1 step 1 | `ls \\| wc -l` |", text)
        self.assertIn("| Check 2: two | P1-M2 step 1 | test_two |", text)

    def test_14_page_status(self):
        progress = self.dir / "progress.md"
        progress.write_text("## Done\n\n- P1-M1: recorded; next is P1-M2\n\n## Blocked\n\n- P1-M2: waiting on the review\n",
                            encoding="utf-8")
        path, page = self.plan(GOOD), self.dir / "page.html"
        code, _, err = run("plan_check.py", "--plan", path, "--write", "--html", page, "--progress", progress)
        self.assertEqual(code, 0, err)
        html = page.read_text(encoding="utf-8")
        self.assertIn('id="P1-M1"><summary><i class="dot done">', html)
        self.assertIn('id="P1-M2"><summary><i class="dot blocked">', html)  # mentioned in a Done item, not done
        self.assertIn('Can start now</span><div class="ids mono">nothing</div>', html)
        progress.write_text("## Done\n\n- nothing yet\n", encoding="utf-8")
        two = GOOD.replace("| P1-M2 | The logger release names the new field | P1-M1 | - | no |",
                           "| P1-M2 | The logger release names the new field | - | - | no |")
        path = self.plan(two)
        run("plan_check.py", "--plan", path, "--write", "--html", page, "--progress", progress)
        self.assertIn('Can start now</span><div class="ids mono">P1-M1</div>', page.read_text(encoding="utf-8"))

    def test_15_written_files_work_on_python_39(self):
        source = (SKILL / "scripts/plan_check.py").read_text(encoding="utf-8")
        self.assertNotIn("write_text(", source.replace('"""Python 3.9: Path.write_text', ""))

    def test_17_syntax_contract(self):
        self.fails_with(GOOD.replace("## Steps", "~~~\nprint(1)\n~~~\n\n## Steps"), "fenced code block")
        self.fails_with(GOOD.replace("then record the list.", "then call record_packages() at start."), "function call")
        self.fails_with(GOOD.replace("then record the list.", "then set `retries = 3`."), "code in the plan")
        req = self.dir / "requirements.md"
        req.write_text("## Checks\n\n- Check 1: a\n- Check 2: b\n- Check 3: c\n- Check 4: d\n", encoding="utf-8")
        ranged = GOOD.replace("| P1-M1 | A run records its packages | - | - | yes | S | 1 |",
                              "| P1-M1 | A run records its packages | - | - | yes | S | 1-2 |")
        code, report = self.check(ranged, "--requirements", req)
        self.assertEqual(code, 0, self.problems(report))

    def test_18_quotes_and_no_external_requests(self):
        path, page = self.plan(GOOD.replace("# sample: plan", '# The "durable" plan')), self.dir / "page.html"
        code, _, err = run("plan_check.py", "--plan", path, "--write", "--html", page)
        self.assertEqual(code, 0, err)
        html = page.read_text(encoding="utf-8")
        self.assertIn('content="The plan for The &quot;durable&quot; plan', html)
        self.assertIn('aria-label="The &quot;durable&quot; plan', html)
        self.assertNotIn("https://", html)


class SecondReviewTest(Base):
    """Findings 5 and 7 of the second review."""

    def test_5_a_later_phase_waits_for_the_earlier_checkpoint(self):
        both = GOOD.replace("| Check 3 and check 4 pass | outline |", "| Check 3 and check 4 pass | detailed |") + (
            "\n### P2-M1: Two runs are compared field by field\n\n1. Compare. Serves check 3.\n"
            "\n### P2-M2: The report shows what changed\n\n1. Report. Serves check 4.\n")
        progress = self.dir / "progress.md"
        progress.write_text("## Done\n\n- P1-M1: done\n- P1-M2: done\n\n## Checkpoints\n\n", encoding="utf-8")
        path, page = self.plan(both), self.dir / "page.html"
        code, _, err = run("plan_check.py", "--plan", path, "--write", "--html", page, "--progress", progress)
        self.assertEqual(code, 0, err)
        self.assertIn('Can start now</span><div class="ids mono">nothing</div>', page.read_text(encoding="utf-8"))
        progress.write_text("## Done\n\n- P1-M1: done\n- P1-M2: done\n\n## Checkpoints\n\n- P1: checkpoint passed\n",
                            encoding="utf-8")
        run("plan_check.py", "--plan", path, "--write", "--html", page, "--progress", progress)
        self.assertIn('Can start now</span><div class="ids mono">P2-M1</div>', page.read_text(encoding="utf-8"))

    def test_7_plans_build_cannot_run(self):
        outline = GOOD.replace("| Checks 1-2 pass | detailed |", "| Checks 1-2 pass | outline |")
        outline = outline.split("## Steps")[0]
        self.fails_with(outline, "no detailed phase")
        self.fails_with(GOOD.replace("| Checks 1-2 pass | detailed |", "| Both milestones work | detailed |"),
                        "checkpoint names no check")
        req = self.dir / "requirements.md"
        req.write_text("## Checks\n\n- Check 1: one\n- Check 1: also one\n- Check 2: b\n- Check 3: c\n- Check 4: d\n",
                       encoding="utf-8")
        self.fails_with(GOOD, "two checks with this ID", "--requirements", req)

    fails_with = ReviewFindingsTest.fails_with


class ThirdReviewTest(Base):
    """Findings 1 and 4 of the third review."""

    fails_with = ReviewFindingsTest.fails_with
    BOTH = GOOD.replace("| Check 3 and check 4 pass | outline |", "| Check 3 and check 4 pass | detailed |") + (
        "\n### P2-M1: Two runs are compared field by field\n\n1. Compare. Serves check 3.\n"
        "\n### P2-M2: The report shows what changed\n\n1. Report. Serves check 4.\n")

    def ready_ids(self, plan_text, progress_text):
        progress, page = self.dir / "progress.md", self.dir / "page.html"
        progress.write_text(progress_text, encoding="utf-8")
        code, _, err = run("plan_check.py", "--plan", self.plan(plan_text), "--write", "--html", page, "--progress", progress)
        self.assertEqual(code, 0, err)
        return re.search(r'Can start now</span><div class="ids mono">([^<]*)<', page.read_text(encoding="utf-8")).group(1)

    def test_1_only_an_explicit_current_pass_unlocks_the_next_phase(self):
        done = "## Done\n\n- P1-M1: done\n- P1-M2: done\n\n## Checkpoints\n\n"
        self.assertEqual(self.ready_ids(self.BOTH, done + "- P1: checkpoint failed, Check 2\n"), "nothing")
        self.assertEqual(self.ready_ids(self.BOTH, done + "- P1: checkpoint passed\n- P1: checkpoint failed on rerun\n"),
                         "nothing")
        self.assertEqual(self.ready_ids(self.BOTH, done + "- P1: checkpoint passed\n"), "P2-M1")
        replaced = self.BOTH.replace("| P1-M2 | The logger release names the new field | P1-M1 | - | no | | 2 |",
                                     "| P1-M3 | The logger release names both fields | P1-M1 | - | no | | 2 |").replace(
            "### P1-M2: The logger release names the new field", "### P1-M3: The logger release names both fields")
        self.assertEqual(self.ready_ids(replaced + "\n## Retired\n\n- P1-M2: old\n", done + "- P1: checkpoint passed\n"),
                         "P1-M3")

    def test_4_the_first_phase_must_be_the_detailed_one(self):
        flipped = self.BOTH.replace("| Checks 1-2 pass | detailed |", "| Checks 1-2 pass | outline |")
        flipped = re.sub(r"### P1-M1:.*?(?=### P2-M1)", "", flipped, flags=re.S)
        self.fails_with(flipped, "an outline phase comes before a detailed one")


class ScopedReviewTest(Base):
    """The four plan-only findings of the fourth review."""

    fails_with = ReviewFindingsTest.fails_with

    def requirements(self, body):
        req = self.dir / "requirements.md"
        req.write_text(body, encoding="utf-8")
        return req

    def test_a_checkpoint_names_only_checks_that_exist(self):
        req = self.requirements("## Checks\n\n- Check 1: a\n- Check 2a: b\n- Check 2b: c\n- Check 3: d\n- Check 4: e\n")
        plan = GOOD.replace("| P1-M1 | - | no | | 2 |", "| P1-M1 | - | no | | 2a, 2b |").replace("check 2.", "check 2a.")
        self.fails_with(plan, "checkpoint names Check 2, which requirements.md splits into 2a, 2b", "--requirements", req)
        self.fails_with(plan.replace("Checks 1-2 pass", "Checks 1, 2a, 2b and 7 pass"), "names Check 7, which requirements.md does not have",
                        "--requirements", req)

    def test_a_written_coverage_table_passes_the_next_run(self):
        # requirements.md's proof is a command and a file; the checker copies it into Coverage, and the
        # rerun before the final yes must not reject what the first run wrote
        req = self.requirements("## Checks\n\n- Check 1: prints ok — `python scripts/healthcheck.py` exits 0.\n"
                                "- Check 2: b\n- Check 3: c\n- Check 4: README.md names it\n")
        path = self.plan(GOOD)
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write")
        self.assertEqual(code, 0, out)
        self.assertIn("scripts/healthcheck.py", path.read_text(encoding="utf-8"))
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write")
        self.assertEqual(code, 0, out)
        # the same command in the plan's own prose still fails
        prose = path.read_text(encoding="utf-8").replace("then record the list.",
                                                         "then run `python scripts/healthcheck.py`.")
        path.write_text(prose, encoding="utf-8")
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write")
        self.assertEqual(code, 1)
        self.assertIn("scripts/healthcheck.py", out)

    def test_an_existing_coverage_table_is_checked_not_rewritten(self):
        req = self.requirements("## Checks\n\n- Check 1: a\n- Check 2: b\n- Check 3: c\n- Check 4: d\n")
        path = self.plan(GOOD)
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write")
        self.assertEqual(code, 0, out)
        reviewed = path.read_text(encoding="utf-8").replace("| Check 2: b | P1-M2 step 1 |  |",
                                                            "| Check 2: b | P1-M2 step 1 | reviewed: the docs diff |")
        path.write_text(reviewed, encoding="utf-8")
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write")
        self.assertEqual(code, 0, out)
        self.assertIn("reviewed: the docs diff", path.read_text(encoding="utf-8"))
        gap = reviewed.replace("| Check 3: c | P2-M1 |  |  |", "| Check 3: c | P2-M1 |  | the query is not written yet |")
        path.write_text(gap, encoding="utf-8")
        code, out, _ = run("plan_check.py", "--plan", path, "--requirements", req, "--write")
        self.assertEqual(code, 1)
        self.assertIn("open gap: the query is not written yet", out)
        self.assertEqual(path.read_text(encoding="utf-8"), gap)

    def test_retired_ids_stay_retired_across_revisions(self):
        first = self.plan(GOOD + "\n## Retired\n\n- P2-M5: an old outcome\n", "first.md")
        self.fails_with(GOOD, "was retired in the previous plan", "--previous", first)

    def test_an_older_spec_with_ac_checks_is_read(self):
        req = self.requirements("# s\n\n## Acceptance criteria\n\n| AC | Criterion | Check | Expected | Test |\n"
                                "|---|---|---|---|---|\n| AC1 | one | a | b | test_ac1 |\n| AC2 | two | a | b | test_ac2 |\n"
                                "| AC3 | three | a | b | manual |\n| AC4 | four | a | b | test_ac4 |\n")
        legacy = GOOD.replace("Checks 1-2 pass", "AC1 and AC2 pass").replace("| S | 1 |", "| S | AC1 |")
        code, report = self.check(legacy, "--requirements", req)
        self.assertEqual(code, 0, self.problems(report))


class RunFindingsTest(Base):
    """Small gaps the batched-writes run found."""

    fails_with = ReviewFindingsTest.fails_with

    def test_word_pairs_are_prose_and_paths_still_fail(self):
        prose = GOOD.replace("then record the list.", "then record the list (a true/false flag, read/write).")
        code, report = self.check(prose)
        self.assertEqual(code, 0, self.problems(report))
        self.fails_with(GOOD.replace("then record the list.", "then edit rowlog/tests/helpers."), "rowlog/tests/helpers")
        self.fails_with(GOOD.replace("then record the list.", "then edit loader.py."), "loader.py")


if __name__ == "__main__":
    unittest.main()
