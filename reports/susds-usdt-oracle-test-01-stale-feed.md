# Morpho Blue sUSDS/USDT — Test 01: stale-feed acceptance

**Status:** Confirmed in a controlled local fork.
**Branch:** `research/susds-oracle-stale-feed-fork`
**Pinned fork block:** Ethereum `26,721,345`
**Market:** `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
**Oracle:** `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`
**Base feed:** `0xfF30586cD0F29eD462364C7e81375FC0C71219b1`

## Objective

Check whether the deployed MorphoChainlinkOracleV2 price view rejects a positive answer whose Chainlink `updatedAt` timestamp is far in the past. This is a defensive oracle-liveness check only.

## Fork test design

The Foundry test creates a fork at the pinned block and performs only oracle view calls. In the local fork, it replaces the base feed's code with a synthetic Chainlink-compatible feed that returns a positive answer but `updatedAt = 1`. It checks whether the oracle still returns a non-zero price. A second test supplies a negative answer as a control and expects the oracle call to revert.

No Morpho supply, borrow, liquidation, token transfer, wallet signing, or mainnet state change is included.

## Execution history

- Runs `52298935274`, `52299072481`, `52299132573`, and `52300307373` were earlier compile, checksum, or RPC historical-state failures; none established stale-feed behavior.
- Run `52302492826`, commit `d62a49960301cbf076b1de4d557adf6b622dcfb1`: **PASS**, using `https://eth.drpc.org`. The first RPC (`https://1rpc.io/eth`) did not serve the required historical state; sequential fallback selected dRPC.
  - `testNegativeAnswerIsRejected()`: **PASS**.
  - `testPositiveButVeryStaleFeedStillProducesOraclePrice()`: **PASS**.
  - Suite: 2 passed, 0 failed.

## Interpretation

The controlled fork confirms that this oracle path rejects a negative answer but accepts a positive answer even when its synthetic `updatedAt` is `1`. The result confirms missing freshness enforcement on the tested path. It does **not** show that an attacker can alter Chainlink's live answer, that the production feed was stale at the snapshot, or that a real borrower can be profitably liquidated.

The next validation is economic sensitivity: quantify how an altered positive answer propagates into the Morpho price and health-factor formula, separately from any claim about live exploitability.
