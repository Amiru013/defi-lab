import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from morpho_borrower_discovery import positive_borrow, market_rank

class MorphoBorrowerDiscoveryTests(unittest.TestCase):
    def test_positive_assets(self):
        self.assertTrue(positive_borrow({"borrow_assets":"1","borrow_shares":"0"}))
    def test_positive_shares(self):
        self.assertTrue(positive_borrow({"borrow_assets":"0","borrow_shares":"5"}))
    def test_zero_position_excluded(self):
        self.assertFalse(positive_borrow({"borrow_assets":"0","borrow_shares":"0"}))
    def test_missing_values_are_not_positive(self):
        self.assertFalse(positive_borrow({}))
    def test_malformed_values_are_not_positive(self):
        self.assertFalse(positive_borrow({"borrow_assets":"unknown"}))
    def test_market_rank_uses_debt_when_available(self):
        self.assertGreater(market_rank({"total_borrow_assets":"900"}),market_rank({"total_borrow_assets":"10"}))
    def test_market_rank_falls_back_without_state_fields(self):
        self.assertEqual(market_rank({"market_id":"0x1"}),(0,0))

if __name__=="__main__": unittest.main()
