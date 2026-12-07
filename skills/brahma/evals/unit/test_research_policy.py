"""An approved run policy replaces per-batch approval inside its hosts and caps; research_recheck.py
reports new advisories and an expired valid-until."""
import datetime
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from util import SCRIPTS
from test_research_fetch import PUBLIC, Opener

sys.path.insert(0, str(SCRIPTS))
import query_check as q
import research_recheck

RULES = {"hosts": ["api.github.com"], "public_pages": False, "max_requests": 3, "max_searches": 1}


class WithinPolicyTest(unittest.TestCase):
    def test_hosts_public_pages_and_caps(self):
        self.assertEqual(q.within_policy(RULES, ["https://api.github.com/repos/o/r"], {}), (1, 0))
        with self.assertRaisesRegex(ValueError, "outside the approved policy"):
            q.within_policy(RULES, ["https://blog.example.com/post"], {})
        self.assertEqual(q.within_policy(dict(RULES, public_pages=True), ["https://blog.example.com/post"], {}), (1, 0))
        with self.assertRaisesRegex(ValueError, "outside the approved policy"):     # an API host not listed
            q.within_policy(dict(RULES, public_pages=True), ["https://api.crossref.org/works?query=x"], {})
        with self.assertRaisesRegex(ValueError, "max_requests"):
            q.within_policy(RULES, ["https://api.github.com/repos/o/r"] * 2, {"requests": 2})
        self.assertEqual(q.within_policy(RULES, {"web_search": "log rotation"}, {}), (0, 1))
        with self.assertRaisesRegex(ValueError, "max_searches"):
            q.within_policy(RULES, {"web_search": "log rotation"}, {"searches": 1})


class PolicyCaptureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        (self.repo / ".git/info/exclude").write_text(".claude/specs/\n", encoding="utf-8")
        self.spec = self.repo / ".claude/specs/logs"
        (self.spec / "captures").mkdir(parents=True)
        self.policy = self.spec / "policy.json"
        self.policy.write_text(json.dumps(RULES), encoding="utf-8")
        self.digest = hashlib.sha256(self.policy.read_bytes()).hexdigest()

    def request(self, name, payload):
        path = self.spec / "captures" / f"{name}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def capture(self, name, payload, digest=None):
        opener = Opener({"https://api.github.com/repos/o/r": (b"{}", "application/json"),
                         "https://api.github.com/repos/o/s": (b"{}", "application/json")})
        return q.capture_outbound(self.repo, self.spec / "captures" / name, self.request(name + "-req", payload),
                                  None, [], opener=opener, policy={"blocked": (), "private": ()}, resolver=PUBLIC,
                                  run_policy=self.policy, run_policy_approval=digest or self.digest)

    def test_batches_inside_the_policy_run_without_their_own_approval(self):
        result = self.capture("001", ["https://api.github.com/repos/o/r", "https://api.github.com/repos/o/s"])
        self.assertEqual(result["captured"], 2)
        usage = json.loads((self.spec / "policy.usage.json").read_text(encoding="utf-8"))
        self.assertEqual(usage, {"requests": 2, "searches": 0})
        with self.assertRaisesRegex(ValueError, "max_requests"):
            self.capture("002", ["https://api.github.com/repos/o/r", "https://api.github.com/repos/o/s"])
        with self.assertRaisesRegex(ValueError, "outside the approved policy"):
            self.capture("003", ["https://blog.example.com/post"])
        self.assertFalse((self.spec / "captures" / "003").exists())

    def test_a_changed_policy_is_refused(self):
        with self.assertRaisesRegex(ValueError, "run policy does not match"):
            self.capture("001", ["https://api.github.com/repos/o/r"], digest="0" * 64)

    def test_withheld_terms_still_refuse_inside_the_policy(self):
        with self.assertRaises(ValueError):
            q.capture_outbound(self.repo, self.spec / "captures" / "004", self.request("004-req", {"web_search": "acme logs"}),
                               None, ["acme"], run_policy=self.policy, run_policy_approval=self.digest)


class RecheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        index = [{"n": 1, "url": "https://api.github.com/advisories?ecosystem=pip&affects=bigloglib",
                  "status": "captured", "body": "001.json"},
                 {"n": 2, "url": "https://api.github.com/advisories?ecosystem=pip&affects=otherlib",
                  "status": "unavailable"}]
        (self.folder / "index.json").write_text(json.dumps(index), encoding="utf-8")
        (self.folder / "001.json").write_text(json.dumps([
            {"ghsa_id": "GHSA-old1"}, {"ghsa_id": "GHSA-new1"}, {"ghsa_id": "GHSA-gone", "withdrawn_at": "2026-01-01"}]),
            encoding="utf-8")
        self.recheck = {"valid_until": "2027-03-07", "packages": [
            {"name": "bigloglib", "ecosystem": "pip", "advisories": ["GHSA-old1"]},
            {"name": "otherlib", "ecosystem": "pip", "advisories": []}]}

    def test_new_advisories_and_unavailable_packages_are_reported(self):
        report = research_recheck.compare(self.recheck, self.folder, datetime.date(2027, 1, 1))
        self.assertEqual(report["new_advisories"], {"bigloglib": ["GHSA-new1"]})
        self.assertEqual(report["unavailable"], ["otherlib"])
        self.assertFalse(report["expired"])

    def test_research_past_its_valid_until_has_expired(self):
        self.assertTrue(research_recheck.compare(self.recheck, self.folder, datetime.date(2027, 3, 8))["expired"])

    def test_nothing_adopted_checks_only_the_date_and_fetches_nothing(self):
        spec = self.folder / "spec"
        spec.mkdir()
        (spec / "recheck.json").write_text(json.dumps({"valid_until": "2027-03-07", "packages": []}), encoding="utf-8")
        args = ["--spec", str(spec), "--repo", str(spec), "--terms", str(spec / "none.txt"), "--approved-sha256", "x"]
        self.assertEqual(research_recheck.main(args + ["--today", "2027-01-01"]), 0)
        self.assertEqual(research_recheck.main(args + ["--today", "2027-03-08"]), 1)
        self.assertFalse((spec / "recheck").exists())


if __name__ == "__main__":
    unittest.main()
