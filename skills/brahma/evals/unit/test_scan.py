"""scan.py: finds planted classes in added lines; secrets text never printed."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from util import jout, run


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "e@l")
        git(self.repo, "config", "user.name", "e")
        (self.repo / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "b.sql").write_text("SELECT 1;\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.base = self.rev()

    def rev(self):
        out = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()

    def tearDown(self):
        self.tmp.cleanup()

    def commit_change(self, path, text):
        (self.repo / path).write_text(text, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "change")

    def scan(self):
        code, out, err = run("scan.py", "--repo", self.repo,
                             "--range", "%s..%s" % (self.base, self.rev()), "--json")
        self.assertIn(code, (0, 1), err)
        return code, jout(out)

    def test_clean_diff(self):
        self.commit_change("a.py", "x = 2\n")
        code, out = self.scan()
        self.assertEqual(code, 0)
        self.assertEqual(out["hits"], [])

    def test_secret_found_text_withheld(self):
        self.commit_change("a.py", 'x = 1\npassword = "hunter2secret"\n')
        code, out = self.scan()
        self.assertEqual(code, 1)
        hits = [h for h in out["hits"] if h["class"] == "secrets"]
        self.assertEqual(len(hits), 1)
        self.assertNotIn("text", hits[0])
        self.assertNotIn("hunter2secret", json.dumps(out))

    def test_destructive_sql_only_in_sql_files(self):
        self.commit_change("b.sql", "SELECT 1;\nDROP TABLE students;\n")
        code, out = self.scan()
        self.assertEqual(out["counts"].get("destructive_sql"), 1)
        self.commit_change("a.py", 'q = "x"\n# DROP TABLE in a comment of a py file\n')
        _, out = self.scan()
        self.assertEqual(out["counts"].get("destructive_sql"), 1)  # unchanged

    def test_personal_path(self):
        self.commit_change("a.py", 'p = "C:/Users/someone/data"\n')
        code, out = self.scan()
        self.assertEqual(out["counts"].get("personal_paths"), 1)

    def test_deleted_file_not_scanned(self):
        git(self.repo, "rm", "-q", "b.sql")
        git(self.repo, "commit", "-qm", "del")
        code, out = self.scan()
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
