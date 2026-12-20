# Round 6 — Deep Exploitability & Economic Validation: Initial Results

**Date:** 2026-12-20  
**Branch:** `research/round6-deep-exploitability`  
**Successful workflow run:** [GitHub Actions #50642944972](https://github.com/Amiru013/defi-lab/actions/runs/50642944972)  
**Result:** 4/4 jobs successful; 18/18 Foundry tests successful across the three test suites; Aave SVR rollback regression also successful.

## 1. Execution and safety

All work ran on isolated local Anvil forks pinned to the Round-5 blocks:
- Base 8453: block 72,421,369.
- Ethereum 1: block 26,670,288.

No Mainnet transaction was submitted. No signer or private key was used. Morpho borrower scans used only `eth_call` on the local fork. Compound stale-feed tests used `vm.etch` to replace a feed's runtime code on the local fork; this is a synthetic regression input, not a change to the live feed.

## 2. Morpho — expanded borrower coverage

The public Morpho Blue borrow-position endpoint was paginated to its terminal cursor for each market. Every returned address was re-read through `position()` at the pinned fork block. The aggregate verified borrower shares exactly matched the market's total borrow shares in both markets.

Morpho documents the endpoint as weakly consistent latest-indexed data, not a historical snapshot. The exact share-sum match is strong coverage evidence for these pinned blocks, but the indexer/fork block mismatch and endpoint consistency model remain recorded limitations.

### Base USDe/USDC

- Market: `0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354`
- Indexed addresses: 55.
- Non-zero borrow positions verified at block 72,421,369: 54.
- Read errors: 0.
- Verified borrower-share coverage: **100%** of total market borrow shares.
- Positions below HF 1 at the pinned oracle price: 0.
- Minimum computed HF: 1.000000000000000000; this minimum belongs to a dust position with 1 raw USDC unit of debt. The next position's HF is 1.006743787600471770.
- Total supply assets: 233,749,280.014516 USDC.
- Total borrow assets: 204,911,724.316970 USDC.
- Available cash (supply assets less borrow assets): 28,837,555.697546 USDC.

Synthetic collateral-price sensitivity (not a reachable manipulation):
| Assumed collateral price move | Positions below HF 1 | Debt-capacity deficit |
|---:|---:|---:|
| -1% | 2 | 273,164.034835 USDC |
| -5% | 23 | 5,540,057.282903 USDC |
| -10% | 29 | 13,695,121.706914 USDC |
| -20% | 36 | 30,010,964.935982 USDC |

The debt-capacity deficit is not bad debt or liquidation proceeds.

### Ethereum sUSDS/USDT

- Market: `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
- Indexed addresses: 19.
- Non-zero borrow positions verified at block 26,670,288: 19.
- Read errors: 0.
- Verified borrower-share coverage: **100%** of total market borrow shares.
- Positions below HF 1 at the pinned oracle price: 1.
- Minimum HF: **0.999120136973271188**.
- Total supply assets: 29,398,857.983316 USDT.
- Total borrow assets: 22,934,870.810779 USDT.
- Available cash: 6,463,987.172537 USDT.

Synthetic collateral-price sensitivity:
| Assumed collateral price move | Positions below HF 1 | Debt-capacity deficit |
|---:|---:|---:|
| -1% | 1 | 0.000458 USDT |
| -5% | 7 | 12,162.943572 USDT |
| -10% | 13 | 1,169,828.133013 USDT |
| -20% | 14 | 3,532,591.479324 USDT |

The one position already below HF 1 was previously liquidated successfully in the local fork. Liquidator funding was synthetic; no positive net P&L was established.

## 3. Compound III Ethereum USDC — oracle freshness behavior

The Comet inventory enumerated **13 collateral assets** and recorded the protocol-consumed `getPrice(feed)`, feed address, decimals, round ID, answer, `updatedAt`, `answeredInRound`, and observed age.

Largest observed ages at the pinned block:
- USDe collateral token (`0x4c9edd5852cd905f086c759e8383e09bff1e68b3`): 29,532 seconds.
- cbBTC (`0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf`): 23,736 seconds.
- Collateral token `0x18084fba666a33d37592fa2633fd49a74dd93a88`: 17,880 seconds.

These are observed ages, not automatically stale feeds: a feed-specific heartbeat/deviation policy must be checked before assigning a stale verdict.

### Local-fork regression

Two additional Foundry tests passed:
1. A positive Chainlink-compatible answer with `updatedAt = 1` was accepted by Comet `getPrice()`.
2. Zero and negative answers were rejected.

This reproduces the source-level behavior: the deployed Comet path consumes the answer from `latestRoundData()`, rejects non-positive values, and does not validate `updatedAt`, `roundId`, or `answeredInRound` in `getPrice()`. The test uses a synthetic feed replacement on the local fork; it does not prove an attacker can freeze or alter an upstream Chainlink feed.

The behavior is already publicly tracked in Compound repository issue #1103; this report records an independent local-fork reproduction, not a novel disclosure.

**Assessment:** confirmed oracle-freshness validation gap in the Comet price-consumption path; economic exploitability depends on upstream feed behavior, feed-specific heartbeat, and whether a stale answer can persist while borrower/liquidation state changes. No permissionless exploit or profit was demonstrated.

## 4. Aave SVR

The existing stateful rollback scenario was rerun successfully in this campaign. The earlier conclusion remains unchanged: Guardian rollback was blocked by the Steward's missing Aave ACL role; local ACL restoration enabled the rollback; the local fork state was reverted. This remains a privileged operational-control issue, not a permissionless exploit.

## 5. Test totals and artifacts

- Morpho Base: 7/7 Foundry tests.
- Morpho sUSDS: 9/9 Foundry tests.
- Compound Comet stale-feed regression: 2/2 Foundry tests.
- Total Foundry tests: **18/18 passed**.
- Aave SVR stateful regression: passed.
- GitHub Actions: **4/4 jobs successful**.

Artifacts:
- [Morpho Base evidence](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17372936158)
- [Morpho sUSDS evidence](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17372474572)
- [Compound oracle inventory + regression logs](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17373350101)
- [Aave SVR evidence](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17373335202)

## 6. Remaining work

1. Build execution-cost-aware liquidation P&L using executable DEX quotes on the same pinned forks; include gas, swap price impact, flash-liquidity fees, partial fills and collateral-to-debt conversion. Do not call an oracle-marked gross edge profit.
2. Resolve and test all Aave SVR-configured assets, not only cbBTC; enumerate the Steward's complete configuration from verified source/events if no on-chain list method exists.
3. For Compound, map feed heartbeat/deviation expectations and proxy/aggregator provenance for all 13 collateral feeds; test the stale-positive case against actual feed configuration before assigning severity.
4. Continue with Kamino NOPAL only after refreshing obligations and confirming a reproducible Solana local-validator environment.

**Current verdict:** no confirmed permissionless theft/exploit or positive attacker P&L. Round 6 has upgraded borrower coverage to 100% of pinned market borrow shares for the two Morpho markets and reproduced Compound's stale-positive feed acceptance locally.


## 7. Follow-up — execution-cost-aware Morpho liquidation quote

A later fork run added a bounded Uniswap V3 QuoterV2 route search to the Morpho Base liquidation test. In the synthetic 1% backup-oracle decline scenario, the test liquidated 10% of the selected borrow shares and then quoted the seized collateral back into the loan token.

Observed event values (USDC has 6 decimals):
- Oracle-marked gross liquidation edge: **+215,078.979199 USDC**.
- Repaid debt: **8,219,390.793408 USDC**.
- Seized collateral: **8,519,666.436978 collateral tokens** (18-decimal raw amount).
- Best quote among the bounded Uniswap V3 routes tested: **711,014.358135 USDC**.
- Quote-based gross P&L before gas: **−7,508,376.435273 USDC**.
- Gas estimate: 132,899 liquidation gas + 1,926,205 Quoter swap gas; base fee 5,000,000 wei.
- Gas converted through the tested WETH/USDC quote: **0.016118 USDC**.
- Quote-based net after base-fee gas: **−7,508,376.451391 USDC**.

**Interpretation:** the positive oracle-marked edge disappears when the seized collateral is priced through the tested Uniswap V3 exit route. This is a quote-only result on a local fork, not an executed swap or guaranteed fill. The route search is bounded to a small set of direct and WETH-mediated V3 fee tiers; it does not cover every DEX, aggregator, private liquidity source, or route. The liquidator's debt-token funding was seeded synthetically in the test, so financing/flash-liquidity costs are not represented. The gas estimate uses base fee and a Quoter gas estimate; it omits priority fees and Base L1 data fees. No actual attacker profit was demonstrated.

## 8. Aave SVR enumeration follow-up

Workflow run [#50643447908](https://github.com/Amiru013/defi-lab/actions/runs/50643447908) completed the Morpho Base (7/7), Morpho sUSDS (9/9), and Compound inventory/regression jobs successfully. The Aave SVR stateful rollback test also passed, but the new event-based all-asset enumeration step failed after scanning the Steward configuration events with an RPC error: `eth_call: odd number of digits`. This is a tooling/ABI-argument construction failure, not a protocol finding. A diagnostic version now validates target/calldata lengths and prints the exact failing call; the sequential diagnostic attempt was superseded. The current parallel/adaptive scanner is queued in [workflow run #50645777024](https://github.com/Amiru013/defi-lab/actions/runs/50645777024); the prior EVM run [#50643741137](https://github.com/Amiru013/defi-lab/actions/runs/50643741137) has its Morpho and Compound jobs successful while Aave enumeration remains in progress. Do not treat the Aave asset enumeration as complete until the parallel run emits a complete asset list and zero failed ranges.

## 9. Kamino / Solana local simulation follow-up

The existing Kamino NOPAL/Plume Vaults snapshot is not sufficient to support a live liquidation finding:
- Market: `HMNm3ZrAvG4zKVv5zpMDA6DKduc612156RUsdAAZf4TC`.
- NOPAL reserve: `nusghtnbEsKDW9xKfj2sUwHRrkkot9k8khtsVncQHsH`; mint `GArhnnDj3GYhmQeApKVXaRv4TQFwhPcs3SNF6FXsTeXq`.
- Recorded NOPAL Scope price/TWAP were 1.126423 / 1.12642069, both 58 seconds old at the 2026-12-20 12:13 UTC collection.
- 39 obligations had active debt and used the collateral; all 39 failed the conservative freshness/reconciliation gate, leaving **zero model-valid positions**.
- The 0.95 price scenario marked 19 stale stored snapshots unhealthy with approximately 226,065.28 USD gross deficit, but this is not a valid current liquidation estimate because none of the positions passed the model gate.
- The separate USDC reserve has a 0.97 Scope floor, but its max LTV is 0 and the API exposure report found no active debt using it as eligible collateral in this market.

The project now exports a fresh read-only NOPAL obligation/reserve fixture and runs a real Kamino KLend program build inside isolated LiteSVM. The test refreshes one current on-chain obligation using only locally loaded account copies. Workflow: [Round 6 Kamino LiteSVM](https://github.com/Amiru013/defi-lab/actions/workflows/round6-kamino-litesvm.yml). This is a local simulation; no Solana mainnet transaction is submitted. The test is still pending and no refresh result is claimed yet.

## 10. Current evidence status

- Morpho borrower-share coverage at pinned blocks: 100% for the two scanned markets.
- Morpho Base synthetic liquidation exit quote: strongly negative under the bounded V3 route set.
- Compound: positive stale feed answer accepted in the local fork; zero/negative rejected.
- Aave: privileged rollback path reproduced; full all-asset enumeration still pending a diagnostic rerun.
- Kamino NOPAL: historical stale-snapshot sensitivity is not a current exploit; live-account refresh is being tested in LiteSVM.
- Overall: **no confirmed permissionless theft/exploit or positive attacker P&L**.


### NOPAL Scope TWAP configuration behavior

Source review of the pinned Kamino KLend commit shows:
- `TokenInfo::is_twap_enabled()` returns `max_twap_divergence_bps > 0`.
- When false, the price-check path sets `TWAP_CHECKED` and `TWAP_AGE_CHECKED` to true without comparing the configured TWAP value or checking its timestamp.
- The NOPAL reserve snapshot has a live Scope price chain rooted at entry 505 and a configured TWAP chain rooted at entry 506; both configured age limits are 180 seconds, but `max_twap_divergence_bps = 0`. The TWAP entry 506 is a PythLazerEMA node derived from spot entry 505, so it is not an independent oracle source.

A new LiteSVM regression test now loads the real NOPAL reserve and Scope OraclePrices account, changes only the local test copy of TWAP entry 506 to 0.70 with timestamp 1, leaves the spot price fresh, and attempts the real KLend `refresh_reserve` instruction. This is a local synthetic oracle-state test designed to confirm the zero-threshold behavior; it does not show that an attacker can modify Scope account data. Result pending in the Kamino workflow.

Pinned source references:
- [TokenInfo::is_twap_enabled](https://github.com/Kamino-Finance/klend/blob/c3258aaab68c1820fb0e34cab33d0d5e09ebf118/programs/klend/src/state/token_info.rs)
- [Price/TWAP status checks](https://github.com/Kamino-Finance/klend/blob/c3258aaab68c1820fb0e34cab33d0d5e09ebf118/programs/klend/src/utils/prices/checks.rs)
- [Scope price and TWAP loading](https://github.com/Kamino-Finance/klend/blob/c3258aaab68c1820fb0e34cab33d0d5e09ebf118/programs/klend/src/utils/prices/scope.rs)


### Kamino LiteSVM fixture exporter correction

The first Kamino workflow successfully built the pinned KLend program, but the live-fixture export failed because its initial selection rule required a NOPAL-collateral obligation with no referrer. The exporter now accepts referrer-backed positions and derives each borrow reserve's referrer-token-state PDA using the KLend seed scheme, fetching existing PDA accounts and leaving absent padding accounts absent in LiteSVM. The referrer-aware exporter and TWAP regression are queued in [Kamino workflow run #50646553451](https://github.com/Amiru013/defi-lab/actions/runs/50646553451); no live-account refresh result is claimed yet. The first run did not include a deployed-program hash comparison; the corrected queued workflow now compares the locally built executable hash with the current mainnet program hash and refuses to simulate if they differ. This check is read-only and does not upload verification metadata or submit a transaction.


## 11. NOPAL / Plume Vaults — TWAP configuration and capital exposure (interim)

**Market:** Plume Vaults / Kamino Lend, Solana  
**Collateral reserve:** nOPAL (nusghtnbEsKDW9xKfj2sUwHRrkkot9k8khtsVncQHsH)  
**Market:** HMNm3ZrAvG4zKVv5zpMDA6DKduc612156RUsdAAZf4TC

### TWAP finding (configuration, not yet an exploit)

The pinned KLend source behavior remains: is_twap_enabled() is controlled by max_twap_divergence_bps > 0; with a zero threshold, configured TWAP divergence and age checks are bypassed and corresponding status flags are marked passed. NOPAL uses Scope price-chain entry 505 and TWAP-chain entry 506; the latter is PythLazerEMA derived from the same feed path, not an independent oracle. The spot price freshness check remains active.

### Capital sizing (do not conflate exposure with extractable funds)

- Earlier on-chain position scan: 39 active-debt NOPAL-collateral obligations; stored collateral value about **$15.755M** and stored debt about **$11.301M**. All 39 failed the conservative freshness/reconciliation gate in that scan, so these are stale stored-position totals, not validated current liquidation exposure.
- Public Plume Vaults market UI snapshot: market size about **$13.1M**, displayed liquidity about **$2.6M**.
- Public Plume Vaults lending UI snapshot: total deposits about **$12.7M**, displayed USDC liquidity about **$2.4M**, utilization about **80.87%**.
- Therefore, observed immediately available USDC cash is roughly **$2.4M–$2.6M** in those public UI snapshots. This is a conditional upper bound on immediate cash that could be borrowed from that pool, not a proven exploit amount. Actual borrowability is constrained by account LTV, borrow limits, reserve state, and the ability to influence an accepted oracle price.
- The $11.301M historical debt and $15.755M collateral totals must not be described as funds an attacker can steal. No permissionless oracle manipulation, bad debt creation, liquidation profit, or net attacker P&L has been demonstrated.

Public market snapshots:
- Plume Vaults borrow page: https://app.dev.plume.org/borrow/kamino
- Plume Vaults USDC lending page: https://app.dev.plume.org/lend/kamino

### LiteSVM campaign corrections

Runs #50653336594 and #50654193326 built the pinned KLend executable but failed during live-obligation refresh with ReserveStale (6009): a borrow reserve had price_status=0. The first exporter included only NOPAL's Scope account, while the selected obligation can reference other collateral/debt reserves with their own oracle accounts.

The exporter now discovers and fetches configured Scope, Switchboard price/TWAP, and Pyth accounts for every reserve referenced by the selected obligation; optional nu111... oracle sentinels are normalized in the LiteSVM test. The workflow now explicitly invokes the synthetic fresh-spot economic-health regression after the baseline and TWAP tests.

- Exporter update: commit 98c19f38dc5b168de7753d0c608e6a51e7832bad.
- Test sentinel normalization: commit 1f539cddee5f7aa00993aff7bebc7f1a04ed4b5f.
- Economic regression workflow step: commit 1ccfa984c7909fed3aa5aa6e35187a7166db4116.
- Run #19: https://github.com/Amiru013/defi-lab/actions/runs/50669570918
- Run #21: https://github.com/Amiru013/defi-lab/actions/runs/50669606885

These runs are not yet evidence of a passing economic test. No Mainnet transaction has been submitted.

## 12. Follow-up — Scope binary layout correction and Pyth Lazer verification review

### Test harness correction
The failed run [#50672237387](https://github.com/Amiru013/defi-lab/actions/runs/50672237387) exposed a test-harness bug, not a Kamino failure. Scope's pinned DatedPrice layout is:
- price.value: byte offset 0
- price.exp: byte offset 8
- last_updated_slot: byte offset 16
- unix_timestamp: byte offset 24

The stale-Spot counter-test had modified last_updated_slot at offset 16 instead of unix_timestamp at offset 24. The synthetic fresh-Spot regression also wrote the Clock timestamp into the slot field. Both writes were corrected in commit 0fa7308ef1d255250aeaafc04abcf19f8639a07c. This is confirmed against the pinned Scope DatedPrice structure in Scope commit 0c8f7925aad9f5cf30b6715f2bef0ece9235d87a.

- Corrected timestamp regression: [workflow #50677671663](https://github.com/Amiru013/defi-lab/actions/runs/50677671663), run 26; status was in progress at report update.
- Scope mapping export: commit ffc949cf21c1c2630bb4041d638bc48e0a4b2882.
- Mapping inspection workflow: [#50677945716](https://github.com/Amiru013/defi-lab/actions/runs/50677945716), run 27; queued behind run 26.

### Pyth Lazer signature-verification dependency
Zellic reported a historical critical signature-binding flaw in Pyth Lazer's Solana verify_message implementation. The issue depended on caller control over a message offset that could make the verifier inspect different bytes from those referenced by the Ed25519 precompile. Pyth fixed this in [PR #2250](https://github.com/pyth-network/pyth-crosschain/pull/2250), removing the caller-supplied message_offset and requiring the verifier's message bytes to match the instruction data selected by the signature offsets.

Current Scope source constructs the fixed VerifyMessage instruction without a message-offset argument, and the current published pyth-lazer-solana-contract crate is version 0.11.0. This supports that the source integration uses the patched API. The deployed Pyth verifier binary has not yet been independently hash-compared with a reproducible build in this campaign, so this is not recorded as a separately verified on-chain binary attestation. The old finding is not treated as an exploitable Kamino issue absent evidence of an unpatched deployed verifier or attacker-controlled offset path.

### Scope OracleMappings inspection
The fixture exporter now derives the OracleMappings account from the Scope OraclePrices account and exports the live mapping. It records NOPAL Pyth Lazer entry 505's feed ID, exponent, bid/ask spread factor, EMA settings, confidence factor, reference-price index and tolerance. This is needed to determine whether Scope itself applies a second reference-price guard before accepting a new Pyth Lazer price. Results remain pending in workflow #50677945716.

### Current interpretation
- The zero TWAP divergence threshold remains a confirmed Kamino-side defense-in-depth/configuration weakness: TWAP divergence and age flags are marked passed without checking the configured TWAP.
- A fresh Spot price still has a separate 180-second age check; the corrected counter-test must pass before this is called regression-tested.
- The local 70% Spot scenario is synthetic and cannot establish that an external attacker can publish that value through Pyth Lazer.
- No permissionless oracle write, arbitrary price injection, positive attacker P&L, or confirmed theft has been demonstrated.

## 13. Follow-up — Live Scope reference-price guard materially narrows the NOPAL scenario

### Evidence from successful run 27
Workflow [#50677945716](https://github.com/Amiru013/defi-lab/actions/runs/50677945716) completed successfully. Its exported live Scope state establishes:
- NOPAL Pyth Lazer entry 505 uses feed ID 3273, exponent 8, EMA enabled, EMA confidence factor 100, price confidence factor 100.
- Entry 505 has reference entry 252 with a 500 bps (5%) tolerance.
- Entry 252's live OracleMappings type is 23 (FixedPrice). Its generic configuration encodes 1,100,000,000,000 at exponent 12, i.e. $1.10. The live Scope OraclePrices value for entry 252 also equals $1.10.
- At the same account-batch snapshot, entry 252's timestamp was 58 seconds old. NOPAL Spot entry 505 was $1.126694, about 242 bps above the $1.10 reference and therefore within the 500 bps guard.
- The allowed reference interval is $1.045 to $1.155. A synthetic -30% Spot value from $1.126694 is about $0.7886858, around 2,830 bps below the reference and therefore outside the guard.

### Why the local -30% KLend test is not a permissionless exploit
Scope's Pyth Lazer refresh handler calls update_price (including feed ID and confidence checks), then checks the configured reference price before writing the new price into OraclePrices. For a single-token refresh, a failed reference check reverts the instruction when TWAP is not enabled; for a multi-token refresh, that entry is skipped. Either way, an out-of-band -30% price does not become the accepted Scope Spot price through the ordinary Pyth Lazer refresh path.

The mapping update handler requires an admin signer and validates the configuration with has_one = admin. The fixed reference entry and 500 bps tolerance therefore cannot be changed by an ordinary external user through that instruction.

Consequently, the LiteSVM -30% scenario remains a valid KLend sensitivity test only: it shows how an already-written Spot value would affect obligation health, not that an external attacker can publish that value through the real Scope/Pyth Lazer path. The earlier conclusion that no permissionless arbitrary price write or positive attacker P&L has been demonstrated is strengthened.

### Remaining question
The 5% fixed-reference band is still a configuration boundary and the zero-threshold TWAP setting still removes an independent TWAP divergence/age gate. A smaller in-band deviation could pass the reference check, but no external actor's ability to force Pyth Lazer to sign or publish such a deviation has been demonstrated. Further work should focus on feed publisher controls, Pyth Lazer signer authorization, source freshness/confidence checks, and whether the 1.10 reference is intentionally calibrated to NOPAL's economic value.


## 14. Follow-up — Live Pyth Lazer trusted signer registry and final Kamino LiteSVM result

### Successful workflow evidence
The latest Kamino workflow [#50680461800](https://github.com/Amiru013/defi-lab/actions/runs/50680461800) completed successfully on branch `research/round6-deep-exploitability`, commit `cddccc9091c6d185ec3f62dc5ead62f7c013c378`. Its job completed all stages:
- Built KLend from the pinned source.
- Compared the local executable hash with the deployed Mainnet KLend program hash and continued only on equality.
- Exported live NOPAL reserve, Scope, and obligation accounts.
- Ran live-obligation refresh and the TWAP / Spot regressions.
- Ran the complete upstream LiteSVM integration suite: 39 passed, 0 failed.
- Uploaded artifact `round6-kamino-live-obligation-fixture` (artifact ID 17388564769).

Run #50680398230 also completed successfully with the same core test stages. Run #50680106084 completed successfully as well.

### Live Pyth Lazer Storage account
The Run 33 fixture exported the Pyth Lazer Storage PDA `3rdJbqfnagQ4yx9HXJViD4zc4xpiSqmFsKpPuSCQVyQL` for program `pytd2yyk641x7ak7mkaasSJVXh6YYZnC7wTmtgAyxPt`. The exporter validates the account owner against the Pyth Lazer program ID and parses the pinned Anchor Storage layout (top_authority, treasury, fee, signer count, five signer slots).

Snapshot values:
- top_authority: `6oXTdojyfDS8m5VtTaYB9xRCxpKGSvKJFndLUPV3V3wT`
- treasury: `Gx4MBPb1vqZLJajZmsKLg8fGw9ErhoKsR8LeKcCKFyak`
- single update fee: 1 lamport
- trusted signer count: 1
- trusted signer: `9gKEEcFzSd1PDYBKWAKZi4Sq4ZCUaVX5oTr8kEjdwsfR`
- signer expiry: Unix 2052483257 (2035-01-15 14:14:17 UTC), so the signer was not expired at the captured December 2026 snapshot.

This confirms that the live Pyth Lazer registry had one non-expired trusted signer at the snapshot. It does not identify the operator's off-chain key custody, prove that the signer is uncompromised, or independently attest the deployed Pyth Lazer verifier binary against a reproducible build. The registry's top authority is a privileged control; no permissionless registry update path was found in the reviewed source.

### Final NOPAL interpretation
The evidence chain now supports the following:
1. Kamino's zero-TWAP threshold bypass is real and regression-tested.
2. Spot freshness remains independently enforced; the stale-Spot counter-test passed.
3. A synthetic -30% accepted Spot value would make the selected live obligation liquidatable in the local simulation.
4. The real Scope Pyth Lazer refresh path has a fixed $1.10 reference price with a 500 bps tolerance. The live Spot was $1.126694 (242 bps above reference), while the synthetic -30% value was 2,830 bps below reference and outside the allowed band.
5. The live Pyth Lazer Storage registry had one active, non-expired trusted signer at the fixture snapshot.
6. No permissionless way to alter the fixed reference mapping, write arbitrary Scope prices, replace trusted signers, or obtain positive attacker P&L was demonstrated.

**Verdict:** confirmed oracle-validation configuration weakness / reduced defense-in-depth, but **no confirmed permissionless economic exploit** in the tested NOPAL path. The most material residual dependency is the integrity and operational security of the trusted Pyth Lazer signer and publisher path, plus the independent deployed-binary attestation of the Pyth Lazer verifier. The test campaign used read-only Mainnet RPC snapshots and local LiteSVM only; no Mainnet transaction was sent.


## 15. Follow-up — Pyth Lazer publisher controls and in-band reference-floor sensitivity

### Scope v0.46 source review (source-level, not yet deployed-binary attestation)
Reviewed the official Kamino Scope release tag `release/v0.46.0` (published 2026-12-20), especially:
- `programs/scope/src/handlers/handler_refresh_pyth_lazer_price.rs`
- `programs/scope/src/oracles/pyth_lazer.rs`
- `programs/scope/src/utils/price_impl.rs`
- `programs/scope/src/states/oracle_mappings.rs`

The deployed Scope program ID in this release is `HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ`, matching the owner of the exported live OraclePrices account. This is an identity/owner match only; the deployed Scope executable has not yet been reproducibly built and hash-compared with v0.46.0.

For NOPAL Pyth Lazer mapping entry 505, the exported configuration is:
- feed ID 3273, exponent 8;
- `bid_ask_spread_factor=0`: the optional bid/ask spread validation is disabled;
- `price_confidence_factor=100`: the native Lazer confidence check is enabled; Scope's check rejects when price is not greater than confidence multiplied by 100 (roughly a 1% maximum confidence interval);
- EMA is enabled with EMA confidence factor 100;
- fixed reference $1.10 with 500 bps tolerance;
- `twap_enabled_bitmask=0` for the Pyth Lazer source entry.

The official v0.46 handler verifies the Pyth Lazer message through the Pyth program before parsing the payload. The parser checks the configured feed ID, exponent, nonnegative price, confidence (when configured), and feed update timestamp. The accepted timestamp is capped by both the signed feed/payload timestamps and current on-chain Clock time. The Pyth Lazer trusted-signer registry update instruction requires the configured `top_authority` signer (`has_one = top_authority`); ordinary transaction signers cannot add, replace, extend, or remove a trusted publisher.

The reference check has an important transaction-shape nuance in v0.46:
- For a one-token refresh, a reference-price failure reverts the instruction when the mapping has no Scope TWAP enabled (the live NOPAL source entry has bitmask 0).
- For a multi-token refresh, a failed reference check skips that price entry and leaves its previous Spot value unchanged; the transaction can still succeed.
- The Scope TWAP sample is updated before the reference check only when the mapping's TWAP bitmask enables it. NOPAL's Pyth Lazer mapping bitmask is zero, so that exception does not provide a write path around the fixed reference for this entry.

Thus the $1.045-$1.155 reference band remains a hard acceptance boundary for the live configuration as observed, subject to confirming the deployed Scope binary version.

### In-band lower-bound sensitivity test added
Added `test_synthetic_spot_at_reference_guard_floor_changes_live_nopal_health` to `round6-kamino-tests/test_live_nopal_obligation.rs`. It sets only the local LiteSVM Scope Spot entry to $1.045 (exactly 95% of the $1.10 fixed reference), keeps the Spot timestamp fresh, refreshes the actual pinned KLend executable, and revalues the selected live NOPAL obligation. This is a sensitivity test at the mathematical guard boundary; it does not forge a Pyth signature or claim that a publisher actually issued that value.

- Test commit: `acc3fd87fa9449080e015878bf562b333a550e4f`
- Workflow update: `157991b504a422a8064180d4af607f995429905c`
- Run #34: https://github.com/Amiru013/defi-lab/actions/runs/50683431200
- Run #35: https://github.com/Amiru013/defi-lab/actions/runs/50683439511

At report update, Run #34 was still building/installing `solana-verify`, and Run #35 was queued behind it. The in-band economic outcome is pending; no liquidation or profit claim is made from the test until its CI result is available.

### Updated residual-risk assessment
The remaining meaningful permissionless hypothesis is not arbitrary price writing. It is whether a trusted Pyth Lazer publisher could legitimately sign a price inside the fixed reference band but materially different from economic fair value, with a confidence interval that still passes the configured check. The current on-chain signer registry proves only which key is authorized and its expiry; it does not prove off-chain key custody, market-data integrity, or that a publisher's signed value is economically correct.

The reference floor is $1.045, which is approximately 7.25% below the observed $1.126694 Spot. That is the maximum downward move from the observed Spot to the lower edge of the fixed reference band, not a 5% move from the live Spot. The new LiteSVM test measures the selected obligation's response to that boundary, while the actual ability to publish such a value remains unproven.

**Current verdict remains:** confirmed reduced defense-in-depth (zero TWAP divergence threshold and disabled bid/ask spread check), authenticated Pyth Lazer update path, fixed reference guard, and confidence/timestamp checks. No confirmed permissionless price manipulation or positive attacker P&L.


## 16. CI update — NOPAL boundary test passed; Scope v0.46 binary mismatch

### Kamino run #37
The latest Kamino workflow [#50683678087](https://github.com/Amiru013/defi-lab/actions/runs/50683678087) completed successfully on branch `research/round6-deep-exploitability`, commit `5ef24af685efc8347d3d3b7c4ea9c90c4515347c`.

- Pinned KLend build and deployed Mainnet program-hash comparison passed.
- Live NOPAL reserve, Scope, and obligation fixture export passed.
- Live obligation refresh in LiteSVM passed.
- Zero-threshold TWAP bypass regression passed.
- Reference-band floor economic sensitivity regression at $1.045 passed.
- Synthetic fresh Spot movement regression passed.
- Complete upstream LiteSVM integration suite: **40 passed, 0 failed**.
- Fixture artifact ID: `17389084664`.

The $1.045 test confirms only the local economic sensitivity of the selected obligation at the observed fixed-reference lower boundary. It does not demonstrate that an external actor can cause Pyth Lazer to sign or publish that price.

### Scope v0.46 reproducible-build result
Two Scope v0.46 verification runs (#1 and #2) failed at the deployed-binary comparison stage, not during compilation. Run #1 [#50683617793](https://github.com/Amiru013/defi-lab/actions/runs/50683617793) completed the build and reported:

- Local v0.46 executable hash: `6a126c34f7c87854fa8bff56ad8d25dda07e99c4eddcb1409a120e822f9b849e`
- Deployed Mainnet Scope executable hash: `70546ed500d32b7f0e0b21c34fd94bf679cdd785250fbbc747c8c358235d1fe4`

These hashes do not match. This means the reviewed v0.46 source has **not** been attested as the exact deployed Scope binary. Possible explanations include a different deployed release or build/dependency configuration; neither has yet been established. Source-level conclusions about Scope's reference guard and Pyth Lazer verification therefore remain provisional for the deployed program until the correct source/build recipe is identified and compared.

### Updated verdict
The Kamino-side behavior is reproducibly tested against a KLend executable whose hash matches the deployed program. The zero-TWAP validation bypass and the economic sensitivity to an in-band price movement are confirmed. However, the external publisher path is not yet fully closed: deployed Scope binary identity is unresolved, and no permissionless attacker path to obtain an accepted Pyth Lazer update or positive attacker P&L has been demonstrated.

No Mainnet transaction was sent. All mutation and economic tests ran in isolated LiteSVM.


## 17. Final deployed Scope binary attestation — v0.45.0 MATCH

The deployed Scope binary mismatch from the v0.46.0 attempt is now resolved. The mismatch was caused by testing the wrong release candidate: the live Mainnet program corresponds to official Scope release v0.45.0, not v0.46.0.

### Reproducible verification
Workflow [#50686251633](https://github.com/Amiru013/defi-lab/actions/runs/50686251633) completed successfully on branch `research/round6-deep-exploitability`, commit `7d24a6204e67691075aca9d8d79313406a084553`.

The workflow reproduced the official `release/v0.45.0` build using the upstream-pinned `solana-verify 0.5.2` and the release's own build configuration (Solana v1.16.27):

- Official Scope source release: `release/v0.45.0`
- Local executable hash: `70546ed500d32b7f0e0b21c34fd94bf679cdd785250fbbc747c8c358235d1fe4`
- Deployed Mainnet executable hash: `70546ed500d32b7f0e0b21c34fd94bf679cdd785250fbbc747c8c358235d1fe4`
- Result: **EXACT MATCH**

This confirms the reviewed Scope v0.45.0 source is the exact deployed Scope executable for program `HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ` at verification time. The prior v0.46.0 mismatch is therefore not evidence of an unknown deployed binary; v0.46.0 was simply not the live release candidate.

### Consequence for the NOPAL oracle assessment
The source-level review of the Pyth Lazer update handler, fixed-reference check, confidence validation, timestamp validation, and TWAP update ordering can now be treated as applicable to the deployed Scope binary, rather than provisional. In particular:
- Pyth Lazer messages are authenticated through the configured Pyth program and trusted signer registry.
- NOPAL's configured fixed-reference price and 500 bps tolerance are enforced on the deployed version.
- The NOPAL Pyth Lazer entry has bid/ask spread validation disabled (factor 0), but native confidence validation enabled (factor 100).
- The reference check is applied before the new Spot value is written. For this NOPAL entry, Scope TWAP bitmask is zero, so the TWAP-before-reference exception does not create an alternate price-write path.

Combined with the successful Kamino run #37 (40/40 LiteSVM tests, including the live obligation refresh, zero-TWAP bypass, stale-Spot counter-test, and $1.045 reference-floor sensitivity test), the end-to-end conclusion is now stronger: both KLend and Scope source builds have been matched to their deployed Mainnet binaries. The zero-TWAP defense-in-depth weakness and the obligation's sensitivity to an in-band price change are confirmed against deployed program versions.

**Final verdict for this NOPAL path:** confirmed reduced oracle defense-in-depth and measurable economic sensitivity; no demonstrated permissionless method for an external attacker to produce an accepted malicious Pyth Lazer price, and no positive attacker P&L. Publisher key custody and correctness of the signed market data remain operational trust assumptions outside what an on-chain binary match can prove. All tests remained read-only against Mainnet and state-mutating only in isolated LiteSVM; no Mainnet transaction was sent.
