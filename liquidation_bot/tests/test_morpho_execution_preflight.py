import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from morpho_execution_preflight import evaluate_candidate


BASE = {
    "chain_id": "42161",
    "market_id": "0x" + "11" * 32,
    "borrower_address": "0x" + "22" * 20,
    "verification_block": "123",
    "loan_symbol": "USDt0",
    "collateral_symbol": "PT-USDai",
    "loan_token": "0x" + "33" * 20,
    "collateral_token": "0x" + "44" * 20,
    "loan_decimals": "6",
    "collateral_decimals": "18",
    "seized_collateral_assets_raw": str(214740051819812413),
    "repaid_assets_raw": "209267",
}


class MorphoExecutionPreflightTests(unittest.TestCase):
    def test_positive_quote_only_qualifies_for_fork_simulation(self):
        def quote(**kwargs):
            self.assertEqual(kwargs["amount_raw"], 214740051819812413)
            return ({"srcAmount": str(214740051819812413),
                     "destAmount": "220000", "gasCost": "180000",
                     "gasCostUSD": "0.001"}, [])
        result = evaluate_candidate(BASE, quote)
        self.assertTrue(result["candidate_for_fork_simulation"])
        self.assertAlmostEqual(result["surplus_after_swap_quote_gas_only_usd"], 0.009733)
        self.assertEqual(result["execution_status"], "NOT_EXECUTED_READ_ONLY_PREFLIGHT")

    def test_negative_after_swap_gas_is_rejected(self):
        def quote(**kwargs):
            return ({"srcAmount": str(214740051819812413),
                     "destAmount": "209000", "gasCost": "180000",
                     "gasCostUSD": "0.01"}, [])
        result = evaluate_candidate(BASE, quote)
        self.assertFalse(result["candidate_for_fork_simulation"])
        self.assertEqual(result["status"], "ROUTE_FOUND")

    def test_missing_route_is_not_treated_as_zero_profit(self):
        result = evaluate_candidate(BASE, lambda **kwargs: (None, ["no route"]))
        self.assertIsNone(result.get("surplus_after_swap_quote_gas_only_usd"))
        self.assertFalse(result["candidate_for_fork_simulation"])
        self.assertEqual(result["status"], "NO_ROUTE_OR_QUOTE_ERROR")

    def test_missing_gas_usd_does_not_pass_profit_gate(self):
        def quote(**kwargs):
            return ({"srcAmount": str(214740051819812413),
                     "destAmount": "250000", "gasCost": "180000"}, [])
        result = evaluate_candidate(BASE, quote)
        self.assertIsNone(result["surplus_after_swap_quote_gas_only_usd"])
        self.assertFalse(result["candidate_for_fork_simulation"])

    def test_nonpositive_usd_price_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_candidate(BASE, lambda **kwargs: (None, []), loan_token_usd_price=0)


if __name__ == "__main__":
    unittest.main()
