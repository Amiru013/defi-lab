# Round 3 — Live Oracle Validation and Cross-Protocol Snapshot

**Research date:** 2026-12-20  
**Repository:** https://github.com/Amiru013/defi-lab  
**Method:** read-only public RPC/API inspection and GitHub Actions automation. No public-network transactions, borrows, liquidations, or state-changing calls were submitted.

## Executive summary

The latest completed cross-network run is **run103 (success)**; it reproduced the run102 findings and confirmed that Routescan does not support Base/Arbitrum in this API. **Run106 is now running** with BaseScan/Arbiscan metadata lookup and optional API-key secrets. The latest evidence now covers Morpho, Aave, Compound V3 and Kamino, with outputs persisted to the connected repository.

1. **Aave SVR rollback coverage:** the all-asset sweep found 51 SVR-related reserve keys across Ethereum Core, Base and Arbitrum. Guardian rollback simulations succeeded for 29 and reverted for 22: 14 Ethereum ACL failures after governance revoked the steward role, four missing cached standard sources, and four source/config mismatches. The active no-cache collateral case is cirBTC, about $5.79M supplied with 73% max LTV. The separate DualAggregator primary/secondary mechanism has a 3,600-second window in four decoded Ethereum instances; the remaining six are being rechecked.
2. **Kamino NOPAL / Plume:** the configured Pyth EMA/TWAP chain exists, but `max_twap_divergence_bps=0` disables the TWAP divergence guard. NOPAL supply was about $14.92M. All 39 stored active-debt obligations were stale, so the 19-position / ~$226K lower-bound sensitivity is explicitly a stale-snapshot scenario, not a current liquidation forecast.
3. **Morpho Base USDe/USDC:** the market has about $214.09M debt, 91.5% LLTV and 88.06% utilization. Its fixed 1.0 primary and USDe/USD backup omit the USDC/USD denominator. The current primary/backup deviation is only 0.0025941% against a 0.5% threshold; no active challenge or exploit was observed. This is a structural USDC-peg assumption, not a demonstrated spot-manipulation path.
4. **Feed configuration registry:** 87 unique feed records were reconciled from 88 per-protocol unique entries. Exact Chainlink directory matching resolved 52 proxies; 55 records have both heartbeat and deviation parameters. Twelve Aave SVR variants were identified, but only three have independently sourced parameters.
5. **Broader scan:** 9/9 Aave Pool deployments and reserve lists were verified across six EVM networks; 20/20 Compound V3 Comet roots across five EVM networks were verified. Aave CAPO formula reconstruction matched 39/39 rows with complete inputs. No profitable exploit, attacker-controlled price path, or realized protocol loss has been established.

All work described here used read-only RPC/API inspection, local/offline calculations and `eth_call` simulations. No public-network transactions, borrows, liquidations or state-changing calls were submitted.

## Current automation status

- Latest completed cross-network workflow: [run103](https://github.com/Amiru013/defi-lab/actions/runs/50612388399), conclusion **success**.
- Previous completed cross-network workflow: [run102](https://github.com/Amiru013/defi-lab/actions/runs/50610861624), conclusion **success**.
- Corrected explorer lookup workflow: [run106](https://github.com/Amiru013/defi-lab/actions/runs/50613096681), conclusion **success**; BaseScan/Arbiscan still returned access errors without configured API keys.
- Combined explorer-fallback, Aave rollback CSV and Morpho collateral-history workflow: [run111](https://github.com/Amiru013/defi-lab/actions/runs/50614290319), status **in progress**.
- Morpho collateral-history index-lag and verified-denominator refinement: [run113](https://github.com/Amiru013/defi-lab/actions/runs/50614865645), status **pending**.
- The report, scripts, CSV/JSON evidence and workflow definitions are committed in [Amiru013/defi-lab](https://github.com/Amiru013/defi-lab).
- Run106 uses Routescan for Ethereum and BaseScan/Arbiscan for Base/Arbitrum, with optional GitHub API-key secrets; Routescan's documented supported-chain list does not include Base or Arbitrum. Run111 adds a CSV export with reserve-level supply, borrow, LTV and frozen-state metrics, a Blockscout fallback for Base/Arbitrum constructor metadata if their chain explorers require API keys, and a public Morpho market-history collateral cross-check. Run113 additionally records the Morpho API's `last_indexed_block` and lag versus the RPC snapshot, exposes collateral totals in the CSV summary, and updates the on-chain denominator assessment. Runs110 and112 were superseded and cancelled before execution.

## 1. Historical workflow baseline (run85)

### Cross-network discovery (historical baseline)

- Workflow run: https://github.com/Amiru013/defi-lab/actions/runs/50593430035
- Run number: 85
- Conclusion: success
- All listed steps completed, including Morpho discovery, Morpho sUSDS inspection, Base USDe/USDC MetaOracle inspection, Aave discovery and oracle tracing, Compound V3 scan, Kamino enrichment, and evidence persistence.
- Artifact: `defi-intelligence-discovery`
- Artifact size: 49,209,697 bytes
- SHA-256: `2f5f9554c320d27e3f56fc6d6e68cd65c7aa35be5508ec9a5c5f58942c009f44`

### Compound V3 scan

- Workflow run: https://github.com/Amiru013/defi-lab/actions/runs/50593430032
- Run number: 8
- Conclusion: success
- Job `scan`: success; compile, read-only scan, and evidence upload all completed.
- Artifact: `compound-v3-readonly`
- Artifact size: 2,054,016 bytes
- SHA-256: `430206d979a749f1bbff67d0a0d51b734f99ecbb9c2e9dacf449945a95887339`

## 2. Morpho Blue — sUSDS / USDT

**Market ID:** `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`  
**Chain:** Ethereum  
**Snapshot:** block 26,669,923; 2026-12-20 06:53:59 UTC  
**Oracle:** `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`  
**Base Vault / sUSDS:** `0xa3931d71877c0e7a3148cb7eb4463524fec27fbd`

### Current market state

- LLTV: 96.5%
- Total supply: 29,392,079.797159 USDT
- Total borrow: 22,934,775.422769 USDT
- Available cash: 6,457,304.374390 USDT
- Utilization: 78.03046%
- Fee: 0

These values supersede the earlier snapshot values in the prior report; they are time-specific observations, not current live values beyond the captured block.

### Oracle reconstruction

- The market parameters' oracle address matches the expected oracle.
- The on-chain oracle price was reconstructed exactly from the sampled Vault conversion and feed answers.
- Base feed: USDS/USD, answer 99,995,777 (8 decimals), observed age 56,508 seconds.
- Quote feed: USDT/USD via a CappedOracleFeed wrapper, answer 99,929,757 (8 decimals), observed age 56,820 seconds.
- Both underlying feeds report a published heartbeat of 86,400 seconds; both were within that published heartbeat at the snapshot.
- The quote wrapper's cap was not binding; its returned answer matched the expected capped answer.
- The base Vault's `convertToAssets(1e18)` sample was 1.120398613326118478.
- The Vault reported `chi` = 1.120397086892619118766220776 and `ssr` corresponding to approximately 3.8% annualized.

### Source-level conclusions

The inspected MorphoChainlinkOracleV2 / Chainlink library path does not check `updatedAt` or `answeredInRound`; it does reject negative answers. This is a source-level validation gap, not proof that stale prices were accepted in the observed snapshot. The feed observations were within the published 24-hour heartbeat at the captured block.

The inspected sUSDS conversion path uses `chi` / `ssr` accounting and does not use the raw underlying balance to determine the share conversion. Therefore, a direct underlying-token donation is not expected to move `convertToAssets` under the reviewed source logic. The earlier donation-based manipulation hypothesis should be marked **not supported / ruled out for the direct-balance mechanism**, not left as an active exploit claim.

### Updated verdict

**Confirmed:** exact oracle-price reconstruction; active nonzero Vault; correct implementation match; feed answers positive and rounds complete; both observed inputs within published heartbeat; direct donation does not drive the reviewed share conversion.

**Still open:** independent review of governance/upgrade authority, exact feed heartbeat provenance and configuration history, oracle-source code/version provenance, and attacker reachability for any stale-input scenario.

**Not confirmed:** stale-price acceptance beyond feed-specific heartbeat, price manipulation, profitable borrowing, liquidation profit, or bad debt caused by this path.

## 3. Compound V3 — five-network snapshot

The corrected read-only scan discovered and verified 20 Comet roots across Ethereum, Arbitrum, Base, Optimism and Polygon. Every market had deployed code, nonzero supply, nonzero borrow and positive reserves.

### Aggregate snapshot (recomputed from `compound_v3_markets.csv`)

| Metric | Value |
|---|---:|
| Verified markets | 20 |
| Collateral asset rows | 145 |
| Configured oracle-source rows | 165 |
| Unique configured price feeds | 109 |
| Dependency rows | 113 |
| Unique underlying dependencies | 60 |
| Underlying feed rows | 67 |
| Unique underlying feeds | 46 |
| Supply | ~$494.55M |
| Borrow | ~$332.87M |
| Reserves | ~$17.67M |
| Derived base-token cash | ~$179.34M |

Derived cash is calculated as supply minus borrow plus reserves; it is not a separately fetched ERC-20 balance.

### Largest debt markets

- Ethereum USDC: ~$210.08M borrow; ~$311.12M supply; ~67.53% utilization.
- Ethereum USDT: ~$101.95M borrow; ~$148.84M supply; ~68.49% utilization.
- Arbitrum USDC: ~$7.86M borrow; ~$14.46M supply; ~54.41% utilization.
- Arbitrum USDT: ~$6.34M borrow; ~$9.93M supply; ~63.81% utilization.
- Base USDC: ~$3.64M borrow; ~$4.51M supply; ~80.70% utilization.

### Oracle observations

- 165 configured oracle rows returned round data.
- No non-positive answers or incomplete rounds were recorded.
- 35 top-level oracle rows exceeded a one-hour screening threshold.
- 34 of 67 underlying-feed rows exceeded one hour.
- No underlying feed in the recorded CSV exceeded 24 hours; maximum observed underlying age was 67,013 seconds.
- One hour is not a universal heartbeat. Do not label these rows stale without checking the feed-specific heartbeat and deviation policy.

The reviewed Comet `getPrice(address)` path reads `latestRoundData()`, rejects non-positive answers, but does not check `updatedAt`, `answeredInRound`, or a maximum age. Composite price feeds may forward metadata from only one leg. For example, the generic MultiplicativePriceFeed forwards leg B metadata while calculating the price from both legs. This is a metadata-asymmetry risk requiring per-instance validation, not proof of stale-price exploitation.

### Required follow-up

1. Resolve the heartbeat and deviation configuration for each unique underlying feed.
2. Confirm which leg is returned as metadata by each composite adapter and that it is the shortest-heartbeat leg where required.
3. Reconcile market collateral factors, supply caps and liquidation factors with feed dependencies.
4. Prioritize Ethereum USDC and USDT, then Base USDC and Arbitrum USDC/USDT.
5. Keep all scenario modeling on a local fork and quantify account-level consequences before making any exploitability claim.

## 4. Aave V3 — six-network oracle trace

### Deployment verification

- 9/9 Pool deployments verified.
- 9/9 on-chain reserve lists matched the AaveKit snapshot.
- 0 deployment mismatches.
- 0 RPC verification failures.
- Networks: Ethereum (4 markets), Arbitrum, Base, Optimism, BNB and Polygon.

### Oracle trace

- 174 reserve/source rows.
- 148 unique source addresses.
- 143 unique sources returned latest answers.
- 169 reserve rows had latest answers matching the AaveOracle price.
- 51 rows exposed Chainlink-compatible round data.
- 41 unique underlying feed addresses; 48 underlying-feed rows.
- 123 reserve rows did not expose `latestRoundData()`; these include custom/adaptor sources and must not be interpreted as missing price sources.
- No fallback oracle was configured in the inspected markets.
- The inspected sentinel addresses were zero.
- No source exposed the generic max-price-deviation getter queried by this scanner.

### Freshness observations

Among the 51 rows with round data, 11 exceeded one hour; none exceeded 24 hours. Maximum observed age was 71,748 seconds. These are screening observations only. Custom price adapters and fixed-price sources require adapter-specific analysis.

### CAPO reconstruction

- 39 reserve/source rows exposed ratio-provider data.
- 13 rows had all inputs required for independent maximum-ratio reconstruction.
- All 13 reconstructed cap states matched the on-chain `isCapped` value.
- No mismatch was observed in the reconstructed subset.
- The remaining 26 ratio-provider rows lacked sufficient getter data for the same independent formula check.

The 13 rows initially reconstructed by the tracer matched the on-chain `isCapped` state. A subsequent independent recomputation from the committed raw CSV used `max_ratio_growth_per_second` directly for all 39 ratio-provider rows, with `max_ratio_allowed = snapshot_ratio + growth_per_second * max(0, block_timestamp - snapshot_timestamp)`. The reconstructed predicate `(current_ratio > max_ratio_allowed)` matched the recorded on-chain `is_capped` value in **39/39 rows**, with zero mismatches. The 13 rows exposing both getters also had `max_ratio_growth_per_second_scaled // 1,000,000 == max_ratio_growth_per_second` in every case. This validates the arithmetic against the captured snapshot; it is not a proof that every CAPO implementation or future state is safe.

The scanner fallback was committed in `d1dc22a8bf44f8d392709ee1dce4f82a13205beb`. The GitHub Actions workflow triggered by that push (run 86, ID `50603922642`) was still in progress at the time of this update. The 39/39 result above is an independent recomputation from the existing snapshot, not a claim that the new workflow has completed.

## 5. Solana — Kamino / Scope oracle validation

The latest workflow also completed a substantial read-only Kamino enrichment and Scope oracle trace.

### Market and account coverage

- 53 Kamino markets enriched.
- 306 reserve-stat rows.
- 307 reserve accounts checked; all 307 owner checks matched.
- 367 price-oracle chain rows and 339 TWAP-oracle chain rows.
- 113 collateral-pair sample rows and 72 multiply-pair sample rows.
- Scope/Pyth/Chainlink oracle graphs include CappedFloored, MostRecentOf, PythLazer, PythLazerEMA, FixedPrice, ScopeTwap1h, SplStake, MsolStake, JitoRestaking, DiscountToMaturity and other adapter types.

The SOL/BTC market snapshot in this run reported approximately $564.24M supply, $246.39M borrow, $317.89M raw liquidity and $17.81M cap-aware borrowable liquidity. These values are tied to the latest enrichment snapshot and differ from the 19 December report.

### Scope oracle trace (latest cross-network run 103)

- 307 reserves had Scope configuration.
- 306 prices and 306 mappings were independently verified.
- 3 unique Scope price-feed accounts and 2 mapping accounts.
- 84 unique mapping identifiers.
- 1,953 entry-detail rows and 706 entry-tree rows.
- 168 CappedFloored entries and 233 MostRecentOf entries.
- 23 reserve stale flags.
- 19 reserve age-check failures.
- 44 reserves had price usage blocked in the cached Scope status; the run's cached-vs-live mismatch count was 43.
- Across all 306 traced reserves, the live refresh model marked 292 as passing Borrow checks and 295 as passing Liquidation checks; the cached status checks passed for 251 Borrow and 254 Liquidation rows.
- Eight reserves had a configured TWAP chain but a zero divergence threshold, so the TWAP validation branch was disabled.

The current per-reserve breakdown is persisted in `artifacts/solana/kamino_scope_cached_live_mismatches_2026-12-20.json`. The 43 mismatches all had stored `price_status=0`; seven had the reserve stale flag set. All 43 pass both the live Borrow and Liquidation model checks. The separate cached price-usage-blocked count is 44. This is a cached-vs-live refresh-state discrepancy, not proof that an on-chain refresh transaction would succeed or that an attacker can control any price source. Snapshot counts have varied across successive runs (42 in run88, 44 in run96, 39 in run98, 40 in run100, 42 in run102, 43 in run103); run103 is the latest committed snapshot.

The trace includes one decode failure for a feed account with a discriminator/size mismatch. This single failure is retained as a data-quality exception and does not invalidate the 306 independently verified reserve traces.

### Stablecoin floor and obligation model

The SOL/BTC market obligation snapshot in run102 returned 101,633 accounts; all decoded, with no owner mismatch. 48,609 had active debt. Of these, 9,123 stored obligations had eligible floor collateral and 33,970 active-debt accounts had the stale flag clear, but only 8 were within the conservative 5,000-slot freshness gate; none of those 8 had eligible floor collateral. There were 5,433 stored liquidatable obligations, but none passed the freshness gate. The 8 recent active-debt positions reconciled with near-zero error; the maximum across all positions was close to 100% because stale accounts can no longer be reliably repriced from the current reserve snapshot.

The depeg scenario output has no reconciled, fresh active-debt positions with eligible floor collateral. The small set of 8 recent active-debt positions is not a valid stablecoin-floor exposure cohort, and no modeled deficit was found in the valid rows. This must not be generalized to the market or treated as a realizable bad-debt estimate. Current health requires reserve refresh/repricing, cumulative borrow-rate accrual and applicable collateral exchange rates.

### Updated Solana verdict

**Confirmed:** the Scope dependency graphs and on-chain account ownership are largely verified; the sampled reserve graphs contain configured CappedFloored floors and MostRecentOf source composites; the latest run103 snapshot has 43 cached-vs-live status mismatches, all of which pass the live refresh model's Borrow and Liquidation checks.

**Not confirmed:** an attacker-controlled price path, an exploitable oracle bypass, a persistent depeg, a liquidation bypass, or realizable bad debt.

**Next validation:** retain the latest 42-mismatch set as refresh-state evidence, expand obligation freshness and exact reserve repricing, and prioritize the NOPAL reserve where a configured TWAP chain is disabled by a zero divergence threshold.

## 6. Morpho discovery coverage

The latest paginated Morpho Blue discovery retrieved 7,463 market configuration records:

| Network | Markets found |
|---|---:|
| Ethereum | 1,946 |
| Arbitrum | 276 |
| Base | 4,524 |
| Optimism | 18 |
| Polygon | 699 |
| BNB Chain | 0 |
| **Total** | **7,463** |

Dynamic state/liquidity enrichment was bounded to 75 deterministic sample markets (15 on each of the five networks with returned markets). Do not interpret unqueried liquidity as zero or the sample as a complete dynamic-state scan. The Morpho API coverage used here does not include Solana and does not return BNB markets for the queried chain filter.

## 7. Feed configuration registry — seed and automation

A unified feed inventory seed is now committed at `artifacts/oracles/feed_configuration_registry_seed_2026-12-20.json`.

- Compound V3: 46 unique underlying feed addresses across 67 observed dependency rows.
- Aave V3: 42 unique source-contract addresses among 51 rows exposing Chainlink-compatible `latestRoundData()`; this is a source-contract count and is not interchangeable with the earlier 41 underlying-feed count.
- Each entry preserves chain ID, address, bytecode presence/size/hash, decimals, description, aggregator address when available, answer/round metadata, observed age, block, and parent market references.
- Heartbeat and deviation are intentionally left unresolved in the seed. Observed feed age is not a substitute for the configured heartbeat or deviation threshold.

Automation was added in `scripts/enrich_chainlink_feed_registry.py`. It downloads the network-specific machine-readable feed directory, performs **exact proxy-address matches only**, and writes enriched JSON/CSV outputs. Adapter addresses and unmatched feeds remain unresolved rather than inheriting parameters from an underlying feed. The source is recorded as a Chainlink reference-directory mirror; official Chainlink documentation explains that heartbeat/deviation are feed-specific, network-specific, and available through the Data Feeds directory / contract-address tables:
- https://docs.chain.link/docs/reference-contracts
- https://docs.chain.link/data-feeds/overview
- https://docs.chain.link/data-feeds/historical-data

The cross-network workflow was updated to run this enrichment and upload `artifacts/oracles/`. A dedicated workflow was also added at `.github/workflows/oracle-feed-registry.yml` to run the registry independently and persist its JSON/CSV outputs. At the time of this report, cross-network run 87 (ID `50604266219`) and dedicated registry run 1 (ID `50604310177`) are queued behind currently active GitHub Actions work. Therefore, the feed-specific parameters have **not yet been fetched or verified**; the seed is the committed result so far.

The latest 40-reserve Kamino discrepancy breakdown is available at `artifacts/solana/kamino_scope_cached_live_mismatches_2026-12-20.json`; the same run generated `artifacts/solana/kamino_scope_twap_validation_disabled_with_configured_chain.json`.

## 8. Corrections and data-quality notes

- Compound network labels and recursive dependency reads were corrected in commit https://github.com/Amiru013/defi-lab/commit/17876b332448745f33a981697fc49bffe8061ff3. Recursive dependency reads are now pinned to the market's captured block.
- The corrected Compound workflow completed successfully. Use its artifact and the current CSV outputs for future comparisons.
- Compound aggregate values in this note are recomputed from the current committed market CSV, and therefore differ slightly from the earlier preliminary report.
- The Morpho sUSDS snapshot has advanced from the earlier Phase-39 values; do not combine values from different blocks into one snapshot.
- Aave's 123 rows without `latestRoundData()` are not automatically failures; custom adapters may use different interfaces.

## 9. Next work queue

### P0 — finish the highest-value oracle validation

1. Run the new exact-proxy feed-directory enrichment; then resolve unmatched adapters and verify aggregator proxy/implementation provenance independently.
2. Classify each observed age against the matched feed's own heartbeat; keep unknown or adapter-derived configuration as **unclassified**, not stale.
3. Validate composite-feed legs and metadata selection, especially Compound MultiplicativePriceFeed instances.
4. Confirm the new Aave tracer workflow completes and compare its emitted CSV/JSON with the independent 39/39 CAPO recomputation already performed from the captured snapshot.

### P1 — complete economic reachability analysis

1. For Compound Ethereum USDC/USDT and Base USDC, enumerate representative accounts and collateral compositions from read-only state.
2. Model stale-high and stale-low price effects only in local fork simulations.
3. Include collateral factors, liquidation factors, supply caps, borrow minimums, available liquidity, gas and slippage in any P&L calculation.
4. For Morpho sUSDS/USDT, close the direct-donation hypothesis and focus remaining work on source provenance, upgrade authority and feed freshness configuration.

### P2 — coverage and monitoring

1. Expand Morpho dynamic-state enrichment beyond the 75-market sample in bounded batches.
2. Keep Solana/Kamino as a separate adapter-specific workstream.
3. Add snapshot-to-snapshot diffs for oracle address, feed implementation, heartbeat, cap configuration, LLTV, liquidity and debt concentration.
4. Persist raw source data, code hashes, block numbers, workflow IDs and artifact digests with every finding.

## Final verdict

The latest automated research pass materially improved deployment verification and oracle dependency coverage. It also **reduced** confidence in the original direct-donation hypothesis for Morpho sUSDS/USDT: the reviewed conversion mechanism is based on `chi` / `ssr`, not raw underlying balance.

The strongest cross-protocol issue to continue validating is the lack of generic freshness checks in some source-level price consumers, especially Compound Comet and the inspected Morpho oracle library. However, the current snapshots do not establish that the sampled feeds exceeded their own heartbeat limits, and no attacker-controlled or profitable exploit has been demonstrated.

All work remains read-only against public networks; any stateful scenario testing must remain on local forks.


## 6. Latest completed workflow refresh — run 87

The subsequent cross-network workflow run 87 (ID `50604266219`, head commit `da124f9ed858d2fb7e3b83d71d11f689702f73df`) completed successfully. Every listed step completed, including the new feed-registry enrichment step, all Kamino read-only stages, persistence, and evidence upload. The run 86 CAPO fallback workflow also completed successfully; the 39/39 independent CAPO reconstruction described above remains a snapshot arithmetic validation, not a proof of universal CAPO safety.

## 7. Feed configuration registry — first QA pass

The dedicated registry workflow completed successfully and fetched all six configured Chainlink reference-directory network files (Ethereum, Optimism, BNB Chain, Polygon, Base and Arbitrum). The first generated registry contained 88 source-observation rows: 46 Compound V3 underlying-feed addresses and 42 Aave V3 Chainlink-compatible source contracts. One Optimism ETH/USD address appeared in both protocol inventories, so the first deduplication pass correctly reduced this to **87 unique chain/address feed records** while retaining both protocol parent references.

On the deduplicated output:
- 52/87 unique feed records had exact proxy-address matches with both heartbeat and deviation parameters resolved from the directory.
- 35/87 had no exact directory address match; these are unresolved, not evidence of missing or broken feeds.
- All 52 exact matches were observed within their directory-published heartbeat at the recorded block. The oldest matched observation was 71,748 seconds (about 19.9 hours), still below its own feed-specific heartbeat. This does not make the 35 unresolved records safe; they need separate adapter/source tracing.
- The 35 unresolved records include custom Compound price adapters and CAPO wrappers, as well as a subset of Aave/Compound addresses whose runtime code hash matches the standard proxy code family of directory-matched Chainlink feeds. Runtime-code equality is a triage clue only and is not sufficient to assign a heartbeat or deviation threshold.

The registry QA identified two follow-ups: deduplicate records by (chain_id, address) while preserving all parent/protocol relationships, and distinguish directory omissions from custom adapters using runtime-code-family evidence without treating that evidence as authoritative feed configuration. Both improvements have been committed to the enrichment script and verified by dedicated registry workflow run 4.

**Artifacts:** `artifacts/oracles/feed_configuration_registry.json` and `artifacts/oracles/feed_configuration_registry.csv`.

**Current interpretation:** 52 matched feeds have usable published heartbeat/deviation metadata; 35 remain explicitly unresolved. No stale-feed finding is claimed from the unresolved subset. The next step is adapter-specific tracing and authoritative source resolution, especially for the Compound CAPO/custom-feed paths and the Aave addresses omitted from the directory.


### Registry QA — verified deduplication and unresolved-source classification

Dedicated registry workflow run 4 (ID `50607300399`) completed successfully after the deduplication and classification changes. The workflow serialized its commits to avoid concurrent registry-output rebases. The committed output now has **87 unique chain/address records** from 88 source-observation rows, with one duplicate Optimism ETH/USD observation merged while preserving both Aave and Compound parent relationships.

Final classification:
- **52 exact proxy-address matches** with both heartbeat and deviation parameters resolved.
- **21 directory-unmatched addresses with runtime code hashes identical to a directory-matched Chainlink proxy implementation.** This is a proxy-family clue only; the directory metadata remains unresolved for these addresses.
- **14 other unmatched addresses** whose runtime code did not match the known proxy code family. This group includes custom price adapters, CAPO wrappers and constant-price adapters; these need source-specific tracing.
- **0** exact-match observations exceeded their own published heartbeat; the maximum observed age among exact matches was 71,748 seconds.
- **0 duplicate chain/address keys** remain in the committed registry.

This split prevents the earlier broad `unresolved` bucket from mixing likely standard proxy deployments omitted from the directory with custom adapters. It does not resolve heartbeat/deviation for either unmatched group. The JSON now includes `directory_resolution_reason` per unresolved feed.

Run 4: https://github.com/Amiru013/defi-lab/actions/runs/50607300399  
Registry JSON: https://github.com/Amiru013/defi-lab/blob/main/artifacts/oracles/feed_configuration_registry.json  
Registry CSV: https://github.com/Amiru013/defi-lab/blob/main/artifacts/oracles/feed_configuration_registry.csv

### Automation reliability correction

Registry workflow run 3 computed the correct deduplicated output but its persistence step hit a Git rebase conflict because two registry workflow runs were committing the same generated JSON/CSV concurrently. The workflow now has a dedicated concurrency group with `cancel-in-progress: false`; run 4 then completed its persistence and artifact-upload steps successfully. The earlier failed run is retained as a CI concurrency failure, not a data-enrichment failure.


## 8. SVR-aware registry enrichment — official Aave mappings

The 21 proxy-code-family matches were not a single class of unexplained feeds. Cross-checking the live Aave oracle addresses against official governance payloads, the Aave address book, and Chainlink's SVR documentation identified **12 as Aave SVR feeds**: four Ethereum sources, five Arbitrum sources, and three Base sources. The remaining nine proxy-shaped addresses are still not assigned a protocol variant; no inference that they are Compound SVR has been made.

The exact-address override file is `artifacts/oracles/feed_variant_overrides_2026-12-20.json`. It records the source URLs and keeps feed identity separate from parameter resolution. The enrichment script now consumes this file and emits `provider_variant`, `provider_variant_status`, `variant_identity_evidence_urls`, and `variant_parameters_status`.

After this enrichment, the current registry evidence is:
- 87 unique chain/address feeds, no duplicate keys.
- 52 exact matches in the six-network Chainlink reference-directory mirror.
- 12 additional Aave SVR feed identities confirmed from official Aave/Chainlink material.
- Feed-specific heartbeat and deviation are resolved for 55 total records: the 52 directory matches plus three Aave SVR feeds with explicit official parameters (Ethereum AAVE/USD: 3,600s / 1%; Ethereum WETH/ETH-USD source: 3,600s / 0.5%; Base AAVE/USD: 86,400s / 0.5%).
- Nine Aave SVR identities are confirmed but their feed-specific heartbeat/deviation values remain unresolved in the available official source extracts.
- Nine additional proxy-code-family matches remain unidentified by exact official address; 14 custom/adapter-shaped records also remain unresolved.

Chainlink's SVR documentation states that SVR feeds use the standard aggregator interface, have distinct variants including Aave- and Compound-dedicated feeds, and use a dual-aggregator/fallback design. Aave governance materials document the Ethereum SVR activations, the Base/Arbitrum expansion, and the Arbitrum executed payload's exact feed-source replacements. The Aave address book confirms the current Base and Arbitrum oracle constants. These are identity and integration facts, not evidence of an exploitable oracle weakness.

Sources:
- Chainlink SVR design and variants: https://docs.chain.link/data-feeds/svr-feeds
- Chainlink Ethereum AAVE/USD SVR address and 1% / 3,600s parameters: https://docs.chain.link/data-feeds/price-feeds/addresses?network=ethereum
- Chainlink Base AAVE/USD SVR address and 0.5% / 86,400s parameters: https://docs.chain.link/data-feeds/price-feeds/addresses?network=base
- Aave Ethereum SVR activation proposal 274: https://app.aave.com/governance/v3/proposal/?proposalId=274
- Aave Ethereum correlated-asset/USDC SVR activation proposal 330: https://app.aave.com/governance/v3/proposal/?proposalId=330
- Aave Base/Arbitrum SVR expansion proposal: https://governance.aave.com/t/arfc-aave-chainlink-svr-multi-network-expansion-base-arbitrum/24241
- Executed Arbitrum SVR payload 115 with exact source replacements: https://github.com/aave-dao/seatbelt-gov-v3/blob/main/reports/payloads/42161/0x89644CA1bB8064760312AE4F03ea41b05dA3637C/115.md
- Current Aave Base address book: https://github.com/aave-dao/aave-address-book/blob/main/src/AaveV3Base.sol
- Current Aave Arbitrum address book: https://github.com/aave-dao/aave-address-book/blob/main/src/AaveV3Arbitrum.sol

**Next risk-analysis step:** for each confirmed Aave SVR feed, trace the live SVR aggregator, its standard-feed counterpart, and the configurable fallback delay; then compare both prices/round timestamps at a common block and inspect the on-chain steward rollback permissions. For the nine still-unidentified proxy-shaped records, compare Compound market configuration and official feed variants before assigning a provider label. No heartbeat will be imputed from an underlying standard feed or from another chain.


## 9. Aave SVR steward and fallback-control review — source-level findings

The BGD Labs `SvrOracleSteward` source was reviewed to define the next on-chain checks. The contract's control flow is narrow and explicit:
- `enableSvrOracles()` is `onlyOwner`; it requires the incoming SVR feed to have 8 decimals, compares its `latestAnswer()` with the currently configured feed, rejects activation when the absolute difference exceeds 0.1%, caches both the prior standard feed and the selected SVR feed, then updates AaveOracle's asset source.
- `disableSvrOracle()` is `onlyGuardian`; it requires a nonzero cached standard feed and verifies that AaveOracle still points to the steward's configured SVR feed before restoring the cached standard source.
- `removeOracle()` is `onlyOwner`; it clears the cached standard and SVR mappings. It does not itself change AaveOracle's current source. This is an administrative state transition to include in rollback-state monitoring, not a permissionless exploit.
- `getOracleConfig(asset)` exposes the cached standard feed and configured SVR feed for read-only verification.

The contract's owner/guardian model assumes governance executor ownership and a trusted Protocol Guardian. The source comments explicitly describe that trust assumption. The current on-chain owner/guardian values and whether each reserve's live AaveOracle source still matches the steward's cached SVR entry are being checked by the new read-only script `scripts/trace_aave_svr_stewards.py`.

For the Chainlink DualAggregator layer, the inspected ABI exposes `setCutoffTime(uint32)` and the `CutoffTimeSet(uint32)` event, but no public cutoff-time getter. Therefore the current cutoff cannot be inferred from `latestRoundData()` alone. The new script attempts to reconstruct the most recent emitted cutoff-time event for each SVR aggregator; if no event is found, the constructor-configured value remains unknown and must not be guessed.

Documented activation parameters to keep distinct from current on-chain verification:
- Aave Ethereum Phase 1 governance discussion recommends a 5-block fallback delay for BTC/USD, AAVE/USD and LINK/USD; this is a proposal-era parameter and is not automatically assigned to every Ethereum SVR feed.
- The Base/Arbitrum expansion discussion records an initial 60-second cutoff and `requireFulfillment=true`; this is proposal discussion evidence, not yet a verified current value read from each deployed aggregator.

The read-only steward trace is wired into the cross-network workflow immediately after the Aave oracle trace. It records the steward owner/guardian, PoolAddressesProvider and AaveOracle, per-asset cached standard/SVR/current sources, standard-vs-SVR latest rounds and price divergence, DualAggregator owner/type, and observed CutoffTimeSet events.

Code and workflow:
- Steward tracer: `scripts/trace_aave_svr_stewards.py`
- Workflow stage: `.github/workflows/defi-intelligence-discovery.yml`
- Official steward source: https://github.com/bgd-labs/aave-stewards/blob/main/src/risk/SvrOracleSteward.sol
- Aave Ethereum Phase 1 fallback-delay discussion: https://governance.aave.com/t/arfc-aave-chainlink-svr-v1-phase-1-activation/21247
- Base/Arbitrum expansion and steward rollback discussion: https://governance.aave.com/t/arfc-aave-chainlink-svr-multi-network-expansion-base-arbitrum/24241/4
- Chainlink DualAggregator contract ABI/source evidence: https://www.codeslaw.app/contracts/ethereum/0x458138fc0d67027e9a6778ef40a6ffc318c69061

**No security finding is assigned yet.** The next decision depends on the on-chain result: whether the steward cache matches the live AaveOracle source, whether price divergence is within expected bounds, who controls the aggregator cutoff, and whether the fallback event history supports the documented delay.


### Steward source/test consistency check

The public BGD Labs steward source defines `MAX_DEVIATION_BPS = 1_00`, i.e. 100 basis points (1%), while nearby comments describe a deviation of `<0.1%`. The Foundry test explicitly expects reverts at 1.01% above and below the current price (`101_01 / 100_00` and `98_99 / 100_00`), confirming that the implemented/tested bound is 1%. This is a tenfold source-comment discrepancy, not a confirmed vulnerability if 1% is the intended bound. Current snapshot divergences between cached standard and SVR feeds include values above 0.1% but below 1%; they therefore remain within the tested 1% activation bound, and the check is only performed when enabling the SVR source.

The same test suite explicitly verifies that `disableSvrOracle()` reverts with `NoCachedOracle` when no per-asset cache exists. This directly supports the rollback-coverage concern for the three Ethereum BTC-derivative assets whose AaveOracle source is the shared BTC SVR feed but whose steward `getOracleConfig(asset)` returns zero.

Sources:
- Steward constant and comments: https://github.com/bgd-labs/aave-stewards/blob/main/src/risk/SvrOracleSteward.sol
- 1.01% deviation boundary tests and NoCachedOracle rollback test: https://github.com/bgd-labs/aave-stewards/blob/main/tests/risk/SvrOracleSteward.t.sol


## 10. Initial on-chain Aave SVR rollback simulation — 8-asset sample (superseded by full sweep below)

A read-only `eth_call` simulation of `SvrOracleSteward.disableSvrOracle(asset)` was executed with the steward's own `guardian()` address as `from`, at Ethereum block **26,670,767** and Base block **72,847,066**. No transaction was broadcast.

Results:
- **Base:** all 4 sampled configured assets (tBTC, cbBTC, WETH, AAVE) passed the guardian rollback simulation.
- **Ethereum:** none of the 8 sampled assets passed. For the 5 assets with a cached standard/SVR pair (WETH, tBTC, cbBTC, LINK, AAVE), the call reached `AaveOracle.setAssetSources` and reverted with `Error("5")`. Aave V3's `Errors.sol` defines code `5` as `CALLER_NOT_ASSET_LISTING_OR_POOL_ADMIN`. For cirBTC, BTC.b and FBTC, the call reverted earlier because the steward has no cached oracle configuration for those assets.

This means the Ethereum steward's emergency rollback path is nonfunctional at the sampled state, even where the cache exists. The immediate cause is the steward contract not satisfying the AaveOracle ACL requirement (neither AssetListingAdmin nor PoolAdmin), subject to direct role-state confirmation in the next trace. Base passes the same simulation, showing that the test is network-specific rather than a flaw in the simulation method.

The three Ethereum assets without cache still have their AaveOracle source set to the shared BTC SVR feed `0xb41e773f507f7a7ea890b1afb7d2b660c30c8b0a`. Their current reserve states are:
- cirBTC: active collateral, approximately $5.8M supplied and $436K borrowed.
- FBTC: frozen, approximately $7.1M supplied and $46K borrowed.
- BTC.b: frozen, approximately $296K supplied and no borrow.

The `SvrOracleSteward` tests explicitly expect `NoCachedOracle` for an asset without a cache. Thus these are not merely CSV omissions: the guardian rollback function cannot restore a prior source for those asset keys. The active cirBTC reserve is the most relevant of the three.

Aave V3 `AaveOracle` source confirms that `setAssetSources()` is restricted to AssetListingAdmin or PoolAdmin, and that its global fallback oracle is used only when the source is zero or returns a non-positive answer. It does not check `updatedAt` freshness. The cross-chain reserve inventory currently reports a zero global fallback oracle for all 174 Aave reserve-source rows. This does not rule out Chainlink's internal DualAggregator fallback; that separate path is still being decoded.

The SVR proxy's DualAggregator is distinct from the cached standard proxy's aggregator in the sampled Ethereum/Base pairs. At the sampled block, some SVR `latestRoundData()` timestamps lagged the cached standard feed by tens of minutes (e.g. BTC about 28 minutes versus standard feed about 12 seconds). This is a freshness asymmetry, not yet a stale-feed finding: the DualAggregator's `CutoffTimeSet` value and secondary-proxy selection must be confirmed before judging it against the configured window.

Evidence and source:
- On-chain trace artifact: `aave_svr_steward_trace.json` and `aave_svr_steward_trace.csv` from workflow run 2.
- AaveOracle ACL and fallback behavior: https://github.com/aave/aave-v3-origin/blob/main/src/contracts/misc/AaveOracle.sol
- Aave error code `5`: https://github.com/aave/aave-v3-core/blob/master/contracts/protocol/libraries/helpers/Errors.sol
- Steward rollback behavior and tests: https://github.com/bgd-labs/aave-stewards/blob/main/src/risk/SvrOracleSteward.sol and https://github.com/bgd-labs/aave-stewards/blob/main/tests/risk/SvrOracleSteward.t.sol

**Assessment:** confirmed emergency-control/rollback failure on Ethereum at the snapshot; no permissionless exploit or profitable manipulation has been demonstrated. Immediate next checks are live ACL role reads on all three chains, corrected Arbitrum steward trace, and DualAggregator cutoff reconstruction.


### Follow-up trace: ACL roles and Arbitrum completion

The next read-only trace confirmed the ACL cause directly at the same snapshot family:
- Ethereum ACLManager `0xc2aacf6553d20d1e9d78e365aaba8032af9c85b0`: `isAssetListingAdmin(steward)=false` and `isPoolAdmin(steward)=false`.
- Base ACLManager `0x43955b0899ab7232e3a454cf84aedd22ad46fd33`: `isAssetListingAdmin(steward)=true`.
- Arbitrum ACLManager `0xa72636cbcaa8f5ff95b2cc47f3cdee83f3294a0b`: `isAssetListingAdmin(steward)=true`.

The corrected Arbitrum steward address is `0x94e54d858e9293964b4acd6f8938c831827a31f4`. The live trace now confirms code, owner/guardian and source/cache state on all three networks. Rollback simulations succeeded for all 4 Base assets and all 6 Arbitrum asset rows. All 8 Ethereum asset rows still fail: five with ACL error `5`, three with no cached oracle configuration. Thus the failure is isolated to the Ethereum steward's current ACL/cache configuration, not a general SVR contract issue.

The trace covers 18 asset rows and 11 unique aggregator contracts. The Arbitrum LINK and ARB entries report `DataFeedsStore 1.0.0`; the other sampled SVR entries report `DualAggregator 1.0.0`. At the sampled blocks, SVR round ages were no more than about 3,408 seconds on Ethereum, 2,839 seconds on Base and 2,792 seconds on Arbitrum. Price differences versus the cached standard feed were below 24 basis points in the sampled direct pairs. These observations do not establish staleness or manipulation.

The `CutoffTimeSet` event scan did not recover constructor/current cutoff values: the public RPC endpoints rejected or rate-limited the bounded log queries. No cutoff value is being inferred from proposal text or from another chain. The exact deployed DualAggregator window remains an open verification item. `DataFeedsStore` variants are kept separate from DualAggregator and are not assigned a cutoff-time model.

Latest evidence: workflow run 3 artifact `aave-svr-steward-readonly`, including `aave_svr_steward_trace.json` and CSV.


### Governance explanation: Ethereum role revocation was deliberate

The Ethereum ACL result is not unexplained role drift. Aave governance proposal **#461**, executed 28 March 2026, explicitly removes the SVR steward's `AssetListingAdmin` role from both Aave V3 Ethereum Core and Ethereum Lido because the activation work was considered complete, while granting the role to the new Base and Arbitrum stewards. This exactly explains the live role reads and the `Error("5")` rollback simulation on Ethereum. The control failure is therefore a governance-approved operational tradeoff, not an accidental permissions regression.

There is nevertheless a documentation mismatch: Aave's current general documentation and the original SVR proposal describe the steward as allowing the Protocol Guardian to revert to the prior feed, while proposal #461 deliberately disables that path on Ethereum by removing the role required by `AaveOracle.setAssetSources`. The system must therefore rely on Chainlink's internal SVR/DualAggregator fallback and governance-level intervention on Ethereum, rather than the steward's guardian rollback. The exact internal cutoff window remains unverified.

The three Ethereum assets with no per-asset cache (cirBTC, BTC.b, FBTC) are a second, narrower coverage issue: even if the role were restored, `disableSvrOracle` would still revert `NoCachedOracle` for those keys until a prior-source mapping is populated. cirBTC is active collateral; the other two are frozen at the sampled state.

This interpretation is supported by the executed proposal and the official Aave documentation:
- Aave proposal #461: role removed on Ethereum Core/Lido; roles granted on Base/Arbitrum: https://app.kvorum.watch/daos/aave/proposals/aave_governance_v3/461
- Aave current SVR Steward description: https://aave.com/docs/ecosystem/governance
- Original Ethereum activation proposal #274: https://app.kvorum.watch/daos/aave/proposals/aave_governance_v3/274
- Aave permissions book: https://github.com/aave-dao/aave-permissions-book/blob/main/out/ETHEREUM-V3.md


## 11. Kamino Plume / NOPAL — configured TWAP chain with validation disabled

The corrected Scope trace found **8 reserves** with a non-empty TWAP chain but `max_twap_divergence_bps = 0`. In the KLend source, `TokenInfo::is_twap_enabled()` is `max_twap_divergence_bps > 0`; a zero value disables the TWAP age/divergence checks even when the TWAP chain remains configured. In that branch the program marks the TWAP status flags as checked, so `price_status = 63` must not be interpreted as proof that a TWAP comparison occurred.

The highest-material active example is the **Plume Vaults Market NOPAL reserve**:
- NOPAL reserve `nusghtnbEsKDW9xKfj2sUwHRrkkot9k8khtsVncQHsH`; active, approximately **$14.92M supplied**, max LTV 75%, liquidation threshold 85%.
- Price chain: Pyth Lazer `NOPAL/USD.RR`; TWAP chain: Pyth Lazer EMA `NOPAL/USD.RR`.
- `max_twap_divergence_bps = 0`, so TWAP validation is disabled despite the configured EMA chain.
- The latest run103 snapshot's live price was **1.126423**, live TWAP **1.12642069**, divergence **0.0205 bps**; both ages were 55 seconds. Price/TWAP age limits were 180 seconds and the heuristic range was **0.95–1.20**. No current divergence or stale-price condition was observed.
- The same market's USDC reserve had approximately **$10.545M borrowed**, a $20M borrow limit and about **$999.9K available liquidity**.

A read-only obligation enumeration returned 60 accounts, of which 39 had stored active debt. All 39 stored debt positions used NOPAL collateral and USDC debt. Their stored values sum to approximately **$15.76M collateral** and **$11.30M debt**. However, every one of the 39 obligation accounts had its protocol stale flag set; last-update ages ranged from 20,453 to 39,778,861 slots, and none passed the conservative 5,000-slot freshness gate. No stored position was marked liquidatable. These position totals and health factors therefore cannot be treated as current borrower state.

The reusable offline sensitivity script now runs in the workflow and persists JSON/CSV. Run103 again found zero model-valid positions; holding debt and all other values constant while moving NOPAL to the protocol heuristic lower bound of $0.95 (about a 15.66% decline from the sampled price), 19 of the 39 stale stored positions fall below health factor 1 and the sum of stored-value deficits is **$226,065**. At the sampled price, none were below 1. The model-valid cohort remains zero. This is not a current liquidation forecast and does not establish that Pyth Lazer can be manipulated by an ordinary attacker.

**Assessment:** a meaningful oracle-hardening candidate because a configured TWAP source is not actually used as a divergence guard for a collateral reserve with material stored debt exposure. Current spot/TWAP values agree closely, all obligation accounts are stale, and no manipulation route or profitable exploit has been demonstrated. Keep this as `ECONOMIC_RISK_WITHOUT_CONFIRMED_EXPLOIT`, not a confirmed vulnerability.

Evidence: run103 artifact files `artifacts/solana/kamino_scope_twap_validation_disabled_with_configured_chain.json`, `artifacts/solana/kamino_scope_reserve_traces.csv`, `artifacts/solana/plume_vaults/kamino_obligations_snapshot.json`, `kamino_obligation_positions.csv`, `kamino_obligation_deposits.csv`, and `kamino_obligation_borrows.csv`; the offline sensitivity outputs are now persisted at `artifacts/solana/plume_vaults/nopal_price_sensitivity.json` and `.csv` from `scripts/analyze_kamino_collateral_sensitivity.py`.


### Feed configuration registry — first completed enrichment

The first automated registry enrichment produced **87 deduplicated feed records** from 88 per-protocol unique entries: 42 unique Aave source contracts plus 46 unique Compound V3 underlying feeds, with one address overlap. The raw input CSVs contained 51 Aave observations and 67 Compound V3 observations. It found:
- 52 exact proxy-address matches against the Chainlink Reference Data Directory.
- 55 records with both heartbeat and deviation parameters resolved.
- 12 official Aave SVR variants identified by exact override mapping; only 3 currently have independently sourced heartbeat/deviation parameters.
- 35 records without an exact directory proxy match: 12 are the identified Aave SVR variants and 23 are adapters, constant feeds or other wrappers. These are unresolved mappings, not proof that the feeds are missing or unsafe.
- Zero exact proxy matches with incomplete heartbeat/deviation metadata.

This confirms the registry's key safety rule: thresholds are not copied from a standard feed onto an SVR variant merely because both have the same pair description. For example, the standard BTC/USD proxy and the Aave BTC SVR proxy remain separate records; the latter's heartbeat/deviation are still unresolved. The 3 resolved SVR variants are Ethereum AAVE/USD (3,600s / 1%), Ethereum ETH/USD (3,600s / 0.5%) and Base AAVE/USD (86,400s / 0.5%).

Current registry files: `artifacts/oracles/feed_configuration_registry.json` and `.csv`; enrichment script: `scripts/enrich_chainlink_feed_registry.py`. The next pass will add the DualAggregator constructor cutoff metadata and continue resolving the remaining SVR variants and adapter dependencies.


**Coverage caveat:** the 18-row SVR trace above covers direct SVR proxy sources identified in the override registry. Adapter-wrapped SVR sources and every asset key in each steward's pool were not yet fully enumerated in that trace. A separate read-only all-reserve-asset coverage sweep has now been added to the cross-network workflow; its output will determine whether additional no-cache adapter assets exist.


## 12. Base Morpho USDe/USDC — large market with a USDC-denominator blind spot

The live Base market binding was re-read at block **72,851,333** (20 December 2026, 09:57:22 UTC):
- Market ID `0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354`.
- Loan token USDC `0x833589fcd6edb6e08f4c7c32d4f71b54bda02913`; collateral USDe `0x5d3a1ff2b6bab83b63cd9ad0787074081a52ef34`.
- Oracle `0xf4b17c79492d68775e22e8dd0a2bb22854a39a47`; LLTV **91.5%**.
- Market state: **$243.11M** USDC supplied, **$214.09M** borrowed, **$29.02M** available cash, **88.06%** utilization.

The deployed MetaOracle currently selects a fixed-price primary `0xf243538bc89634b0abb5686a5b72e21282a54695` at 1.0 USDe/USDC. Its backup `0x995aed0fa3dbe02fa1efa50f65ea57dc0b3dcf6a` uses Chainlink **USDe/USD** feed `0x790181e93e9f4eedb5b864860c12e4d2cfffe73b`; the Base Aave governance feed list independently identifies that address as USDe/USD. Neither observed leg includes a USDC/USD denominator. Consequently, both legs assume USDC remains exactly $1, and the deviation monitor cannot detect a USDC-only move.

Current state is not actively challenged: primary price 1.0, backup price 0.99997406, live deviation **0.0025941%** against a **0.5%** threshold; `isPrimary=true`, `isDeviant=false`, `isChallenged=false`, `isHealing=false`. Challenge timelock is **57,600 seconds (16h)** and healing timelock **86,400 seconds (24h)**. The `getDeviation()` result reconstructs with the backup-price denominator, not the average denominator used by a later candidate source revision. The clone implementation is not Sourcify-verified (404), so the source-version difference remains unresolved rather than being labelled a confirmed implementation bug. Event-history retrieval was rate-limited (HTTP 429); the empty returned event list is not proof that no historical challenge/healing occurred.

The denominator effect is directional. If USDC alone moves while USDe/USD remains near $1, the correct USDe/USDC price is `1 / USDC_USD`, while both installed oracle legs remain near 1.0:

| Hypothetical USDC/USD | Correct USDe/USDC | Oracle 1.0 error |
|---:|---:|---:|
| 0.99 | 1.01010 | 0.99% collateral undervaluation |
| 1.01 | 0.99010 | 1.00% collateral overvaluation |
| 1.02 | 0.98039 | 2.00% collateral overvaluation |

A USDC discount therefore makes collateral valuation conservative; a USDC premium can overvalue USDe collateral and permit excess borrowing. Since neither leg observes USDC/USD, the 0.5% MetaOracle deviation monitor would not see that independent denominator move. This is a structural assumption, not a permissionless spot-price manipulation path.

As a separate, dated external exposure cross-check, Aspern's 15 December 2026 credit map reported about **$217M collateral posted**, with 23 positions carrying **$198.2M debt at health factor 1.10 or below**; it reported no liquidation events at that read. Treat this as an independently indexed dated snapshot, not an atomic current on-chain position enumeration. The current direct market-state read above is newer.

**Assessment:** high-priority economic/oracle assumption for a large, 91.5% LLTV market. No current USDC depeg, active challenge, or profitable exploit was observed. The main follow-up is to quantify live borrower exposure and test whether the curator intentionally accepts the USDC=USD assumption, rather than treating the missing denominator as a confirmed vulnerability.

Evidence and references:
- Current on-chain trace: `artifacts/morpho/usde_usdc_base_metaoracle_inspection.json` and `.csv`.
- Independent source analysis of the same market and denominator issue: https://shaduf.ai/p/usde/research/2026-09-18-whole-system-audit/ and https://shaduf.ai/p/usde/integrations/
- Base Chainlink USDe/USD address: https://governance.aave.com/t/arfc-sentora-externally-curated-hub-spoke-on-aave-v4-base-rlusd-instance/26509
- MetaOracle challenge/healing design: https://www.steakhouse.financial/docs/products/metaoracle
- Dated collateral exposure map: https://aspern.org/credit-map?focus=lending%3Amorpho-blue-base-usdc-54cf9be5


Run100's reserve-level snapshot also shows why the obligation totals must remain labelled stale: the NOPAL reserve supply was about **$14.92M**, while the 39 stored obligation rows sum to **$15.76M** collateral; the USDC reserve had **$10.54M** current borrow and about **$999.8K** available liquidity, while the stored obligation rows sum to **$11.30M** debt. The roughly 5.6% collateral and 7.2% debt differences are not reconciled by the stale accounts and prevent treating the position sums as current market exposure.


A useful borrower-level interpretation is conditional: a 1% USDC premium makes the correct USDe/USDC price about 1% lower than the installed 1.0 oracle, so any borrower whose displayed health factor is below roughly **1.0101** could cross below 1.0 after repricing; a 2% premium raises that boundary to roughly **1.0204**. The dated external map only reports the broader `HF <= 1.10` cohort, so the exact number and deficit inside these narrower bands remain unknown. No borrower-level loss estimate is asserted.


A separate Base USDC/USD proxy observed in the Compound V3 registry provides a limited current cross-check: `0x1401fd60f9ba4f718a2fe6149aadf3d1f0db1b0a` returned **0.9998995133** at its sampled round, age **36,886 seconds**. Its runtime code matches the known Chainlink proxy family, but the exact address is absent from the reference directory, so heartbeat/deviation remain unresolved. It is not an input to this Morpho MetaOracle. This sample shows no material USDC depeg at that observation, but it does not remove the MetaOracle's denominator blind spot.


### 10.2 Full Aave Core steward-coverage sweep (run103)

The follow-up sweep queried every reserve asset in the exact pool served by each identified steward, not just the 18 direct-feed rows. It found **51 SVR-related asset keys**: Ethereum Core 20, Base 14, Arbitrum 17. Of these, 47 had both a cached standard source and a configured SVR source. Guardian `disableSvrOracle` simulations succeeded for 29 and reverted for 22:

| Pool | SVR-related assets | Config + cache | Rollback success | Rollback failure |
|---|---:|---:|---:|---:|
| Ethereum Core | 20 | 16 | 0 | 20 |
| Base | 14 | 14 | 14 | 0 |
| Arbitrum | 17 | 17 | 15 | 2 |
| **Total** | **51** | **47** | **29** | **22** |

Failure reasons are separable:
- **14 ACL permission reverts** on Ethereum for assets whose live source still matches the configured SVR source. This is the expected consequence of governance proposal #461 revoking `AssetListingAdmin` from the Ethereum steward.
- **4 `NoCachedOracle` reverts**: cirBTC, BTC.b, FBTC and ezETH have an SVR-related live source but no cached standard source in the steward mapping.
- **4 `UnknownOracle` reverts**: eBTC and LBTC on Ethereum, FRAX and LUSD on Arbitrum have a current AaveOracle source different from the steward's configured SVR source. The steward deliberately refuses to overwrite a source that no longer matches its configured SVR key.

The market-state cross-check matters when prioritizing these gaps. Of the four no-cache assets, **cirBTC is the material active-collateral case**: approximately **$5.79M supplied**, max LTV 73%, liquidation threshold 78%, and not frozen. BTC.b (about $296K), FBTC (about $7.14M) and ezETH (about $15.9K) were frozen and not enabled as collateral at the sampled state. The eBTC/LBTC source mismatches were also frozen with zero max LTV; Arbitrum FRAX/LUSD mismatches were frozen and not collateral. The two Ethereum mismatches eBTC/LBTC still have capped-adapter source paths whose base dependency includes the BTC SVR feed, so the exact-source guard prevents the steward's manual rollback even though the underlying SVR dependency remains in the path.

**Assessment:** Ethereum's guardian rollback is intentionally unavailable for all assets after the role revocation; in addition, four no-cache keys and four source-mismatch keys would fail the steward's rollback call even if the role were restored. Only cirBTC is an active collateral reserve among the no-cache set in this snapshot. This is an emergency-control coverage issue, not proof of an exploitable price manipulation. The separate DualAggregator primary/secondary mechanism is confirmed in source code; its live primary-versus-secondary selection and the availability of an eligible primary round still require on-chain state confirmation.

Evidence: `artifacts/aave/aave_svr_steward_asset_coverage.json`, `artifacts/aave/aave_v3_reserves.csv`, `artifacts/aave/aave_oracle_reserve_sources.csv`; steward contract source: https://github.com/bgd-labs/aave-stewards/blob/main/src/risk/SvrOracleSteward.sol.

### 10.3 DualAggregator automatic secondary-report window

Verified constructor metadata was successfully decoded for **4 of 10** unique `DualAggregator 1.0.0` instances in run103. All four Ethereum instances had `cutoffTime = 3,600 seconds` and `maxSyncIterations = 3`; their `secondaryProxy` matched the corresponding Aave SVR feed proxy. The other six (Base and Arbitrum) were unresolved because Routescan does not index those chains in its Etherscan-compatible API. The decoder has been changed to use BaseScan and Arbiscan endpoints, with optional `BASESCAN_API_KEY` / `ARBISCAN_API_KEY` or shared `ETHERSCAN_API_KEY` secrets; run106 tests the BaseScan/Arbiscan endpoints; run110 adds a Blockscout fallback if those APIs require keys.

The verified DualAggregator source describes `cutoffTime` as the validity window for a secondary report and `maxSyncIterations` as the maximum number of primary rounds that the secondary proxy may scan when syncing. `latestRoundData` can therefore select a primary round when the secondary report is outside its validity window, subject to the bounded sync logic. This is distinct from the steward's explicit guardian rollback to its cached standard source. The latest proxy-returned round ages for the four decoded Ethereum instances were below 3,600 seconds; this does not by itself identify whether each returned round was primary or secondary, and no `PrimaryFeedUnlocked` event history has yet been confirmed.

Source reference: verified DualAggregator source and constructor comments at https://etherscan.io/address/0x7c7fdfca295a787ded12bb5c1a49a8d2cc20e3f8#code (one of the decoded Aave Ethereum instances); decoded live constructor evidence: `artifacts/aave/aave_dual_aggregator_constructor_args.json`.


The source's bounded-sync detail is important: when the secondary proxy calls `latestRoundData`, the aggregator checks whether the latest secondary transmission is older than `cutoffTime`. If so, it searches at most `maxSyncIterations` primary rounds for a candidate satisfying the cutoff condition; if none is found, it returns the latest secondary round ID. Therefore this is a bounded primary/secondary selection mechanism, not an unconditional guarantee that every stale secondary report is replaced. The source comments and implementation are visible in the verified DualAggregator source (`_getSyncPrimaryRound` and `_getLatestRound`).


## Current consolidated verdict (after run103)

**No confirmed exploitable vulnerability or profitable attacker path has been demonstrated.** The current evidence supports three prioritized economic/operational risk tracks:

1. **Morpho Base USDe/USDC denominator assumption — highest market exposure.** A $214.09M-debt, 91.5% LLTV market uses a fixed 1.0 primary and a USDe/USD backup without a USDC/USD denominator. A USDC premium can overvalue collateral without moving the MetaOracle deviation monitor. No current USDC depeg or active challenge was observed.
2. **Aave SVR emergency-control coverage — highest operational follow-up.** 51 SVR-related asset keys were checked; 22 guardian rollback simulations reverted. Ethereum's 14 ACL failures follow a deliberate governance role revocation. Four assets lack cached standard sources, including active cirBTC collateral (~$5.79M); four source mismatches also revert. The separate DualAggregator primary/secondary mechanism may provide automatic stale-secondary handling, but only four Ethereum constructor configurations have been decoded so far.
3. **Kamino NOPAL TWAP validation disabled — highest oracle-hardening candidate.** A configured EMA chain is present but `max_twap_divergence_bps=0` disables its divergence guard. NOPAL has ~$14.92M supplied, but all 39 stored active-debt positions are stale; the ~$226K sensitivity result is not a current liquidation estimate.

The completed feed registry has 87 unique records, 52 exact proxy matches and 55 heartbeat/deviation pairs. Aave CAPO formula reconstruction matched 39/39 rows with complete inputs. The broader Compound and Aave market discovery checks completed without deployment mismatches.

**Next validation queue:** (a) complete Base/Arbitrum constructor decoding through run111; (b) inspect DualAggregator live primary/secondary round selection and `PrimaryFeedUnlocked` history, especially for cirBTC and the AAVE feeds whose returned round ages exceed one hour; (c) quantify current borrower-level exposure in the Base USDe/USDC market; and (d) refresh Kamino obligation state before treating any NOPAL sensitivity as current. Continue to keep all testing read-only or on local forks.


Borrower-level coverage limitation: Morpho's public Read API does not provide a global list of all positions in a market. Its Blue positions route is wallet-scoped; the migration guide says to call it once per known wallet and explicitly notes there is no global position list. Therefore the 23-position / health-factor cohort remains a dated external credit-map observation, not a fresh complete borrower census. The inspection script now also queries the public market `state/history` route for `total_collateral_assets` and the current collateral-token price, which can independently refresh aggregate collateral exposure but is a sampled valuation, not a block-atomic historical USD value. Source: https://docs.morpho.org/developers/api/migrate-from-graphql/.
