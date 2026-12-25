import unittest
from liquidation_bot.profitability_filter import (
    classify_candidate, classify_swap_quote, token_price_from_pair, pendle_pt_to_sy
)

class ProfitabilityFilterTests(unittest.TestCase):
    def test_large_oracle_overvaluation_is_held(self):
        result=classify_candidate(0.0524,1.4873,1.5263,True,10)
        self.assertEqual(result["status"],"ORACLE_MARKET_DEVIATION_HOLD")
        self.assertGreater(result["oracle_overvaluation_pct"],10)

    def test_insufficient_flashloan_capacity(self):
        self.assertEqual(classify_swap_quote(1,0,False),"NO_FLASHLOAN_CAPACITY")

    def test_negative_swap_margin(self):
        self.assertEqual(classify_swap_quote(-0.001,0,True),"UNPROFITABLE_AFTER_SWAP_GAS")

    def test_oracle_deviation_overrides_positive_swap_margin(self):
        self.assertEqual(classify_swap_quote(1,25,True),"ORACLE_MARKET_DEVIATION_HOLD")

    def test_positive_swap_margin_requires_fork(self):
        self.assertEqual(classify_swap_quote(0.01,2,True),"POSITIVE_AFTER_SWAP_GAS_NEEDS_FULL_FORK")

    def test_dex_quote_for_base_token(self):
        pair={"baseToken":{"address":"0xaaa"},"quoteToken":{"address":"0xbbb"},"priceUsd":"1.17","priceNative":"1.17"}
        self.assertAlmostEqual(token_price_from_pair(pair,"0xaaa"),1.17)

    def test_dex_quote_for_quote_token(self):
        pair={"baseToken":{"address":"0xaaa"},"quoteToken":{"address":"0xbbb"},"priceUsd":"1.17","priceNative":"1.17"}
        self.assertAlmostEqual(token_price_from_pair(pair,"0xbbb"),1.0)

    def test_pendle_pt_to_sy_conversion(self):
        self.assertEqual(pendle_pt_to_sy(10**18, 12*10**17), 833333333333333333)

if __name__=="__main__": unittest.main()
