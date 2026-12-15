"""run_state.py: observe-open dispatches an observation in one call; amend-usage corrects the last settle."""
import sys
import tempfile
import unittest
from pathlib import Path

from util import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
from run_state import transact


def resources(tokens, rest=0):
    return {"tokens": tokens, "microdollars": rest, "seconds": rest}


class RunStateOpsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.state = self.repo / ".claude/specs/fixture/run.json"
        self.revision = 0
        self.request("init", {"contract": "c", "authority": "a", "input_id": "i",
                              "limits": resources(100, None), "per_call": resources(50, None),
                              "reserve": resources(0), "concurrency": 2, "retry_limits": {"observe": 3}})

    def request(self, op, payload):
        value = transact(self.repo, self.state, op, self.revision, payload)
        self.revision = value["revision"]
        return value.get("result")

    def open(self, task, tokens=20):
        return self.request("observe-open", {"task_id": task, "requirements": ["R1"], "checks": ["Check 1"],
                                             "authority": "a", "input_id": "i", "allowance": resources(tokens),
                                             "enforceable": resources(tokens, None),
                                             "resume_action": "read the researcher's return"})

    def settle(self, attempt, tokens):
        self.request("settle", {"attempt_id": attempt, "usage": resources(tokens), "outcome": "produced"})

    def status(self):
        return transact(self.repo, self.state, "status", None, {})

    def test_observe_open_registers_readies_and_dispatches_in_one_call(self):
        attempt = self.open("research-literature")
        state = self.status()
        self.assertEqual(state["tasks"]["research-literature"]["status"], "running")
        self.assertEqual(state["attempts"][attempt]["kind"], "observe")
        self.assertEqual(state["revision"], 1)                      # one transaction after init
        self.settle(attempt, 10)
        self.assertEqual(self.status()["tasks"]["research-literature"]["status"], "observed")
        with self.assertRaisesRegex(ValueError, "one per dispatch"):
            self.open("research-literature")                        # one observation task per dispatch
        self.assertNotEqual(self.open("research-literature-hop-2"), attempt)

    def test_a_refused_dispatch_leaves_nothing_behind(self):
        with self.assertRaisesRegex(ValueError, "per-call limit"):
            self.open("too-big", tokens=60)
        self.assertNotIn("too-big", self.status()["tasks"])

    def test_amend_usage_corrects_the_last_settle_only(self):
        first = self.open("a")
        self.settle(first, 0)                                       # the settle recorded 0 by mistake
        self.request("amend-usage", {"attempt_id": first, "usage": resources(12)})
        state = self.status()
        self.assertEqual(state["spent"]["tokens"], 12)
        self.assertEqual(state["attempts"][first]["usage"]["tokens"], 12)
        self.assertEqual(state["attempts"][first]["amendments"][0]["from"]["tokens"], 0)
        second = self.open("b")
        with self.assertRaisesRegex(ValueError, "before the next dispatch"):
            self.request("amend-usage", {"attempt_id": first, "usage": resources(13)})
        with self.assertRaisesRegex(ValueError, "settle the attempt"):
            self.request("amend-usage", {"attempt_id": second, "usage": resources(1)})

    def test_amending_past_the_limit_exhausts_the_budget(self):
        attempt = self.open("a")
        self.settle(attempt, 10)
        self.request("amend-usage", {"attempt_id": attempt, "usage": resources(120)})
        self.assertTrue(self.status()["budget_exhausted"])


if __name__ == "__main__":
    unittest.main()


class ApproveAndCompleteTest(unittest.TestCase):
    """Review findings 2 and 4: a phase detailed later is approved without stranding the run, and a
    milestone build completes lets the milestones that need it start."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.spec = self.repo / ".claude/specs/fixture"
        self.spec.mkdir(parents=True)
        self.req, self.plan = self.spec / "requirements.md", self.spec / "plan.md"
        self.req.write_text("# r\n", encoding="utf-8")
        self.plan.write_text("# p v1\n", encoding="utf-8")
        self.state = self.spec / "run/state.json"
        self.revision = 0
        self.request("init", {"contract": "c", "authority": "a1", "input_id": "i1",
                              "limits": resources(None, None), "per_call": resources(None, None),
                              "reserve": resources(0), "concurrency": 1, "retry_limits": {},
                              "entry": {"mode": "plan", "invocation": "/brahma plan", "workspace": str(self.repo),
                                        "branch": "main", "requirements": self.artifact(self.req),
                                        "plan": self.artifact(self.plan)}})
        for task, deps in (("P1-M1", []), ("P1-M2", ["P1-M1"])):
            self.request("task", {"task_id": task, "requirements": ["fixture"], "checks": ["enabling"],
                                  "dependencies": deps})

    def artifact(self, path):
        from run_state import digest
        return {"path": str(path), "sha256": digest(path.read_bytes())}

    def request(self, op, payload):
        value = transact(self.repo, self.state, op, self.revision, payload)
        self.revision = value["revision"]
        return value.get("result")

    def status(self):
        return transact(self.repo, self.state, "status", None, {})

    def test_complete_unblocks_the_dependent_milestone(self):
        self.request("ready", {"task_id": "P1-M2"})
        self.assertEqual(self.status()["tasks"]["P1-M2"]["status"], "blocked")
        with self.assertRaisesRegex(ValueError, "evidence"):
            self.request("complete", {"task_id": "P1-M1", "authority": "a1", "evidence": " "})
        self.request("complete", {"task_id": "P1-M1", "authority": "a1", "evidence": "step review passed"})
        self.request("ready", {"task_id": "P1-M2"})
        self.assertEqual(self.status()["tasks"]["P1-M2"]["status"], "ready")

    def test_approve_records_new_bytes_and_keeps_finished_work(self):
        self.request("complete", {"task_id": "P1-M1", "authority": "a1", "evidence": "step review passed"})
        self.plan.write_text("# p v2: phase 2 detailed\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "do not match"):
            self.request("approve", {"authority": "a2", "input_id": "i2",
                                     "artifacts": {"plan": {"path": str(self.plan), "sha256": "0" * 64}}})
        self.request("approve", {"authority": "a2", "input_id": "i2", "artifacts": {"plan": self.artifact(self.plan)},
                                 "stale": ["P1-M2"]})
        state = self.status()
        self.assertEqual(state["tasks"]["P1-M1"]["status"], "done")
        self.assertEqual(state["tasks"]["P1-M2"]["status"], "stale")
        self.assertEqual((state["input_id"], state["authority"]), ("i2", "a2"))
        self.assertEqual(state["entry"]["plan"]["sha256"], self.artifact(self.plan)["sha256"])
        self.assertEqual(len(state["entry"]["approvals"]), 1)

    def test_complete_refuses_unmet_prerequisites_and_open_decisions(self):
        with self.assertRaisesRegex(ValueError, "prerequisites not done: P1-M1"):
            self.request("complete", {"task_id": "P1-M2", "authority": "a1", "evidence": "review passed"})
        self.request("task", {"task_id": "P1-M3", "requirements": ["fixture"], "checks": ["Check 3"],
                              "reserved_decisions": ["D1"]})
        self.request("task", {"task_id": "P1-M4", "requirements": ["fixture"], "checks": ["Check 4"],
                              "dependencies": ["P1-M3"]})
        with self.assertRaisesRegex(ValueError, "reserved decisions unanswered: D1"):
            self.request("complete", {"task_id": "P1-M3", "authority": "a1", "evidence": "review passed"})
        self.request("ready", {"task_id": "P1-M4"})
        self.assertEqual(self.status()["tasks"]["P1-M4"]["status"], "blocked")

    def test_approving_new_requirements_moves_the_contract(self):
        self.req.write_text("# r v2\n", encoding="utf-8")
        self.request("approve", {"authority": "a2", "input_id": "i2", "artifacts": {"requirements": self.artifact(self.req)}})
        self.assertEqual(self.status()["contract"], self.artifact(self.req)["sha256"])

    def test_a_checkpoint_task_verifies_after_its_milestones(self):
        self.request("task", {"task_id": "P1-checkpoint", "requirements": ["fixture"], "checks": ["Check 1"],
                              "dependencies": ["P1-M1", "P1-M2"], "verification_only": True})
        for task in ("P1-M1", "P1-M2"):
            self.request("complete", {"task_id": task, "authority": "a1", "evidence": "step review passed"})
        self.request("ready", {"task_id": "P1-checkpoint"})
        self.assertEqual(self.status()["tasks"]["P1-checkpoint"]["status"], "verifying")
        self.request("bind", {"task_id": "P1-checkpoint", "authority": "a1", "input_id": "i1-phase1"})
        # a checkpoint proved only by observation is completed with the recorded observation
        self.request("complete", {"task_id": "P1-checkpoint", "authority": "a1",
                                  "evidence": "the maintainer observed the page loads (progress.md, 2026-12-14)"})
        self.assertEqual(self.status()["tasks"]["P1-checkpoint"]["status"], "done")

    def test_checkout_moves_resume_to_the_build_branch(self):
        import subprocess

        def git(*args):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

        git("init", "-q", "-b", "main")
        git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "base")
        git("switch", "-q", "-c", "build-branch")
        with self.assertRaisesRegex(ValueError, "checkout changed"):
            transact(self.repo, self.state, "resume", None, {})
        with self.assertRaisesRegex(ValueError, "not on other"):
            self.request("checkout", {"branch": "other", "authority": "a1"})
        self.request("checkout", {"branch": "build-branch", "authority": "a1"})
        self.assertEqual(transact(self.repo, self.state, "resume", None, {})["entry"]["branch"], "build-branch")

    def test_init_keeps_notes_and_refuses_nested_ones(self):
        state = self.spec / "run/second.json"
        base = {"contract": "c", "authority": "a", "input_id": "i", "limits": resources(None, None),
                "per_call": resources(None, None), "reserve": resources(0), "concurrency": 1, "retry_limits": {}}
        transact(self.repo, state, "init", 0, {**base, "notes": {"spec_dir_existed": False}})
        self.assertEqual(transact(self.repo, state, "status", None, {})["notes"], {"spec_dir_existed": False})
        with self.assertRaisesRegex(ValueError, "notes"):
            transact(self.repo, self.spec / "run/third.json", "init", 0, {**base, "notes": {"x": {"y": 1}}})

