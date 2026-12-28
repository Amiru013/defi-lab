# Morpho Blue sUSDS/USDT — Test 01: stale-feed acceptance

**Status:** Inconclusive; two RPC endpoints failed for infrastructure reasons.
**Branch:** `research/susds-oracle-stale-feed-fork`
**Pinned fork block:** Ethereum `26,721,345`
**Market:** `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
**Oracle:** `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`
**Base feed:** `0xfF30586cD0F29eD462364C7e81375FC0C71219b1`

## Objective

Check whether the deployed MorphoChainlinkOracleV2 price view rejects a positive answer whose Chainlink `updatedAt` timestamp is far in the past. This is a defensive oracle-liveness check only.

## Source-level observation

The reviewed deployed-source snapshot indicates that the oracle reader rejects negative answers but does not validate `updatedAt`. The corresponding Morpho Chainlink data-feed library reads `latestRoundData()`, uses the answer, and documents that staleness is not checked. This is a defense-in-depth concern, not proof of a profitable exploit.

Chainlink integration guidance recommends checking `updatedAt` against an application-appropriate freshness limit and pausing or switching modes when the value is too old:
- https://docs.chain.link/data-feeds/overview
- https://docs.chain.link/docs/consuming-data-feeds

## Fork test design

The Foundry test creates a fork at the pinned block and performs only oracle view calls. In the local fork, it replaces the base feed's code with a synthetic Chainlink-compatible feed that returns a positive answer but `updatedAt = 1`. It checks whether the oracle still returns a non-zero price. A second test supplies a negative answer as a control and expects the oracle call to revert.

No Morpho supply, borrow, liquidation, token transfer, wallet signing, or mainnet state change is included.

## Execution history

- Run `52298935274`: failed before compiling the probe because the repository contains legacy Solidity 0.5.12 tests and the workflow initially compiled the whole repository.
- Run `52299072481`: isolated compile failed due to an address checksum typo.
- Run `52299132573`, commit `68a64d1716e37857adc5733115d7d6bbaf1d4947`: isolated compile succeeded. `testNegativeAnswerIsRejected()` **PASS**. The stale-positive test did not reach an assertion: the PublicNode endpoint returned `state not available: historical state` while Foundry attempted to read storage for a dependency at the pinned block. This is an RPC historical-state failure, not a test assertion result.
- Run `52300307373`, commit `fc38dd2434558b0c054f4e37bb69d53ede8b39bc`: failed during `setUp()` before either test ran. The alternate endpoint `https://eth.llamarpc.com` returned Cloudflare HTTP 522 (origin connection timeout). This is endpoint availability failure; it provides no evidence for or against stale-answer acceptance.

## Interpretation

The stale-positive behavior remains **unconfirmed by fork execution**. The source review suggests missing freshness validation, but this test has not yet established the behavior on a fork. Even if the synthetic stale answer is accepted, that would only show that the oracle view consumes a stale answer in the controlled local fork. It would not establish that an attacker can change a Chainlink feed, that the live feed is stale, or that a Morpho position can be profitably liquidated or made insolvent.

The next safe step is to complete this test before proceeding to the capped USDT quote wrapper or other hypotheses.
