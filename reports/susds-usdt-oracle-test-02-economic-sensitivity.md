# Morpho Blue sUSDS/USDT — Test 02: oracle economic sensitivity

**Status:** Confirmed in a controlled local fork; 2 tests passed.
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

Two scenarios were tested:

1. **2% lower positive answer:** the oracle price falls. A hypothetical position with 100 sUSDS collateral and debt equal to 99% of its baseline LLTV borrowing capacity moves from a modeled health factor of approximately **1.0101** to **0.9899**. This crosses the Morpho health threshold of 1.
2. **2% higher positive answer:** the oracle price and modeled maximum borrowing capacity both increase.

The model follows Morpho Blue's health relation:
`HF = collateral × oraclePrice × LLTV / (1e36 × debt)`.
The modeled position is intentionally near the LLTV boundary; it is not an identified live borrower.

## Execution

- GitHub Actions run: [52303926199](https://github.com/Amiru013/defi-lab/actions/runs/52303926199)
- Commit tested: `1fef7c5c9c7d4708813fd7d946338b107e942dcc`
- RPC: `https://eth.drpc.org`
- Foundry result: **2 passed, 0 failed**.
  - `testStalePositiveTwoPercentDropCanFlipNearThresholdHealthModel()`: **PASS**
  - `testStalePositiveTwoPercentRiseIncreasesModeledBorrowCapacity()`: **PASS**

## Safety boundary

These are local-fork, read-only economic sensitivity tests. The test does not call Morpho state-changing methods, supply collateral, borrow, repay, liquidate, transfer tokens, sign transactions, or broadcast anything. It does not claim that a third party can manipulate Chainlink's production feed.

## Interpretation limits and next proof required

The test establishes that a changed positive base-feed answer propagates into the Morpho oracle price and that the protocol's health formula is linearly sensitive to that price. It does **not** establish that the real Chainlink answer can be manipulated by an ordinary attacker, that the live feed was stale at the snapshot, or that any current borrower crossed the liquidation threshold.

To establish position-level economic impact, the next step is to retrieve the actual borrower positions at a single pinned block, independently recompute their health factors from on-chain market and position state, and run the same read-only sensitivity against those real positions. No liquidation transaction is needed.

## References

- Morpho Blue source: https://github.com/morpho-org/morpho-blue/blob/main/src/Morpho.sol
- Morpho Blue health and LLTV concepts: https://docs.morpho.org/developers/blue/concepts/ltv/
- Morpho Blue market concepts: https://docs.morpho.org/learn/concepts/blue/
