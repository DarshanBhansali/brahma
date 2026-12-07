"""steering.py: mode, glob and tier scoping (milestone 1 behaviors)."""
import tempfile
import unittest
from pathlib import Path

from util import jout, run

GLOBAL_ENG = "---\nmodes: [research, plan, build, review]\n---\n- Global engineering rule.\n"
GLOBAL_MODEL = '---\nmodes: [build, review]\nglobs: ["**/*.py"]\n---\n- Modelling rule.\n'


class SteeringTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gdir = Path(self.tmp.name) / "global"
        self.gdir.mkdir()
        (self.gdir / "engineering.md").write_text(GLOBAL_ENG, encoding="utf-8")
        (self.gdir / "modelling.md").write_text(GLOBAL_MODEL, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def rules(self, *args):
        code, out, err = run("steering.py", "--global-dir", self.gdir, "--json", *args)
        self.assertEqual(code, 0, err)
        return [r["rule"] for r in jout(out)["rules"]]

    def test_mode_scoping(self):
        self.assertEqual(self.rules("--mode", "fix"), [])
        self.assertIn("Global engineering rule.", self.rules("--mode", "research"))

    def test_glob_scoping(self):
        md_only = self.rules("--mode", "review", "--files", "docs/readme.md")
        self.assertNotIn("Modelling rule.", md_only)
        py = self.rules("--mode", "review", "--files", "src\\model\\train.py")
        self.assertIn("Modelling rule.", py)  # backslash paths are normalised

    def test_no_file_list_means_rules_hold(self):
        self.assertIn("Modelling rule.", self.rules("--mode", "review"))

    def test_repo_tier_overrides_global(self):
        repo = Path(self.tmp.name) / "repo"
        steer = repo / ".claude" / "steering"
        steer.mkdir(parents=True)
        (steer / "engineering.md").write_text("- Repo rule.\n", encoding="utf-8")
        rules = self.rules("--mode", "review", "--repo", repo)
        self.assertIn("Repo rule.", rules)
        self.assertNotIn("Global engineering rule.", rules)

    def test_unterminated_front_matter_is_body(self):
        (self.gdir / "odd.md").write_text("---\nmodes: [fix]\n- Odd rule.\n", encoding="utf-8")
        self.assertIn("Odd rule.", self.rules("--mode", "review"))


if __name__ == "__main__":
    unittest.main()
