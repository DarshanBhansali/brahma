"""The test helper refuses a temp folder inside the repo, where test folders would be left behind."""
import os
import subprocess
import sys
import unittest

from util import REPO, SKILL, temp_problem


class TempGuardTest(unittest.TestCase):
    def test_a_temp_folder_inside_the_repo_is_refused(self):
        self.assertIn("inside the repo", temp_problem(REPO, REPO) or "")
        self.assertIn("inside the repo", temp_problem(REPO / "skills", REPO) or "")

    def test_a_temp_folder_outside_the_repo_is_accepted(self):
        self.assertIsNone(temp_problem(REPO.parent, REPO))
        self.assertIsNone(temp_problem(REPO.parent / (REPO.name + "-tmp"), REPO))  # a sibling, not a child

    def test_importing_the_helper_fails_when_temp_falls_back_to_the_repo(self):
        env = dict(os.environ, TMPDIR=str(REPO), TEMP=str(REPO), TMP=str(REPO))
        proc = subprocess.run([sys.executable, "-c", "import util"], cwd=SKILL / "evals" / "unit",
                              capture_output=True, text=True, env=env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("inside the repo", proc.stderr)


if __name__ == "__main__":
    unittest.main()
