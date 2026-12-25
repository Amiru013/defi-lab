#!/usr/bin/env python3
"""Offline liquidation economics model. No RPC, wallet, or transaction support."""
from __future__ import annotations
from dataclasses import asdict, dataclass
import argparse
import json


@dataclass(frozen=True)
class ProfitInputs:
    debt_repaid_usd: float
    collateral_realizable_usd: float
    flash_loan_fee_usd: float = 0.0
    gas_cost_usd: float = 0.0
    swap_cost_usd: float = 0.0
    failure_cost_allowance_usd: float = 0.0


def calculate(inputs: ProfitInputs) -> dict:
    values = asdict(inputs)
    if any(v < 0 for v in values.values()):
        raise ValueError("All USD inputs must be non-negative")
    gross_surplus = inputs.collateral_realizable_usd - inputs.debt_repaid_usd
    total_costs = (
        inputs.flash_loan_fee_usd
        + inputs.gas_cost_usd
        + inputs.swap_cost_usd
        + inputs.failure_cost_allowance_usd
    )
    net = gross_surplus - total_costs
    cost_fields = total_costs
    return {
        **values,
        "gross_surplus_usd": round(gross_surplus, 8),
        "total_costs_usd": round(cost_fields, 8),
        "net_profit_usd": round(net, 8),
        "roi_on_debt_repaid_pct": round((net / inputs.debt_repaid_usd) * 100, 8)
        if inputs.debt_repaid_usd else None,
        "break_even_collateral_realizable_usd": round(inputs.debt_repaid_usd + total_costs, 8),
        "profitable_before_execution": net > 0,
        "execution_status": "NOT_EXECUTED_OFFLINE_ESTIMATE_ONLY",
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--debt-repaid-usd", type=float, required=True)
    p.add_argument("--collateral-realizable-usd", type=float, required=True,
                   help="Expected proceeds after swap price impact, not oracle mark value")
    p.add_argument("--flash-loan-fee-usd", type=float, default=0.0)
    p.add_argument("--gas-cost-usd", type=float, default=0.0)
    p.add_argument("--swap-cost-usd", type=float, default=0.0)
    p.add_argument("--failure-cost-allowance-usd", type=float, default=0.0)
    a = p.parse_args()
    result = calculate(ProfitInputs(
        a.debt_repaid_usd, a.collateral_realizable_usd, a.flash_loan_fee_usd,
        a.gas_cost_usd, a.swap_cost_usd, a.failure_cost_allowance_usd
    ))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
