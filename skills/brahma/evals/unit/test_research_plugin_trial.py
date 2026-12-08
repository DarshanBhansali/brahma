"""Fixes from the public plugin trial: research outside a git repo, and saved searches that count."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from util import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import query_check as q

HOST_OUTPUT = ('Web search results for query: "log rotation"\n\nLinks: '
               '[{"title":"A","url":"https://example.com/a"}]\n\nA summary.')


class SearchFolder:
    """A spec folder with a run policy that allows one web search."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.init_repo()
        self.spec = self.repo / ".claude/specs/logs"
        (self.spec / "captures").mkdir(parents=True)
        self.policy = self.spec / "policy.json"
        self.policy.write_text(json.dumps({"hosts": [], "max_requests": 0, "max_searches": 1}), encoding="utf-8")
        self.digest = hashlib.sha256(self.policy.read_bytes()).hexdigest()
        self.host_output = self.repo / "host.txt"
        self.host_output.write_text(HOST_OUTPUT, encoding="utf-8")

    def init_repo(self):
        pass

    def request(self, name):
        path = self.spec / "captures" / f"{name}.json"
        path.write_text(json.dumps({"web_search": "log rotation"}), encoding="utf-8")
        return path

    def approve(self, name):
        return q.capture_outbound(self.repo, self.spec / "captures" / name, self.request(name + "-req"), None, [],
                                  run_policy=self.policy, run_policy_approval=self.digest)

    def save(self, name):
        return q.save_search(self.repo, self.spec / "captures" / name, self.spec / "captures" / f"{name}-req.json",
                             self.host_output, [], run_policy=self.policy, run_policy_approval=self.digest)

    def usage(self):
        return json.loads((self.spec / "policy.usage.json").read_text(encoding="utf-8"))


class OutsideGitTest(SearchFolder, unittest.TestCase):
    def test_a_search_is_approved_and_saved_without_a_git_repo(self):
        self.assertEqual(self.approve("s01"), {"web_search": "log rotation"})
        self.assertEqual(self.save("s01")["results"], 1)
        self.assertEqual(self.usage()["searches"], 1)

    def test_records_must_still_be_under_specs(self):
        with self.assertRaisesRegex(ValueError, ".claude/specs"):
            q.save_search(self.repo, self.repo / "elsewhere", self.request("s01-req"), self.host_output, [],
                          run_policy=self.policy, run_policy_approval=self.digest)


class InsideGitTest(SearchFolder, unittest.TestCase):
    def init_repo(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)

    def test_inside_a_repo_the_folder_must_be_excluded(self):
        with self.assertRaisesRegex(ValueError, "Git-excluded"):
            self.approve("s01")
        (self.repo / ".git/info/exclude").write_text(".claude/specs/\n", encoding="utf-8")
        self.approve("s01")


class SearchCountTest(SearchFolder, unittest.TestCase):
    def test_approving_checks_the_cap_and_saving_counts_it(self):
        self.approve("s01")
        self.assertFalse((self.spec / "policy.usage.json").exists())      # approval alone spends nothing
        self.save("s01")
        self.assertEqual(self.usage(), {"requests": 0, "searches": 1})
        with self.assertRaisesRegex(ValueError, "max_searches"):
            self.approve("s02")
        self.request("s03-req")
        with self.assertRaisesRegex(ValueError, "max_searches"):
            self.save("s03")
        self.assertFalse((self.spec / "captures" / "s03").exists())

    def test_saving_needs_an_approval(self):
        terms = self.spec / "do_not_use.txt"
        terms.write_text("", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "query_check.py"), "--terms", str(terms),
             "--request", str(self.request("s01-req")), "--save-search", str(self.host_output),
             "--repo", str(self.repo), "--out", str(self.spec / "captures" / "s01")],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("requires --approved-sha256", proc.stderr)


if __name__ == "__main__":
    unittest.main()
