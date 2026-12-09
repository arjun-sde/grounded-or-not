import json
import unittest
from pathlib import Path

from checker import check, claims


ROOT = Path(__file__).parent
POLICY = (ROOT / "examples" / "policy.txt").read_text(encoding="utf-8")
CASES = json.loads((ROOT / "examples" / "cases.json").read_text(encoding="utf-8"))


class CheckerTests(unittest.TestCase):
    def test_three_example_cases(self):
        for case in CASES:
            with self.subTest(case=case["name"]):
                result = check(POLICY, case["answer"])
                self.assertEqual([item["verdict"] for item in result], case["expected"])
                for item in result:
                    self.assertEqual(item["evidence"] is not None, item["verdict"] == "supported")
                    if item["evidence"]:
                        self.assertIn(item["evidence"], POLICY)

    def test_numbers_and_negation_do_not_match(self):
        answers = [
            "Customers may request a refund within 60 days of purchase.",
            "Customers may not request a refund within 30 days of purchase.",
        ]
        for answer in answers:
            with self.subTest(answer=answer):
                self.assertEqual(check(POLICY, answer)[0]["verdict"], "unsupported")

    def test_and_is_not_always_a_claim_boundary(self):
        self.assertEqual(len(claims("Damaged and defective items qualify for a refund.")), 1)
        self.assertEqual(
            claims("Customers can return and exchange items."),
            ["Customers can return items", "Customers can exchange items"],
        )
        self.assertEqual(
            claims("Refunds are allowed and shipping is free."),
            ["Refunds are allowed", "shipping is free"],
        )


if __name__ == "__main__":
    unittest.main()
