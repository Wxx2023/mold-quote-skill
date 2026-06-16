from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from mold_quote_calculator import assert_calibration, calculate, trial_cost  # noqa: E402


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class MoldQuoteCalculatorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pricing = load_json(SKILL_ROOT / "references" / "factory-pricing.json")

    def load_reference(self, name: str) -> dict:
        return load_json(SKILL_ROOT / "references" / name)

    def test_machine_cost_rates(self) -> None:
        expected = {
            "90t": 110,
            "120t": 110,
            "160t": 110,
            "250t": 140,
            "280t": 140,
            "380t": 170,
        }
        for tonnage, hourly_rate in expected.items():
            with self.subTest(tonnage=tonnage):
                cost = trial_cost({"trial_hours": 1, "trial_machine_tonnage": tonnage}, self.pricing)
                self.assertEqual(cost, hourly_rate)

    def test_unknown_machine_tonnage_requires_explicit_override(self) -> None:
        data = self.load_reference("sample-input.json")
        data = copy.deepcopy(data)
        data["extras"]["trial_machine_tonnage"] = "200t"
        data["extras"].pop("trial_hourly_rate_override", None)

        with self.assertRaisesRegex(ValueError, "Unknown trial_machine_tonnage"):
            calculate(data, self.pricing)

    def test_missing_hour_field_fails_validation(self) -> None:
        data = self.load_reference("sample-input.json")
        data = copy.deepcopy(data)
        del data["hours"]["design"]

        with self.assertRaisesRegex(ValueError, "hours is missing required"):
            calculate(data, self.pricing)

    def test_historical_calibration_examples_stay_in_tolerance(self) -> None:
        for name in (
            "left-light-guide-actual-calibrated-input.json",
            "pc-round-toothed-part-input.json",
            "pc-td30-large-frame-input.json",
        ):
            with self.subTest(name=name):
                data = self.load_reference(name)
                calc = calculate(data, self.pricing)
                assert_calibration(data, calc)


if __name__ == "__main__":
    unittest.main()
