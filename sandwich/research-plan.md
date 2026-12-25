# PancakeSwap MEV Research Plan

**Status:** initialized; no PancakeSwap fork test or live profitability measurement has been run yet.

## Questions to answer

### A. How does a sandwich bot work?

At a high level, the bot/searcher needs:
1. A pending swap to be visible through an order-flow source.
2. A pool/path where the target trade has meaningful price impact.
3. An estimate that the two-sided sequence could leave positive value after pool fees and execution costs.
4. A way to obtain favorable transaction ordering.
5. A successful unwind after the target swap.

This is a conceptual lifecycle only. This project will not implement live victim detection or transaction submission.

### B. Does it always make money?

No. Profit is conditional. Relevant failure/cost terms include:
- Pool swap fees on both searcher legs.
- Price impact and the victim's own slippage bound.
- Gas and priority fees.
- Competition from other searchers and block builders.
- Transaction reordering, partial inclusion, or failed execution.
- Adverse price movement before the unwind.
- MEV-protected/private order flow that hides the target transaction from public-mempool observers.

A backtest must report gross and net results separately, include failed opportunities, and avoid survivorship bias.

### C. Can a flash loan fund it?

A classic sandwich has two attacker transactions with the target transaction between them. An Aave flash loan is borrowed and repaid atomically within one transaction. It therefore cannot ordinarily fund the first leg and remain outstanding while a separate victim transaction executes before the repayment transaction.

A flash swap can support other atomic arbitrage patterns, but that is not automatically a classic sandwich. The precise callback and repayment constraints must be reviewed per pool/protocol.

### D. PancakeSwap-specific defense

PancakeSwap documents MEV Guard on BNB Chain and describes it as routing through private relays and other protections to reduce frontrunning/sandwich exposure. This research should compare protected and ordinary transaction-routing assumptions without attempting to bypass protection against real users.

## Test matrix

| Test | Environment | Purpose | Status |
|---|---|---|---|
| Source/documentation review | Official docs/repos | Confirm mechanics and endpoints | Started |
| Offline AMM model | Local Python | Understand price impact and cost sensitivity | Added |
| Historical data study | Read-only chain data | Estimate frequency and realized net outcomes | Pending |
| Local fork | Isolated BNB Chain fork | Reproduce synthetic ordering scenarios | Pending |
| MEV Guard comparison | Documentation + controlled test | Assess defensive routing | Pending |

## Evidence labels

- **Documented:** stated in official docs or source code.
- **Modeled:** produced by the offline mathematical model.
- **Fork-tested:** reproduced on a local fork with recorded block and test output.
- **Observed:** measured from public read-only chain data.
- **Unverified:** hypothesis without sufficient evidence.

Do not describe a modeled result as a live bot result or a fork result.
