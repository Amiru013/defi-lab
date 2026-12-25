# PancakeSwap Sandwich / MEV Research

This directory contains an isolated research track for understanding sandwich MEV on PancakeSwap V2/V3 and evaluating defenses.

## Scope

- Explain the observable lifecycle of a sandwich bot at a conceptual level.
- Measure whether a synthetic trade sequence is profitable after pool fees, gas, and financing costs.
- Distinguish public-mempool visibility, private transaction routing, and block ordering.
- Assess whether flash liquidity can fund a strategy without assuming it can remain outstanding across transactions.
- Compare unprotected routing with PancakeSwap MEV Guard.

## Safety and execution boundary

- No live mempool surveillance, victim selection, transaction signing, bundle submission, front-running, or back-running.
- No mainnet state-changing calls or real swaps.
- Code in this directory is offline-only and uses synthetic constant-product pool inputs.
- Any future fork tests must be local, isolated, and use synthetic transactions/accounts.
- A candidate mechanism is not a vulnerability or a guaranteed profit source.

## Research sequence

1. **Protocol mapping:** identify PancakeSwap V2/V3 routers, factories, pools, fee tiers, and BNB Chain transaction-ordering assumptions from official sources.
2. **Bot anatomy:** document the conceptual stages: pending-trade visibility, feasibility estimation, inclusion/order uncertainty, and post-trade unwind.
3. **Economics:** model price impact, pool fees, gas, financing costs, failed execution, and competition.
4. **Flash liquidity:** determine the repayment boundary and whether a flash loan can actually span the required ordering sequence.
5. **Defenses:** evaluate MEV Guard/private routing, slippage limits, transaction deadlines, and liquidity depth.
6. **Evidence report:** separate source review, offline model, local-fork test, and live read-only observations.

## Initial conclusion

A flash loan is not a free multi-transaction credit line. Aave-style flash loans must be repaid before the borrowing transaction ends. A sandwich requires the target transaction to be ordered between the attacker's two legs. A single ordinary flash-loan transaction cannot leave the borrowed principal outstanding across the victim's separate transaction. Alternative same-transaction flash-swap/arbitrage designs are a different execution pattern and must not be conflated with a classic sandwich.

## Sources

- PancakeSwap MEV Guard: https://docs.pancakeswap.finance/trading-tools/pancakeswap-mev-guard
- PancakeSwap MEV Guard FAQ: https://docs.pancakeswap.finance/trading-tools/trading-tools-faq/mev-guard-faq
- Aave V3 flash loans: https://aave.com/docs/aave-v3/guides/flash-loans
- Uniswap V3 flash swaps (mechanics reference): https://developers.uniswap.org/docs/protocols/v3/guides/flash-swaps/getting-started
