# Round 5 — Full Local-Fork Test Report: Three Candidates

**Date:** 2026-12-20  
**Branch:** `research/round5-local-fork-campaign`  
**Final successful run:** [GitHub Actions #50641491626](https://github.com/Amiru013/defi-lab/actions/runs/50641491626)  
**Commit:** `34e7a11958fb9cf6aa96bc62a7b47963e014b3e3`  
**Result:** 4/4 workflow jobs successful; 16/16 Foundry tests successful; Aave SVR stateful rollback scenario successful.

## 1. Executive summary

The three selected candidates were tested on isolated local Anvil forks. The campaign now includes stateful oracle scenarios, market operations, flash-loan callbacks, donation/rounding checks, and liquidation-path tests against real positions read at the pinned fork blocks.

| Candidate | Fork block | Protocol tests | Result |
|---|---:|---:|---|
| Morpho Base USDe/USDC | Base 8453 / 72,421,369 | 7 Foundry tests | 7 passed |
| Morpho sUSDS/USDT | Ethereum 1 / 26,670,288 | 9 Foundry tests | 9 passed |
| Aave V3 SVR | Ethereum 1 / 26,670,288 | 1 stateful rollback campaign with caller/role branches | Passed |
| Compound V3 USDC | Ethereum 1 / 26,670,288 | Deployment smoke only | Passed; not part of the three-candidate deep test scope |

**Important interpretation:** passing tests mean the test scenario executed as expected. They do not mean an exploit was found. All oracle code replacements, token-balance adjustments, and ACL-role changes described below were synthetic local-fork changes. No Mainnet transaction was submitted and no real user asset was moved.

## 2. Execution and isolation

- Foundry with solc 0.8.24 and via-IR.
- Local Anvil forks pinned to the blocks above.
- Foundry test snapshots isolate each test case.
- Aave stateful test uses `evm_snapshot` / `evm_revert`; the local ACL role grant is reverted after the rollback test.
- No private key, signer, or Mainnet transaction was used.
- Test code: `round5-fork-tests/test/Round5StatefulFork.t.sol`.
- Read-only discovery and borrower snapshot: `scripts/run_round5_scenario_checks.py`.
- Aave stateful rollback harness: `scripts/run_round5_aave_svr_stateful.py`.

## 3. Morpho Blue Base — USDe/USDC

**Market:** `0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354`  
**Oracle:** `0xf4b17c79492d68775e22e8dd0a2bb22854a39a47`  
**LLTV:** 91.5%

### 3.1 Seven passing tests

1. Permissionless MetaOracle challenge, timelock expiry, backup selection, healing and return to primary.
2. Challenge revocation when the two feeds reconverge.
3. Healing revocation when deviation returns.
4. No challenge when feed deviation remains below the configured threshold.
5. Morpho flash-loan callback and exact repayment.
6. Collateral supply → borrow 100 USDC → repay all borrow shares → withdraw collateral.
7. Liquidation of a real borrower position after a **synthetic** 1% backup-feed decline and MetaOracle challenge/accept transition.

### 3.2 Real-position risk snapshot

The Morpho Read API was used only to discover candidate borrower addresses. The actual `position()` values were then read from the pinned fork.

- Candidate addresses from indexer: 50.
- Non-zero borrow positions verified on-chain at the fork block: 49.
- Minimum sample Health Factor: **1.006743787600471770**.
- Positions below HF 1 at the pinned oracle price: 0.

Hypothetical collateral-price sensitivity for this 49-position sample:

| Synthetic price shock | Sample positions below HF 1 | Aggregate debt-capacity deficit |
|---:|---:|---:|
| -1% | 1 | 273,164.034834 USDC |
| -5% | 21 | 5,540,057.282901 USDC |
| -10% | 27 | 13,695,121.706911 USDC |
| -20% | 34 | 30,010,964.935976 USDC |

These deficits are reductions in maximum debt capacity, **not realized bad debt or liquidation proceeds**. The sample is the top 50 indexer-discovered positions, not a complete market census.

### 3.3 Synthetic oracle-to-liquidation scenario

The test replaced the backup feed's runtime code on the local fork with a mock 0.99 USD answer, observed the configured deviation, called the permissionless challenge path, advanced the local timestamp through the challenge timelock, and accepted the backup oracle. It then accrued market interest and successfully liquidated 10% of the selected borrow shares.

This proves that the protocol's liquidation path executes when the oracle transition makes that pinned borrower unhealthy. It does **not** prove an external attacker can change the production Chainlink feed, force the MetaOracle transition, or obtain positive net profit. The liquidator's USDC balance was seeded locally for the test; no real attacker funding or DEX exit was modeled.

### 3.4 Assessment

- Confirmed: oracle state machine, challenge/healing timers, flash-loan callback, ordinary borrow/repay/collateral flow, and conditional liquidation path.
- Risk signal: at least one sampled position is close enough to the LLTV boundary that a 1% synthetic collateral-price decline moves it below HF 1.
- Not confirmed: attacker-controlled access to the Chainlink backup feed, a permissionless oracle bypass, or profitable price manipulation.

**Verdict:** economic sensitivity and conditional liquidation demonstrated; no confirmed permissionless exploit.

## 4. Morpho Blue — sUSDS/USDT

**Market:** `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`  
**Oracle:** `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`  
**LLTV:** 96.5%  
**sUSDS implementation:** `0x4e7991e5c547ce825bdeb665ee14a3274f9f61e0`

### 4.1 Nine passing tests

1. Collateral supply → borrow 100 USDT → repay all borrow shares → withdraw collateral.
2. Direct USDS donation invariant using a local balance-slot increment.
3. Morpho flash-loan callback and exact repayment.
4. Stale positive Chainlink answer acceptance.
5. Zero Chainlink answer behavior.
6. Negative Chainlink answer rejection.
7. Liquidation of a pinned borrower position already below HF 1 at the tested oracle price.
8. Monotonic share/asset conversion and rounding checks.
9. `totalAssets()` consistency with full-supply conversion.

### 4.2 Real-position risk snapshot

- Indexer candidate addresses: 19.
- Non-zero borrow positions verified on-chain at the fork block: 19.
- Minimum sample Health Factor: **0.999120136973271188**.
- Positions below HF 1 at the pinned oracle price: **1**.

Hypothetical price sensitivity:

| Synthetic price shock | Sample positions below HF 1 | Aggregate debt-capacity deficit |
|---:|---:|---:|
| -1% | 1 | 0.000458 USDT |
| -5% | 7 | 12,162.943572 USDT |
| -10% | 13 | 1,169,828.133013 USDT |
| -20% | 14 | 3,532,591.479324 USDT |

The one position below HF 1 at the pinned block was used in a local liquidation test. The Morpho liquidation call succeeded and returned non-zero repaid assets and seized collateral. The test funded the liquidator by a local token-balance storage adjustment. This is not a statement that the position remains liquidatable at the latest live block.

### 4.3 Donation and conversion

The test increased the sUSDS vault's underlying USDS balance by 1e18 on the local fork, then checked:

- `convertToAssets(1e18)` remained unchanged.
- `totalAssets()` remained unchanged.
- The baseline underlying balance was restored by the test snapshot.

This supports the source-level conclusion that direct underlying-balance donation does not directly raise the share conversion rate, which is based on the savings-rate accounting state (`chi/ssr/rho`). It is not evidence that every vault accounting edge case is safe.

### 4.4 Oracle answer validity and freshness

The local fork replaced the base feed code with controlled Chainlink-compatible mocks:

- Positive answer with `updatedAt = 1`: accepted by the oracle.
- Zero answer: accepted and produced a zero oracle price.
- Negative answer: rejected/reverted.

This is consistent with the Morpho Chainlink oracle library's documented behavior: it rejects negative answers but does not itself enforce feed staleness. A stale feed can therefore remain an input to the oracle if the upstream feed stops updating. The test does not show that an external attacker can set the production feed answer.

### 4.5 Assessment

- Confirmed: donation does not alter sUSDS share conversion in the tested path; rounding invariants tested; normal borrow/repay and flash loan tested; stale positive answer accepted; zero answer yields zero price; negative answer rejected; one pinned unhealthy position was liquidatable.
- Risk signals: 96.5% LLTV leaves little collateral buffer; one sampled borrower was already below HF 1 at the pinned block; feed freshness is not enforced inside the Morpho Chainlink data-feed helper.
- Not confirmed: external attacker control of Chainlink answers, profitable donation manipulation, vault upgrade abuse, or positive net liquidation P&L after market execution costs.

**Verdict:** no donation exploit demonstrated; feed freshness and high-LLTV borrower risk remain relevant operational/economic concerns.

## 5. Aave V3 Ethereum — SVR Oracle Steward

**Steward:** `0x8b493f416f5f7933cc146b1899c069f2361cad60`  
**Asset tested:** cbBTC `0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf`  
**ACLManager:** `0xc2aacf6553d20d1e9d78e365aaba8032af9c85b0`

### 5.1 Observed state

The harness read the actual guardian address from the Steward contract:

- Guardian: `0x2cfe3ec4d5a6811f4b8067f0de7e47dfa938aa30`.
- Steward `isAssetListingAdmin`: false.
- Steward `isPoolAdmin`: false.
- Current asset source matched the configured SVR feed.
- A cached pre-SVR oracle existed.

### 5.2 Stateful rollback results

1. Unprivileged caller: rejected by `onlyGuardian`.
2. Actual configured Guardian before ACL restoration: `disableSvrOracle(asset)` reverted with reason `5`.
3. On the local fork only, the ACL admin impersonation granted `AssetListingAdmin` to the Steward.
4. The actual Guardian then called `disableSvrOracle(asset)`; the transaction succeeded.
5. Aave Oracle's source for cbBTC returned to the cached pre-SVR oracle.
6. The complete local state was reverted to the original snapshot.

### 5.3 Assessment

This reproduces a **privileged operational-control gap**: the guardian identity is correct, but the Steward lacks the Aave ACL role required by the downstream `AaveOracle.setAssetSources()` call. The Steward's rollback method is guardian-only, while Aave Oracle's source-setting method is restricted to AssetListingAdmin or PoolAdmin.

The local role grant demonstrates the condition under which rollback works; it is a governance/ACL action, not something an ordinary attacker can perform.

**Verdict:** operational rollback failure reproduced for the tested asset and pinned state; no permissionless asset-theft exploit demonstrated.

## 6. Cross-candidate coverage matrix

| Test family | Morpho Base | Morpho sUSDS | Aave SVR |
|---|---|---|---|
| Oracle lifecycle / source transition | Stateful synthetic challenge + healing | Feed answer/freshness mocks | Actual guardian rollback path |
| Invalid/stale price input | Backup-feed price shock | Stale positive, zero, negative | Not applicable to this steward test |
| Donation / share accounting | Not applicable | Local donation invariant | Not applicable |
| Rounding | Basic market accounting | Conversion monotonicity/rounding | Not applicable |
| Flash loan | Callback + exact repayment | Callback + exact repayment | Not applicable |
| Borrow / repay / collateral withdrawal | Passed | Passed | Not applicable |
| Liquidation | Real pinned borrower after synthetic oracle transition | Real pinned borrower at pinned oracle price | Not applicable |
| ACL / unauthorized caller | Not applicable | Not applicable | Unauthorized denied; Guardian tested |
| Net attacker P&L after gas/slippage/DEX exit | Not completed | Not completed | Not applicable |
| Cross-protocol/MEV composition | Not completed | Not completed | Not completed |
| Upgrade/timelock/privileged rate mutation | Not completed | Not completed | Not completed |

## 7. Final verdict

- **16/16 Foundry tests passed:** 7 for Morpho Base and 9 for Morpho sUSDS.
- **Aave SVR stateful rollback test passed** after reproducing the missing-role failure and demonstrating local-only role restoration.
- **4/4 GitHub Actions jobs completed successfully.**
- **No confirmed permissionless exploit was established.**
- Morpho Base has measurable sensitivity near its 91.5% LLTV boundary; a synthetic 1% backup-feed decline made a sampled borrower liquidatable.
- Morpho sUSDS had one sampled borrower below HF 1 at the pinned block; stale positive feed data was accepted and zero feed data produced zero oracle price.
- Aave SVR has a reproducible privileged rollback dependency caused by the Steward's missing AssetListingAdmin/PoolAdmin role.
- No positive net attacker P&L was established. Liquidation tests used synthetic local balances and did not model DEX slippage, gas, MEV, external flash liquidity, or an attacker-controlled price source.

## 8. Evidence and source references

### GitHub Actions artifacts
- [Morpho Base artifact](https://github.com/Amiru013/defi-lab/actions/runs/50641491626/artifacts/17371618685)
- [Morpho sUSDS artifact](https://github.com/Amiru013/defi-lab/actions/runs/50641491626/artifacts/17371958481)
- [Aave SVR artifact](https://github.com/Amiru013/defi-lab/actions/runs/50641491626/artifacts/17372163368)
- [Compound smoke-only artifact](https://github.com/Amiru013/defi-lab/actions/runs/50641491626/artifacts/17371259242)

### Official implementation references
- [Morpho Blue Oracles repository](https://github.com/morpho-org/morpho-blue-oracles)
- [MorphoChainlinkOracleV2 implementation](https://github.com/morpho-org/morpho-blue-oracles/blob/main/src/morpho-chainlink/MorphoChainlinkOracleV2.sol)
- [Morpho Blue core repository and flash-loan description](https://github.com/morpho-org/morpho-blue)
- [Aave SvrOracleSteward implementation](https://github.com/bgd-labs/aave-stewards/blob/main/src/risk/SvrOracleSteward.sol)
- [Aave Oracle source-setting ACL restriction](https://github.com/aave-dao/aave-v3-origin/blob/main/src/contracts/misc/AaveOracle.sol)
- [Aave Ethereum permissions book](https://github.com/aave-dao/aave-permissions-book/blob/main/out/ETHEREUM-V3.md)

