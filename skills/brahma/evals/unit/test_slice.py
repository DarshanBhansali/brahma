"""slice.py: every changed file in exactly one slice, folders split by size, tests beside their modules,
linked files as context, deleted files flagged."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from util import jout, run


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class SliceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        self.write("proj/old.py", "x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.base = git(self.repo, "rev-parse", "HEAD")
        lines = lambda n: "".join("v%d = %d\n" % (i, i) for i in range(n))
        self.write("proj/README.md", "See load/loader.py and surveys.flatten.\n")
        self.write("proj/load/loader.py", "import parser\n" + lines(30))
        self.write("proj/load/parser.py", lines(30))
        self.write("proj/load/test_parser.py", "import parser\n" + lines(30))
        self.write("proj/load/function_surveys.flatten.sql", "CREATE FUNCTION surveys.flatten() ...\n")
        self.write("proj/write/a.py", "from load import loader\n" + lines(10))
        (self.repo / "proj/old.py").unlink()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "change")
        self.head = git(self.repo, "rev-parse", "HEAD")

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def slices(self, *extra):
        code, out, err = run("slice.py", "--repo", self.repo, "--base", self.base, "--head", self.head, "--json", *extra)
        self.assertEqual(code, 0, err)
        return jout(out)

    def test_every_changed_file_in_one_slice(self):
        result = self.slices()
        owned = [f for s in result["slices"] for f in s["own"]]
        self.assertEqual(len(owned), len(set(owned)))
        self.assertEqual(len(owned), result["files"])
        self.assertTrue(result["ledger"]["ok"])
        self.assertEqual({s["title"] for s in result["slices"]}, {"proj (root files)", "proj/load", "proj/write"})

    def test_deleted_files_are_owned_and_flagged(self):
        root = next(s for s in self.slices()["slices"] if s["title"] == "proj (root files)")
        self.assertIn("proj/old.py", root["own"])
        self.assertEqual(root["deleted"], ["proj/old.py"])

    def test_big_folder_splits_with_tests_beside_their_module(self):
        result = self.slices("--max-lines", "40")
        load = [s for s in result["slices"] if s["title"].startswith("proj/load")]
        self.assertGreater(len(load), 1)
        with_parser = [s for s in load if "proj/load/parser.py" in s["own"]]
        self.assertEqual(len(with_parser), 1)
        self.assertIn("proj/load/test_parser.py", with_parser[0]["own"])
        self.assertTrue(result["ledger"]["ok"])

    def test_context_follows_imports_names_and_sql_objects(self):
        result = self.slices()
        write = next(s for s in result["slices"] if s["title"] == "proj/write")
        self.assertIn("proj/load/loader.py", write["context"])        # imported module
        root = next(s for s in result["slices"] if s["title"] == "proj (root files)")
        self.assertIn("proj/load/loader.py", root["context"])          # file name mentioned
        self.assertIn("proj/load/function_surveys.flatten.sql", root["context"])  # SQL object mentioned
        self.assertTrue(all(f not in s["own"] for s in result["slices"] for f in s["context"]))

    def test_context_is_capped(self):
        result = self.slices("--context", "1")
        self.assertTrue(all(len(s["context"]) <= 1 for s in result["slices"]))

    def test_empty_range(self):
        code, out, err = run("slice.py", "--repo", self.repo, "--base", self.head, "--head", self.head, "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(jout(out)["slices"], [])

    def test_bad_ref_is_an_error(self):
        code, out, _ = run("slice.py", "--repo", self.repo, "--base", "nope", "--head", self.head, "--json")
        self.assertEqual(code, 2)
        self.assertIn("error", jout(out))


if __name__ == "__main__":
    unittest.main()
