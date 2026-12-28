# Morpho Blue sUSDS/USDT — Test 02: oracle economic sensitivity

**Status:** Test code and CI workflow committed; execution pending.
**Branch:** `research/susds-oracle-stale-feed-fork`
**Pinned fork block:** Ethereum `26,721,345`
**Market ID:** `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
**Oracle:** `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`
**Collateral:** sUSDS (`0xa3931d71877c0e7a3148cb7eb4463524fec27fbd`)
**Loan asset:** USDT (`0xdac17f958d2ee523a2206206994597c13d831ec7`)
**LLTV:** 96.5%

## Objective

Determine whether a positive but stale synthetic base-feed answer changes the Morpho oracle price and whether that price movement is large enough to change a representative position's modeled health factor.

## Test design

The test reads the real feed answer and the real oracle price at the pinned fork block. It then uses `vm.etch` to replace only the base feed's runtime code inside the local fork with a Chainlink-compatible synthetic feed. The synthetic feed returns a positive answer with `updatedAt = 1`.

Two scenarios are tested:

1. A 2% lower positive answer. The test checks that the oracle price falls and models a hypothetical position with 100 sUSDS collateral and debt equal to 99% of its baseline LLTV borrowing capacity. It applies Morpho Blue's health-factor relation:
   `HF = collateral × oraclePrice × LLTV / (1e36 × debt)`.
   The model should move from healthy to below 1 after the 2% price decline.
2. A 2% higher positive answer. The test checks that oracle price and modeled maximum borrowing capacity both increase.

## Safety boundary

These are local-fork, read-only economic sensitivity tests. The position is explicitly hypothetical, not an identified live borrower. The test does not call Morpho state-changing methods, supply collateral, borrow, repay, liquidate, transfer tokens, sign transactions, or broadcast anything. It does not claim that a third party can manipulate Chainlink's production feed.

## Interpretation limits

A passing result would establish price propagation and the expected mathematical sensitivity of the Morpho health formula under the synthetic feed. It would not establish a production attack path, attacker control of the Chainlink answer, an actual borrower crossing the liquidation threshold, or positive liquidation profitability.

## References

- Morpho Blue source: https://github.com/morpho-org/morpho-blue/blob/main/src/Morpho.sol
- Morpho Blue health and LLTV concepts: https://docs.morpho.org/developers/blue/concepts/ltv/
- Morpho Blue market concepts: https://docs.morpho.org/learn/concepts/blue/
