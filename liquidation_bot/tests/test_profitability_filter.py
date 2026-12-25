import unittest
from liquidation_bot.profitability_filter import classify_candidate, token_price_from_pair, pendle_pt_to_sy

class ProfitabilityFilterTests(unittest.TestCase):
    def test_large_oracle_overvaluation_is_held(self):
        result=classify_candidate(0.0524,1.4873,1.5263,True,10)
        self.assertEqual(result["status"],"ORACLE_MARKET_DEVIATION_HOLD")
        self.assertGreater(result["oracle_overvaluation_pct"],10)

    def test_insufficient_flashloan_capacity(self):
        result=classify_candidate(10,9,10,False,10)
        self.assertEqual(result["status"],"NO_FLASHLOAN_CAPACITY")

    def test_negative_market_margin(self):
        result=classify_candidate(0.2,0.21,0.22,True,10)
        self.assertEqual(result["status"],"UNPROFITABLE_BEFORE_GAS")

    def test_positive_margin_still_requires_fork(self):
        result=classify_candidate(110,100,105,True,10)
        self.assertEqual(result["status"],"POSITIVE_BEFORE_GAS_NEEDS_FORK")

    def test_zero_exit_value(self):
        result=classify_candidate(0,1,1,True,10)
        self.assertEqual(result["status"],"NO_COLLATERAL_EXIT_VALUE")

    def test_dex_quote_for_base_token(self):
        pair={"baseToken":{"address":"0xaaa"},"quoteToken":{"address":"0xbbb"},"priceUsd":"1.17","priceNative":"1.17"}
        self.assertAlmostEqual(token_price_from_pair(pair,"0xaaa"),1.17)

    def test_dex_quote_for_quote_token(self):
        pair={"baseToken":{"address":"0xaaa"},"quoteToken":{"address":"0xbbb"},"priceUsd":"1.17","priceNative":"1.17"}
        self.assertAlmostEqual(token_price_from_pair(pair,"0xbbb"),1.0)

    def test_pendle_pt_to_sy_conversion(self):
        self.assertEqual(pendle_pt_to_sy(10**18, 12*10**17), 833333333333333333)

if __name__=="__main__": unittest.main()
