# Morpho Blue sUSDS/USDT — Test 01: stale-feed acceptance

**Status:** Test harness committed; latest CI execution pending at report time. No pass/fail claim is made.
**Branch:** `research/susds-oracle-stale-feed-fork`
**Pinned fork block:** Ethereum `26,721,345`
**Market:** `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
**Oracle:** `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`
**Base feed:** `0xfF30586cD0F29eD462364C7e81375FC0C71219b1`

## Objective

Check whether the deployed MorphoChainlinkOracleV2 price view rejects a positive answer whose Chainlink `updatedAt` timestamp is far in the past. This is a defensive oracle-liveness check only.

## Source-level observation

The reviewed deployed-source snapshot records that the oracle reader rejects negative answers but does not validate `updatedAt`. The corresponding Morpho Chainlink data-feed library implementation reads `latestRoundData()`, uses only the `answer`, and explicitly documents that staleness is not checked. This is a defense-in-depth concern, not proof of a profitable exploit.

Chainlink's integration documentation recommends checking `updatedAt` against an application-appropriate freshness limit and pausing or switching modes when the value is too old:
- https://docs.chain.link/data-feeds/overview
- https://docs.chain.link/docs/consuming-data-feeds

## Fork test design

The Foundry test creates a fork at the pinned block and performs only oracle view calls. In the local fork, it replaces the base feed's code with a synthetic Chainlink-compatible feed that returns the original positive answer but `updatedAt = 1`. It checks whether the oracle still returns a non-zero price. A second test supplies a negative answer as a control and expects the oracle call to revert.

No Morpho supply, borrow, liquidation, token transfer, wallet signing, or mainnet state change is included.

## Execution history

- Initial CI run `52298935274`: failed before compiling the probe because the repository contains legacy Solidity 0.5.12 tests and the workflow initially compiled the whole repository.
- Isolated CI run `52299072481`: failed at compile time due to an address checksum typo in the new test.
- Corrected test commit: `68a64d1716e37857adc5733115d7d6bbaf1d4947`.
- CI run `52299132573`: queued when this report was written.

## Interpretation pending execution

If the positive stale answer is accepted in the local fork, record the result as **stale answer accepted by oracle view**. This does not establish that an attacker can change a Chainlink feed, that the live feed is currently stale, or that a Morpho position can be profitably liquidated or made insolvent.

The next safe step after this test is to inspect the capped USDT quote wrapper and its underlying feed with the same read-only/fork-only discipline.
