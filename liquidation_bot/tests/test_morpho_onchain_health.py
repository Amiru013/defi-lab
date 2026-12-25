import unittest
from liquidation_bot.morpho_onchain_health import (
    calculate_health, calculate_liquidation_plan, ceil_div,
    liquidation_incentive_factor, WAD
)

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

    def test_accrual_increases_debt(self):
        state=(1000,1000,500,500_000_000,100,0)
        h0=calculate_health(100_000_000,1000,state,WAD,10**36,0,100)
        h1=calculate_health(100_000_000,1000,state,WAD,10**36,10**12,100+86400)
        self.assertGreater(h1["debt_assets"],h0["debt_assets"])

    def test_liquidation_incentive_factor(self):
        lif=liquidation_incentive_factor(915*10**15)
        self.assertGreater(lif,WAD)
        self.assertLess(lif,115*10**16)

    def test_underwater_plan_seizes_all_collateral_and_writes_off_debt(self):
        state=(1000,1000,500,500_000_000,100,0)
        plan=calculate_liquidation_plan(100_000_000,50,state,915*10**15,10**36)
        self.assertTrue(plan["plan_valid"])
        self.assertTrue(plan["collateral_fully_seized"])
        self.assertGreater(plan["bad_debt_written_off_assets_raw"],0)
        self.assertGreater(plan["gross_surplus_loan_assets_raw"],0)

if __name__=="__main__": unittest.main()
