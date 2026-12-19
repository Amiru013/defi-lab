# Blend V2.1 Fixed: Oracle and borrower-concentration assessment

**Snapshot:** 2026-12-19 10:07 UTC  
**Pool:** `CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO`  
**Oracle aggregator:** `CCVTVW2CVA7JLH4ROQGP3CU4T3EXVCK66AZGSM4MUQPXAI4QHCZPOATS`  
**Feed:** `CAFJZQWSED6YAWZU3GWRTOCNPPCGBN32L7QV43XX5LZLFTK6JLN34DLN` (Reflector CEX)  
**Pool state:** `admin_active`; direct Soroban snapshot ledger 66,076,690 (10:06 UTC). **Direct pool WASM hash:** `a41fc53d6753b6c04eb15b021c55052366a4c8e0e21bc72700f461264ec1350e`. **Oracle WASM hash:** `41df04894bf2d8291492326f7a6ab9c90a90cc9828e31990ce8aeeab42680bfd`. Pool config also reports `max_positions=6`.

## Executive assessment

The Fixed V2.1 pool is a materially larger and more relevant oracle-risk target than the small YieldBlox pools examined earlier. The direct Soroban snapshot at ledger 66,076,690 reports approximately **$98.07M supplied**, **$11.94M borrowed**, and **12.18% aggregate utilization** across USDC, XLM and EURC. It uses one Reflector CEX feed through a Blend oracle aggregator, not the DEX-derived CALI2 feed.

The most notable configuration is the per-round deviation guard: **60% for XLM** and **20% for USDC/EURC**, with a 300-second feed resolution and 900-second maximum age. The official aggregator implementation compares the newest price to the previous available round; it does not calculate an independent TWAP or median across multiple oracle contracts. The 60% XLM guard is permissive relative to several borrower positions: the most XLM-sensitive account reaches HF 1 after about a 6.07% decline. The exact accepted boundary is marginally below 60% because the contract computes the threshold with integer division.

A direct Soroban read of all 27 indexer-surfaced borrower accounts found several XLM-sensitive positions: the most sensitive reaches HF 1 after an approximately **6.07% XLM decline**. At the maximum accepted near-60% XLM boundary, 15 accounts fall below HF 1 and 13 show a combined gross collateral deficit of approximately **$11.46K** before liquidation incentives, execution costs, accrued interest and other pool mechanics. These scenarios are within the configured 60% per-round deviation boundary. They do **not** demonstrate that an attacker can induce those prices in the Reflector CEX feed or profitably manipulate external exchanges.

**Current classification: HIGH-PRIORITY ECONOMIC ORACLE RISK / NO CONFIRMED EXPLOIT.**

## 1. Pool liquidity and reserve configuration

| Asset | Supplied | Borrowed | Collateral factor | Liability factor |
|---|---:|---:|---:|---:|
| USDC | $13,635,537.91 | $11,825,054.62 | 95% | 95% |
| XLM | $84,796,864.98 | $80,539.97 | 75% | 75% |
| EURC | $52,297.46 | $41,873.56 | 95% | 95% |
| **Total** | **$98,484,700.35** | **$11,947,468.15** | — | — |

The XLM reserve is overwhelmingly collateral-oriented: large supply, very small borrowing. USDC carries most of the pool debt. Actual utilization is about 0.095% for XLM, 86.719% for USDC and 80.068% for EURC; the corresponding target utilizations are 40%, 80% and 80%, with maximum utilization caps of 70%, 90% and 90%. Direct reserve values and timestamps are preserved in `data/fixed_v21_direct_reserves_2026-12-19.csv`.

## 2. Oracle configuration verified from Soroban reads

The Fixed V2.1 aggregator instance reports:

- Base asset: `Other:USD`.
- Aggregator decimals: 7.
- One configured feed, index 0: Reflector CEX `CAFJZ...`.
- Feed decimals: 14.
- Feed resolution: 300 seconds.
- `max_age = 900` seconds.
- XLM maps to `Other:XLM`, `max_dev = 60`.
- USDC maps to `Other:USDC`, `max_dev = 20`.
- EURC maps to `Other:EURC`, `max_dev = 20`.

The latest on-chain prices were timestamped 10:05 UTC. The CEX feed also returned 21 historical points for each asset. Over those points, XLM's observed range was about 1.278%, and its largest adjacent five-minute move was about 0.376%. USDC and EURC had smaller observed movements. This was a calm market sample, not a stress test.

### What max_dev actually protects against

The deployed oracle aggregator's published source `src/price_data.rs` shows that it:
1. Fetches the latest available price at the feed's most recent timestamp, walking backward by the feed resolution while the result remains within `max_age`.
2. If `0 < max_dev < 100`, fetches the previous available price.
3. Returns `None` if no previous price can be found within the age window, or if the absolute difference is greater than `old_price * max_dev / 100`.
4. Otherwise returns the latest normalized price.

Consequences:
- It is a **consecutive-round deviation check**, not a TWAP.
- It is not a multi-feed median: the Fixed aggregator has only one configured source contract.
- With XLM's 60% threshold, the largest accepted change is marginally below 60% because the comparison uses integer price units and floors `old_price * max_dev / 100`; a nominal 60.00% move can round onto the limit or one raw unit beyond it, depending on the current raw price.
- A series of smaller changes can pass round by round even when the cumulative move is much larger.
- If the guard rejects a price, or no usable round exists within 900 seconds, the aggregator returns no price. Blend's V2 pool source calls `lastprice(...).unwrap_optimized()` in `Pool::load_price`, so a missing result can revert health/auction paths that need that asset's price. Both deployed executables were read directly from Soroban and matched byte-for-byte to official release assets in CI: the pool matches `pool_v2.0.0.wasm`, and the oracle aggregator matches `oracle-aggregator_v2.0.0.wasm`. See `data/fixed_v21_wasm_verification_2026-12-19.csv`.

Sources:
- Blend oracle aggregator source: https://github.com/blend-capital/oracle-aggregator/blob/main/src/price_data.rs
- Reflector contract architecture: https://github.com/reflector-network/reflector-contract
- Blend V2 pool price loader: https://github.com/blend-capital/blend-contracts-v2/blob/main/pool/src/pool/pool.rs

## 3. Reflector CEX source model and limitations

The current public Reflector Node source is v0.13.2, pinned to `reflector-exchanges-connector` v2.1.1. This is the best available documented implementation; the exact software version and provider override configuration of every live cluster operator are not exposed on-chain. With no explicit provider override, its default exchanges are Binance, Bybit, Coinbase, Kraken and OKX. Gate is supported by the connector but is not in the default list. Node configuration can override the providers, and operators can temporarily remove an exchange; the actual live provider list is not on-chain and is not publicly established.

The published Node v0.13.2 source shows a layered calculation:
1. Each node fetches minute candles from the configured exchange providers.
2. For each minute and provider, the cluster retains samples only when a majority of nodes report the exact same volume and quote-volume data.
3. Accepted samples are aggregated per provider across the configured feed timeframe, producing a separate VWAP for each exchange.
4. The oracle price is the median of those provider VWAPs. `getMedianPrice` filters prices more than 4% from the initial median and recalculates the median only when more than one price remains.

This is stronger than a single-exchange spot feed, but the code does not enforce a minimum provider quorum. One surviving non-zero provider is returned as the price. With two providers more than 4% apart, both can be filtered while the function retains the initial midpoint because zero survivors do not trigger a recalculation. With five default sources, a three-of-five shifted majority moves the median; one outlier is removed. These exact source-derived edge cases are in `data/reflector_cex_median_edge_cases_2026-12-19.csv`.

This is meaningful protection against one isolated data provider or one node unilaterally changing the on-chain feed. However:
- The actual provider list configured by the live cluster operators is not exposed by the feed's on-chain state.
- A provider can be temporarily removed by node operators; the live exchange set therefore cannot be inferred solely from the default.
- The Blend pool itself consumes one on-chain Reflector CEX feed contract. It does not independently cross-check Chainlink, RedStone, CoinGecko or Reflector DEX at borrow/liquidation time.

At the earlier 08:55 UTC cross-check, independent public price observations were close to the CEX feed. The 09:55 on-chain prices are separately recorded in `data/fixed_v21_oracle_config_2026-12-19.csv`.
- XLM: Reflector CEX $0.1215005; CoinGecko $0.121670; RedStone $0.121468.
- USDC: Reflector CEX $1.000311; CoinGecko $0.999697; RedStone $0.999820.
- EURC: Reflector CEX $1.066957; CoinGecko $1.066000. Other EURC observations were older.

These cross-checks reduce concern about a current pricing anomaly. They do not prove the feed cannot be manipulated during a future market event. Full observations are in `data/fixed_v21_price_crosscheck_2026-12-19.csv`.

### Ordinary-attacker feasibility interpretation

The CEX design materially changes the attack model:
- A single outlier among five default exchanges is normally removed by the median/outlier logic.
- Three of five provider VWAPs agreeing on a shifted price can move the median. Each provider VWAP receives one vote; the final median is not weighted by that provider's total market volume.
- The node cluster's majority agreement protects against one node reporting fabricated trade data, but it does not protect against a real price move or bad market data that all nodes independently retrieve from an exchange.
- If the provider set degrades, there is no minimum source-count requirement. One surviving provider is accepted; two divergent providers can produce the midpoint edge case described above.
- The actual provider override list and live node binaries are not public on-chain, so the five-provider default is not proof of the live set.

A current market-size cross-check places XLM at roughly a $4.3B market capitalization and about $146.6M in reported 24-hour volume on Binance's public price page (19 Dec 2026). This is only broad market context, not a five-minute depth measurement. A 6.45% shift in the Reflector CEX median would require a substantial synchronized move across the effective provider set, unless the source set had degraded. That is not equivalent to a cheap Stellar DEX flash-loan manipulation. The more relevant unresolved risk is **provider-quorum degradation or correlated CEX price dislocation**, not direct manipulation of a Stellar AMM.

Market context source: https://www.binance.com/en/price/stellar

Reflector sources:
- https://github.com/reflector-network/reflector-contract
- https://github.com/reflector-network/reflector-node/tree/v0.13.2
- https://github.com/reflector-network/reflector-node/blob/v0.13.2/src/domain/prices/price-manager.js
- https://github.com/reflector-network/reflector-node/blob/v0.13.2/src/utils/price-utils.js
- https://github.com/reflector-network/reflector-exchanges-connector/tree/v2.1.1

## 4. Borrower concentration and static health-factor stress

The indexer surfaced 24 USDC borrowers, 7 EURC borrowers and 5 XLM borrowers, representing **27 unique accounts**. All 27 were queried directly with Soroban `get_positions` at pool ledger **66,076,690**; their CEX price inputs were timestamped 10:05 UTC. The contract-instance watermarks in the same artifact were pool 66,076,690, feed 66,076,688 and oracle 66,076,686, so these reads are near-contemporaneous but not a single atomic same-ledger snapshot. The sum of those 27 accounts' liability positions matches each reserve's total `d_supply` **exactly** for XLM, USDC and EURC. This reconciles the complete borrower liability set at this snapshot. See `data/fixed_v21_borrower_reconciliation_2026-12-19.csv`. The reproducible calculator `scripts/calculate_fixed_v21_borrower_health.py` applies Blend V2's exact integer fixed-point floor/ceil operations.

The lowest current HF in the 27-account set is **1.0196** for `GARTBJ...`, but that account has only USDC collateral and USDC debt; an XLM price move does not change its HF. The most XLM-sensitive positions are:

| Account (short) | Main exposure | Current HF | XLM price move to HF 1 |
|---|---|---:|---:|
| `GBXXWUPM...` | XLM + USDC collateral; XLM/USDC/EURC debt | 1.059 | about -6.07% |
| `GCWVWZF...` | XLM collateral; USDC + EURC debt | 1.159 | about -13.71% |
| `CCCUDVUX...` | USDC collateral; XLM debt | 1.125 | about +12.92% |
| `GAA7NXZ...` | XLM collateral; XLM + USDC debt | 1.248 | about -32.06% |
| `GA2T6Z2Y...` | XLM + EURC collateral; USDC + EURC debt | 1.533 | about -36.21% |
| `GCTSFIIC...` | $84.18M XLM collateral; $11.77M USDC debt | 5.104 | about -80.41% |

The largest USDC borrower remains highly overcollateralized. The smaller accounts are more price-sensitive; the most sensitive reaches HF 1 after only a 6.07% XLM decline, far below the aggregator's 60% per-round max-deviation ceiling.

### Aggregate static XLM price-shock results

| XLM price shock | Accounts with HF below 1 | Accounts with gross collateral deficit | Aggregate gross deficit |
|---:|---:|---:|---:|
| -15% | 2 / 27 | 0 | $0 |
| -40% | 13 / 27 | 2 | $181.62 |
| max accepted downward boundary (about -60%) | 15 / 27 | 13 | $11,754.30 |
| +15% | 1 / 27 | 0 | $0 |
| +40% | 1 / 27 | 0 | $0 |
| max accepted upward boundary (about +60%) | 2 / 27 | 1 | $0.22 |

At -15%, two accounts become liquidatable in the static model, although gross collateral still exceeds debt. At -40%, 13 accounts fall below HF 1 and two become gross-underwater. At the maximum accepted near-60% downward boundary, 15 accounts fall below HF 1 and 13 have a combined gross collateral deficit of approximately **$11.75K**.

The exact accepted integer boundary at this snapshot is **-59.999999999998344%** downward and **+59.999999999998344%** upward. For this snapshot, nominal -60.00% and +60.00% changes round exactly onto the allowed integer boundary and pass. One raw price unit beyond either boundary (about ±60.0000000000066%) is rejected.

These are deterministic price-shock calculations with other prices and balances held constant. They are **not** evidence that an attacker can cause the Reflector CEX median to move by these amounts. The 27-account liability reconciliation is complete for the three reserves at this ledger; it does not prove that the pool census or other V2.1 factory pools are complete.

Full per-account calculations are in `data/fixed_v21_all_borrowers_2026-12-19.csv`; aggregate results are in `data/fixed_v21_all_borrower_stress_summary_2026-12-19.csv`. The selected detail file is `data/fixed_v21_account_stress_2026-12-19.csv`.

### Guard-boundary model results

The deterministic local model uses the latest exact fixed-point borrower thresholds and the same Soroban snapshot for XLM price and `max_dev`. The most sensitive XLM-linked account reaches HF 1 after about a **6.07% XLM decline**, which is accepted by the 60% guard. The maximum accepted integer boundary is just under 60% in either direction. In this snapshot, nominal 60.00% changes round onto that boundary and pass; one raw price unit beyond it is rejected. Ten consecutive 10% declines all pass and compound to a 65.13% cumulative fall, confirming there is no cumulative drift limit. At 901 seconds, a price is too old for the 900-second max age. These are source-derived logic tests, not evidence that an attacker can force Reflector CEX to publish those prices. Scenario outputs are in `data/fixed_v21_guard_scenarios_2026-12-19.csv`.

## 5. Backstop coverage and withdrawal pressure

The Fixed V2.1 backstop contract was queried directly with `pool_data(Fixed)` at ledger 66,076,690. It reports 16,038.67 backstop LP tokens, a spot price of about $5.8136 per LP token, and a mark-to-market backstop value of approximately **$93.24K** before slippage/fees. The queued-withdrawal percentage is only **0.02550%**, and Fixed V2.1 appears in the backstop reward zone. The pool remains Admin Active. The V2.1 factory's direct `is_pool(Fixed)` simulation returned `true`, confirming this pool is registered with the V2.1 factory.

The V2 bad-debt auction source prices the backstop-token lot at 120% of the bad-debt value, divided by the current backstop-token spot price, capped by available backstop tokens. At current spot, the **$11.75K aggregate deficit** from the 27-account maximum accepted near-60% XLM stress would require about **2,426 LP tokens**, or **15.13%** of the current backstop balance. The entire current balance could support roughly **$77.70K** of bad-debt auction notional at that 120% factor, assuming unchanged LP spot and successful auction fills. This is a static estimate: BLND/USDC LP price, slippage, concurrent losses and actual auction execution can change recoverable coverage.

The official V2 liquidation path calls `create_user_liq_auction_data`, which computes `PositionData::calculate_from_positions` for the whole user position. That calculation calls `Pool::load_price` for each nonzero collateral/liability reserve. Since the deployed aggregator returns `None` when the price is stale or rejected by `max_dev`, and the verified pool's `load_price` unwraps the result, a rejected XLM quote can prevent creation of the user liquidation auction. This is a source-verified liveness consequence, not evidence that the current feed is failing. If a liquidation auction is filled while the user still has liabilities but no collateral, `check_and_handle_user_bad_debt` transfers the remaining debt to the backstop. The backstop can then create a bad-debt auction that offers LP tokens at a 20% premium to the debt value, capped by its token balance. Sources: `pool/src/auctions/user_liquidation_auction.rs`, `pool/src/pool/health_factor.rs`, `pool/src/pool/pool.rs`, `pool/src/pool/bad_debt.rs`, and `pool/src/auctions/bad_debt_auction.rs` in the verified V2.0.0 source.

## 6. Risk interpretation

### Confirmed from public reads and source verification
- Fixed V2.1 is active and has approximately $98.07M supplied and $11.94M borrowed in the latest snapshot.
- The V2.1 factory's `is_pool(Fixed)` returns true.
- All four deployed WASM hashes (pool, V2.1 factory, backstop and oracle aggregator) match their official GitHub release binaries byte-for-byte. The comparisons use the on-chain contract instance WASM hash and SHA256 of each official release asset.
- The aggregator uses one Reflector CEX feed, with 60% XLM and 20% stablecoin per-round deviation settings, 300-second resolution and 900-second max age.
- The current public Reflector Node implementation uses per-exchange VWAPs, a median, a 4% outlier filter, and node-majority agreement on source trade data; it does not enforce a minimum provider quorum.
- All 27 borrower accounts were queried directly and their liabilities reconcile exactly to the reserve d_supply totals. None is currently below HF 1 in the snapshot; several become liquidatable under moderate XLM price shocks.
- A 6.07% XLM decline is enough to bring the most sensitive sampled account to HF 1, and this is below the aggregator's 60% max-deviation threshold.
- The backstop's current estimated bad-debt auction capacity is about $77.70K at current LP-token spot, before slippage and correlated losses.

### Not confirmed
- That an attacker can move the Reflector CEX median by 6.07–60%; the live provider override configuration and live node binaries are not exposed on-chain.
- A profitable flash-loan or collateral-extraction route.
- Actual bad debt under a live or forked liquidation sequence.
- Whether additional V2.1 pools outside the partial activity-indexed inventory materially change protocol-wide exposure.

The current pool census is partial: the snapshot marks its inventory `partial_activity_index_plus_seeded_pools`, with 17 activity-indexed Blend pools and 21 total known/discovered entries. Only one V2.1 lending pool is currently identified, but historical factory deploy-event coverage is not complete. Two 404s were asset metadata lookups, not pool-query failures. The latest successful CI run (50474338562) read 18 contracts, performed 143 view queries (133 simulations) across five reachable Soroban RPC endpoints, directly read all 27 borrower positions, reconciled liabilities exactly to reserve d_supply, and matched all four deployed WASM hashes to official release binaries.

## 7. Next read-only work

1. Reproduce the exact deployed aggregator's `max_dev` behavior in a local test harness and compare it with the static stress results.
2. Inspect reserve-specific liquidation parameters and simulate auction outcomes using the verified pool WASM.
3. Expand direct Soroban position reads to all large borrowers, not only the three sampled accounts.
4. Build a local, non-submitting test harness for the exact aggregator `max_dev` behavior: one-round shocks, cumulative sub-threshold drift, missing previous rounds, and stale-feed boundary cases.
5. Estimate liquidation and bad-debt outcomes under static price shocks without submitting any mainnet transaction.
6. Expand the pool census beyond the 21 currently indexed pools and keep V2, V2.1 and legacy deployments separate.
7. Verify the oracle aggregator WASM build and reproduce its deviation-check behavior in a local test harness.

All actions in this report were read-only. No wallet signing, transaction submission, borrowing, liquidation or market manipulation was performed.
