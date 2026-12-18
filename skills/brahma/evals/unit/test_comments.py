"""comments.py (vetala comment check) and the page data it feeds: one numbering, votes, anchors, filters."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from util import SKILL, run


def finding(title, slice_, file, severity="medium", fid=None):
    return {"finding_id": fid or "F-" + title, "dimension": slice_, "title": title, "file": file, "lines": "2",
            "severity": severity, "tier": "grounded", "confidence": 1, "claim": "c", "evidence": "e",
            "impact": "i", "suggested_fix": "f", "votes": "grounded; 1 pass", "reasons": []}


# The bug this guards: the workflow ordered ties by file, the renderer by slice then file, so the numbers
# in chat and on the page disagreed from the first tie on. "s11" sorts before "s2" as text.
RESULT = {"meta": {"branch": "feat", "head_sha": "x"}, "numbers": {}, "confirmed": [
    finding("A-LOAD", "s2-load", "load/a.py"),
    finding("B-WRITE", "s11-write", "write/REQUESTS.md"),
    finding("C-HIGH", "s9-x", "z/test_z.py", severity="high"),
]}


BODY = "**Priority:** LOW\n**Claim/impact:** Fails.\n**Proposed fix:** Guard it."


class CommentsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.result = self.base / "review.json"
        self.result.write_text(json.dumps(RESULT), encoding="utf-8")
        self.repo = self.base / "repo"
        (self.repo / "load").mkdir(parents=True)
        (self.repo / "write").mkdir()
        (self.repo / "load" / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
        (self.repo / "write" / "REQUESTS.md").write_text("x\n" * 20, encoding="utf-8")
        for cmd in (["init", "-q"], ["add", "-A"],
                    ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "fixture"]):
            subprocess.run(["git", "-C", str(self.repo), *cmd], check=True)
        self.head = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True,
                                   text=True, check=True).stdout.strip()

    def tearDown(self):
        self.tmp.cleanup()

    def test_prep_numbers_match_render_report(self):
        out = self.base / "md.md"
        code, _, err = run("render_report.py", self.result, "--out", out)
        self.assertIn(code, (0, 1), err)
        table = {line.split("|")[4].strip().split(" [")[0]: int(line.split("|")[1])
                 for line in out.read_text(encoding="utf-8").splitlines() if line.startswith("| ") and "[F-" in line}
        code, stdout, err = run("comments.py", "prep", "--result", self.result, "--out-dir", self.base / "c")
        self.assertEqual(code, 0, err)
        prepped = {x["title"]: x["n"] for b in json.loads(stdout)["batches"]
                   for x in json.loads(Path(b["path"]).read_text(encoding="utf-8"))}
        self.assertEqual(prepped, table)
        self.assertEqual(prepped["B-WRITE"], 2)  # slice s11 before s2, as the report numbers it

    @unittest.skipUnless(shutil.which("node"), "node is not installed; the workflow checks need it")
    def test_workflow_orders_like_the_report(self):
        node = subprocess.run(["node", str(SKILL / "evals" / "unit" / "workflow_checks.cjs")], capture_output=True,
                              text=True)
        self.assertEqual(node.returncode, 0, node.stderr)

    def merge(self, results, comments=None):
        res = self.base / "passes.json"
        res.write_text(json.dumps(results), encoding="utf-8")
        out = comments or self.base / "comments.json"
        code, stdout, err = run("comments.py", "merge", "--result", self.result, "--results", res, "--repo",
                                self.repo, "--head", self.head, "--out", out)
        self.assertEqual(code, 0, err)
        return json.loads(Path(out).read_text(encoding="utf-8"))

    def test_merge_reads_the_saved_workflow_output(self):
        verdicts = [{"n": 1, "decision": "SKIP", "reason": "speculative", "pass": 1}]
        for wrapped in ({"summary": "s", "result": {"schema": "brahma-comment-check-v1", "results": verdicts}},
                        {"result": json.dumps({"results": verdicts})}):
            self.assertEqual(self.merge(wrapped)["F-C-HIGH"]["state"], "skip")
        res = self.base / "passes.json"
        res.write_text(json.dumps({"result": {"results": [{"n": 99, "decision": "SKIP", "reason": "r"}]}}), encoding="utf-8")
        code, _, err = run("comments.py", "merge", "--result", self.result, "--results", res, "--repo", self.repo,
                           "--head", self.head, "--out", self.base / "none.json")
        self.assertEqual(code, 2, err)  # nothing matched: an error, not an empty comments.json

    def test_votes_make_draft_split_or_skip(self):
        post = {"decision": "POST", "path": "load/a.py", "line": 2, "body": BODY.replace("Fails.", "Fails &lt;here&gt;."),
                "reason": "r"}
        skip = {"decision": "SKIP", "reason": "speculative"}
        c = self.merge([dict(post, n=3, **{"pass": 1}), dict(post, n=3, **{"pass": 2}), dict(skip, n=3, **{"pass": 3}),
                        dict(post, n=2, path="write/REQUESTS.md", **{"pass": 1}), dict(skip, n=2, **{"pass": 2}),
                        dict(skip, n=2, **{"pass": 3}), dict(skip, n=1, **{"pass": 1})])
        self.assertEqual((c["F-A-LOAD"]["state"], c["F-A-LOAD"]["votes"]), ("draft", "2/3"))
        # no pass voted a severity, so the posted Priority is the finder's (medium)
        self.assertEqual(c["F-A-LOAD"]["draft"]["body"],
                         BODY.replace("Fails.", "Fails <here>.").replace("LOW", "MEDIUM"))
        self.assertEqual(c["F-B-WRITE"]["state"], "split")
        self.assertEqual(c["F-C-HIGH"]["state"], "skip")
        self.assertEqual(c["F-C-HIGH"]["skip_reasons"], ["speculative"])

    def test_anchor_checked_at_pinned_commit(self):
        base = {"decision": "POST", "body": BODY, "reason": "r", "pass": 1}
        c = self.merge([dict(base, n=3, path="a.py", line=2),  # suffix of load/a.py resolves
                        dict(base, n=2, path="write/REQUESTS.md", start_line=1, line=12),  # range too long
                        dict(base, n=1, path="z/test_z.py", line=1)])  # not in the commit
        self.assertEqual(c["F-A-LOAD"]["draft"]["path"], "load/a.py")
        self.assertEqual(c["F-A-LOAD"]["anchor_problem"], "")
        self.assertEqual(c["F-B-WRITE"]["anchor_problem"], "bad line range")
        self.assertEqual(c["F-C-HIGH"]["anchor_problem"], "file not at the pinned commit")

    def test_severity_majority_sets_priority(self):
        post = {"decision": "POST", "path": "load/a.py", "line": 2, "body": BODY, "reason": "r"}
        c = self.merge([dict(post, n=3, severity="LOW", **{"pass": 1}), dict(post, n=3, severity="LOW", **{"pass": 2}),
                        dict(post, n=3, severity="HIGH", **{"pass": 3}),
                        dict(post, n=2, path="write/REQUESTS.md", line=1, severity="MEDIUM", **{"pass": 1}),
                        dict(post, n=2, path="write/REQUESTS.md", line=1, severity="MEDIUM", **{"pass": 2}),
                        dict(post, n=2, path="write/REQUESTS.md", line=1, severity="LOW", **{"pass": 3})])
        a, b = c["F-A-LOAD"], c["F-B-WRITE"]
        self.assertEqual((a["severity_finder"], a["severity_voted"]), ("medium", "low"))
        self.assertEqual(a["severity_note"], "raised medium → voted low (2/3)")
        self.assertTrue(a["draft"]["body"].startswith("**Priority:** LOW\n"))
        self.assertEqual((b["severity_voted"], b["severity_note"]), ("medium", "voted medium (2/3)"))
        self.assertTrue(b["draft"]["body"].startswith("**Priority:** MEDIUM\n"))

    def test_severity_split_keeps_the_finders(self):
        post = {"decision": "POST", "path": "load/a.py", "line": 2, "body": BODY, "reason": "r"}
        c = self.merge([dict(post, n=3, severity=s, **{"pass": p}) for p, s in ((1, "LOW"), (2, "MEDIUM"), (3, "HIGH"))])
        a = c["F-A-LOAD"]
        self.assertEqual(a["severity_voted"], "medium")
        self.assertEqual(a["severity_note"], "no majority (low, medium, high); finder's medium kept")
        self.assertTrue(a["draft"]["body"].startswith("**Priority:** MEDIUM\n"))

    def test_report_and_page_show_the_vote(self):
        post = {"decision": "POST", "path": "load/a.py", "line": 2, "body": BODY, "reason": "r"}
        comments = self.base / "comments.json"
        self.merge([dict(post, n=3, severity="LOW", **{"pass": p}) for p in (1, 2, 3)], comments)
        out = self.base / "md.md"
        code, _, err = run("render_report.py", self.result, "--out", out, "--comments", comments)
        self.assertIn(code, (0, 1), err)
        row = next(line for line in out.read_text(encoding="utf-8").splitlines() if "[F-A-LOAD]" in line)
        self.assertEqual(row.split("|")[2].strip(), "medium (raised medium → voted low (3/3))")
        self.assertEqual(row.split("|")[1].strip(), "3")  # numbering stays the finder's
        page = self.base / "page.html"
        code, _, err = run("render_artifact.py", self.result, "--out", page, "--comments", comments)
        self.assertEqual(code, 0, err)
        self.assertIn("raised medium \\u2192 voted low (3/3)", page.read_text(encoding="utf-8").replace("→", "\\u2192"))

    def test_body_must_use_the_three_labels(self):
        base = {"decision": "POST", "path": "load/a.py", "line": 2, "reason": "r", "pass": 1}
        c = self.merge([dict(base, n=3, body="Fails. Fix it."),
                        dict(base, n=2, path="write/REQUESTS.md", line=1, body=BODY.replace("LOW", "Low"))])
        self.assertEqual(c["F-A-LOAD"]["anchor_problem"], "not in the Priority / Claim/impact / Proposed fix format")
        self.assertEqual(c["F-B-WRITE"]["anchor_problem"], "not in the Priority / Claim/impact / Proposed fix format")

    def test_posted_kept_and_not_reprepped(self):
        comments = self.base / "comments.json"
        comments.write_text(json.dumps({"F-A-LOAD": {"n": 3, "state": "posted", "url": "u", "votes": "1/1"}}),
                            encoding="utf-8")
        c = self.merge([{"n": 3, "decision": "SKIP", "reason": "r", "pass": 1}], comments)
        self.assertEqual(c["F-A-LOAD"]["state"], "posted")
        code, stdout, err = run("comments.py", "prep", "--result", self.result, "--out-dir", self.base / "c2",
                                "--comments", comments)
        self.assertEqual(json.loads(stdout)["findings"], 2)

    def test_post_without_yes_only_prints(self):
        comments = self.base / "comments.json"
        comments.write_text(json.dumps({"F-A-LOAD": {"n": 3, "state": "draft", "votes": "3/3", "url": "",
                                                     "draft": {"path": "load/a.py", "line": 2, "body": "b"},
                                                     "anchor_problem": ""}}), encoding="utf-8")
        code, stdout, err = run("comments.py", "post", "--comments", comments, "--pr", "1", "--repo-slug", "o/r",
                                "--head", self.head, "--drafts")
        self.assertEqual(code, 0, err)
        self.assertIn("would post #3 at load/a.py:2", stdout)
        self.assertEqual(json.loads(comments.read_text(encoding="utf-8"))["F-A-LOAD"]["state"], "draft")

    def test_page_carries_kind_comment_verdict_and_filters(self):
        comments = self.base / "comments.json"
        comments.write_text(json.dumps({"F-A-LOAD": {"n": 3, "state": "draft", "votes": "2/3", "url": "",
                                                     "draft": {"path": "load/a.py", "line": 2, "body": "b"},
                                                     "anchor_problem": "", "skip_reasons": ["x"]}}), encoding="utf-8")
        verdicts = self.base / "verdicts.json"
        verdicts.write_text(json.dumps({"1": {"verdict": "confirmed", "note": "test_x"}}), encoding="utf-8")
        page = self.base / "p.html"
        code, _, err = run("render_artifact.py", self.result, "--out", page, "--comments", comments,
                           "--verdicts", verdicts)
        self.assertEqual(code, 0, err)
        html = page.read_text(encoding="utf-8")
        data = json.loads(html.split('id="review-data">', 1)[1].split("</script>", 1)[0].replace("<\\/", "</"))
        by = {f["title"]: f for f in data["findings"]}
        self.assertEqual(by["C-HIGH"]["kind"], "tests")
        self.assertEqual(by["B-WRITE"]["kind"], "docs")
        self.assertEqual(by["A-LOAD"]["kind"], "scripts")
        self.assertEqual(by["B-WRITE"]["folder"], "write")
        self.assertEqual(by["A-LOAD"]["comment"]["state"], "draft")
        self.assertEqual(by["C-HIGH"]["test"]["verdict"], "confirmed")
        self.assertTrue(data["has_comments"] and data["has_verdicts"])
        for hook in ('id="f-slice"', 'id="f-folder"', 'group("Kind", "kind"', 'group("PR comment", "comment"',
                     'group("Test", "test"'):
            self.assertIn(hook, html)

    def test_bad_comment_state_refused(self):
        comments = self.base / "comments.json"
        comments.write_text(json.dumps({"F-A-LOAD": {"n": 3, "state": "maybe"}}), encoding="utf-8")
        code, _, err = run("render_artifact.py", self.result, "--out", self.base / "p.html", "--comments", comments)
        self.assertEqual(code, 2)
        self.assertIn("state", err)


if __name__ == "__main__":
    unittest.main()
