"""Checks for the scour price script: what counts as large, which stages run, and the total."""
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("price", pathlib.Path(__file__).with_name("price.py"))
price = importlib.util.module_from_spec(spec)
spec.loader.exec_module(price)

def pr(paths, adds=0, dels=0):
    return {"files": [{"path": p} for p in paths], "additions": adds, "deletions": dels}

class Price(unittest.TestCase):
    def test_a_small_backend_pr_is_not_large_and_skips_screen_stages(self):
        p = price.plan(pr(["api/a.py", "api/b.py"], 40, 5))
        self.assertFalse(p["large"])
        runs = {s["name"]: s["runs"] for s in p["stages"]}
        self.assertFalse(runs["Frames"])
        self.assertFalse(runs["Copy"])
        self.assertFalse(runs["Criteria"])

    def test_either_threshold_makes_a_pr_large(self):
        self.assertTrue(price.plan(pr([f"f{i}.py" for i in range(41)]))["large"])
        self.assertTrue(price.plan(pr(["one.py"], 2900, 200))["large"])
        self.assertFalse(price.plan(pr([f"f{i}.py" for i in range(40)], 3000, 0))["large"])

    def test_tests_and_snapshots_are_not_counted_as_screens(self):
        p = price.plan(pr(["ui/Card.tsx", "ui/Card.test.tsx", "ui/__snapshots__/Card.tsx.snap"]))
        self.assertEqual(p["ui_files"], 1)
        self.assertEqual(p["test_files"], 2)

    def test_a_screen_named_like_a_test_word_is_still_a_screen(self):
        p = price.plan(pr(["src/inspector/InspectorPanel.tsx", "src/contest/ContestBoard.tsx",
                           "src/tests/helpers.ts", "src/Panel.spec.tsx", "api/handler_test.go"]))
        self.assertEqual(p["ui_files"], 2)
        self.assertEqual(p["test_files"], 3)

    def test_the_total_counts_only_stages_that_run(self):
        p = price.plan(pr(["ui/A.tsx"] + [f"s{i}.py" for i in range(59)], 5000, 0), has_criteria=True)
        expected = sum(s["cost"] for s in p["stages"] if s["runs"])
        self.assertAlmostEqual(p["total"], round(expected, 2))
        self.assertTrue(next(s for s in p["stages"] if s["name"] == "Criteria")["runs"])

    def test_the_rendered_plan_ends_on_one_price_line(self):
        out = price.render(price.plan(pr(["a.tsx"] * 50, 4000, 0)))
        self.assertTrue(out.splitlines()[-1].startswith("price: about $"))
        self.assertIn("large PR", out.splitlines()[0])

if __name__ == "__main__":
    unittest.main()
