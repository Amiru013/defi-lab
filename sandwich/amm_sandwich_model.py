#!/usr/bin/env python3
"""Offline-only constant-product AMM sandwich economics model.

This script does not connect to a network, inspect mempools, sign transactions,
or submit swaps. It uses synthetic reserves and transaction sizes to illustrate
how pool fees and execution costs affect a hypothetical two-sided sequence.
"""

from dataclasses import dataclass


@dataclass
class Pool:
    reserve_in: float
    reserve_out: float
    fee_bps: int = 25

    def swap_in_for_out(self, amount_in: float) -> float:
        if amount_in <= 0 or self.reserve_in <= 0 or self.reserve_out <= 0:
            raise ValueError("Amounts and reserves must be positive")
        fee_factor = 1 - self.fee_bps / 10_000
        amount_after_fee = amount_in * fee_factor
        amount_out = self.reserve_out * amount_after_fee / (
            self.reserve_in + amount_after_fee
        )
        self.reserve_in += amount_in
        self.reserve_out -= amount_out
        return amount_out

    def swap_out_for_in(self, amount_in: float) -> float:
        """Same direction naming as swap_in_for_out; returns output token."""
        return self.swap_in_for_out(amount_in)


def run_synthetic_case(
    reserve_token0: float = 1_000_000,
    reserve_token1: float = 1_000_000,
    attacker_leg_token0: float = 2_000,
    user_swap_token0: float = 20_000,
    fee_bps: int = 25,
    gas_cost_token0: float = 8,
    financing_cost_token0: float = 0,
) -> dict:
    """Model token0->token1 user flow and a hypothetical two-leg sequence.

    This is a deterministic pool-state model, not an execution strategy.
    The same pool is updated in sequence: first leg, user swap, unwind.
    """
    pool = Pool(reserve_token0, reserve_token1, fee_bps)

    # Reference outcome for the user without the preceding hypothetical trade.
    reference_pool = Pool(reserve_token0, reserve_token1, fee_bps)
    user_out_without_sequence = reference_pool.swap_in_for_out(user_swap_token0)

    # Synthetic sequence: first leg, user trade, then reverse direction.
    attacker_token1 = pool.swap_in_for_out(attacker_leg_token0)
    user_out_with_sequence = pool.swap_in_for_out(user_swap_token0)

    # Reverse the pool orientation for the unwind: token1 -> token0.
    reverse_pool = Pool(pool.reserve_out, pool.reserve_in, fee_bps)
    attacker_token0_recovered = reverse_pool.swap_in_for_out(attacker_token1)

    gross_pnl = attacker_token0_recovered - attacker_leg_token0
    net_pnl = gross_pnl - gas_cost_token0 - financing_cost_token0

    return {
        "user_out_without_sequence_token1": user_out_without_sequence,
        "user_out_with_sequence_token1": user_out_with_sequence,
        "user_execution_difference_token1": (
            user_out_with_sequence - user_out_without_sequence
        ),
        "attacker_token0_recovered": attacker_token0_recovered,
        "attacker_gross_pnl_token0": gross_pnl,
        "gas_cost_token0": gas_cost_token0,
        "financing_cost_token0": financing_cost_token0,
        "attacker_net_pnl_token0": net_pnl,
        "profitable_after_costs": net_pnl > 0,
        "warning": (
            "Synthetic constant-product model only; excludes block ordering, "
            "slippage reverts, builder competition, and real V3 tick liquidity."
        ),
    }


if __name__ == "__main__":
    result = run_synthetic_case()
    for key, value in result.items():
        print(f"{key}: {value}")
