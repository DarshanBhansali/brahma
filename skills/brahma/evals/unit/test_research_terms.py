"""research_terms.py seeds the do-not-use list from git and config, and never removes a line."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from util import jout, run


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class ResearchTermsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "secret-proj"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.name", "Pat Example")
        git(self.repo, "config", "user.email", "pat@acmeuniversity.edu")
        git(self.repo, "remote", "add", "origin", "https://git.acmeuniversity.edu/acme-team/secret-proj.git")
        self.config = Path(self.tmp.name) / "config.json"
        self.config.write_text(json.dumps({"research": {"private_domains": ["internal.widgetco.com"]},
                                           "team_rules": {"widget-org/data-science": []},
                                           "library_sources": {"job_runner": "/srv/libs/shared-kit/job_runner"}}),
                               encoding="utf-8")
        self.out = Path(self.tmp.name) / "do_not_use.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def seed(self):
        code, out, err = run("research_terms.py", "--repo", self.repo, "--out", self.out, "--config", self.config)
        self.assertEqual(code, 0, err)
        return jout(out)

    def test_names_from_git_and_config_are_seeded(self):
        added = {t.lower() for t in self.seed()["added"]}
        for term in ("secret-proj", "acme-team", "acme-team/secret-proj", "pat example", "pat@acmeuniversity.edu",
                     "acmeuniversity", "git.acmeuniversity.edu", "widgetco", "widget-org",
                     "widget-org/data-science", "job_runner"):
            self.assertIn(term, added)
        for generic in ("com", "edu", "github", "git", "origin", "data-science"):
            self.assertNotIn(generic, added)

    def test_existing_lines_are_kept_and_nothing_is_added_twice(self):
        self.out.write_text("# my list\nProject Falcon\n", encoding="utf-8")
        first = self.seed()
        self.assertEqual(first["kept"], 1)
        text = self.out.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# my list\nProject Falcon\n"))
        self.assertEqual(self.seed()["added"], [])
        self.assertEqual(self.out.read_text(encoding="utf-8"), text)


if __name__ == "__main__":
    unittest.main()
