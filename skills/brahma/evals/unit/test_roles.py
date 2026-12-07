"""roles.py: defaults, preset overrides, bad values refused."""
import unittest

from util import jout, run


class RolesTest(unittest.TestCase):
    def test_defaults(self):
        code, out, err = run("roles.py", "--json")
        self.assertEqual(code, 0, err)
        roles = jout(out)["roles"]
        self.assertEqual(roles["skeptic"]["count"], 3)
        self.assertEqual(roles["skeptic"]["model"], "opus")

    def test_quick_preset(self):
        code, out, err = run("roles.py", "--preset", "quick", "--json")
        self.assertEqual(code, 0, err)
        roles = jout(out)["roles"]
        self.assertEqual(roles["judge"]["count"], 1)
        self.assertEqual(roles["skeptic"]["count"], 1)
        self.assertEqual(roles["hunter"]["count"], 0)  # zero disables a role
        self.assertEqual(roles["arbiter"]["count"], 0)

    def test_negative_count_refused(self):
        code, _, err = run("roles.py", "--hunters", "-1", "--json")
        self.assertEqual(code, 2)

    def test_flag_beats_preset(self):
        code, out, err = run("roles.py", "--preset", "quick", "--skeptics", "2", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(jout(out)["roles"]["skeptic"]["count"], 2)

    def test_bad_model_refused(self):
        code, _, err = run("roles.py", "--skeptic-model", "gpt5", "--json")
        self.assertEqual(code, 2)
        self.assertTrue(err.strip())


if __name__ == "__main__":
    unittest.main()
