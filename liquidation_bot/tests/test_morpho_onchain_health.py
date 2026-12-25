import unittest
from liquidation_bot.morpho_onchain_health import calculate_health, ceil_div, WAD

class HealthMathTests(unittest.TestCase):
    def test_ceil_div(self):
        self.assertEqual(ceil_div(10,3),4)

    def test_healthy_position(self):
        state=(1000,1000,500,500_000_000,100,0)
        h=calculate_health(100_000_000,200,state,WAD,10**36,0,100)
        self.assertFalse(h["is_liquidatable"])
        self.assertEqual(h["health_factor_wad"],2*WAD)

    def test_liquidatable_position(self):
        state=(1000,1000,500,500_000_000,100,0)
        h=calculate_health(100_000_000,50,state,WAD,10**36,0,100)
        self.assertTrue(h["is_liquidatable"])
        self.assertLess(h["health_factor_wad"],WAD)

    def test_accrual_increases_debt_capacity_usage(self):
        state=(1000,1000,500,500_000_000,100,0)
        h0=calculate_health(100_000_000,1000,state,WAD,10**36,0,100)
        h1=calculate_health(100_000_000,1000,state,WAD,10**36,10**12,100+86400)
        self.assertGreater(h1["debt_assets"],h0["debt_assets"])

    def test_zero_debt_has_no_health_factor(self):
        state=(1000,1000,500,500_000_000,100,0)
        h=calculate_health(0,200,state,WAD,10**36,0,100)
        self.assertIsNone(h["health_factor_wad"])
        self.assertFalse(h["is_liquidatable"])

if __name__=="__main__": unittest.main()
