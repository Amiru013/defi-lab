import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profit_model import ProfitInputs, calculate


class ProfitModelTests(unittest.TestCase):
    def test_positive_net_profit(self):
        result = calculate(ProfitInputs(1000, 1060, 2, 8, 5, 1))
        self.assertAlmostEqual(result["net_profit_usd"], 44)
        self.assertTrue(result["profitable_before_execution"])

    def test_unprofitable_after_costs(self):
        result = calculate(ProfitInputs(1000, 1010, 2, 8, 5, 1))
        self.assertAlmostEqual(result["net_profit_usd"], -6)
        self.assertFalse(result["profitable_before_execution"])

    def test_oracle_mark_must_not_be_substituted_for_realizable_value(self):
        result = calculate(ProfitInputs(1000, 980, 0, 1, 2, 0))
        self.assertAlmostEqual(result["net_profit_usd"], -23)

    def test_negative_input_rejected(self):
        with self.assertRaises(ValueError):
            calculate(ProfitInputs(100, 110, gas_cost_usd=-1))


if __name__ == "__main__":
    unittest.main()
