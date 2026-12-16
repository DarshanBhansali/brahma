"""context_pack.py: changed symbols found with their callers; short names skipped."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from util import jout, run

BASE_CODE = '''def compute_total(rows):
    return sum(rows)


def go(x):
    return x
'''
NEW_CODE = '''def compute_total(rows):
    return sum(r for r in rows if r is not None)


def go(x):
    return x + 1
'''
CALLER = "from a import compute_total\n\nprint(compute_total([1, 2]))\n"


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class ContextPackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "e@l")
        git(self.repo, "config", "user.name", "e")
        (self.repo / "a.py").write_text(BASE_CODE, encoding="utf-8")
        (self.repo / "caller.py").write_text(CALLER, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.base = self.rev()
        (self.repo / "a.py").write_text(NEW_CODE, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "change")
        self.head = self.rev()

    def rev(self):
        out = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()

    def tearDown(self):
        self.tmp.cleanup()

    def test_changed_symbol_and_callers(self):
        code, out, err = run("context_pack.py", "--repo", self.repo,
                             "--ref", self.head, "--base", self.base, "--json")
        self.assertEqual(code, 0, err)
        pack = jout(out)
        names = [s["name"] for s in pack["symbols"]]
        self.assertIn("compute_total", names)
        self.assertNotIn("go", names)  # under the name-length floor
        sym = next(s for s in pack["symbols"] if s["name"] == "compute_total")
        caller_files = {c["file"] for c in sym["callers"]}
        self.assertIn("caller.py", caller_files)
        self.assertTrue(any("go (name too common)" in s for s in pack["skipped"]))


if __name__ == "__main__":
    unittest.main()
