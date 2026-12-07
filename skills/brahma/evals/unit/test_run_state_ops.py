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
