# Blend V2.1 Fixed: Oracle and borrower-concentration assessment

**Snapshot:** 2026-12-19 09:29 UTC  
**Pool:** `CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO`  
**Oracle aggregator:** `CCVTVW2CVA7JLH4ROQGP3CU4T3EXVCK66AZGSM4MUQPXAI4QHCZPOATS`  
**Feed:** `CAFJZQWSED6YAWZU3GWRTOCNPPCGBN32L7QV43XX5LZLFTK6JLN34DLN` (Reflector CEX)  
**Pool state:** `admin_active`; direct Soroban snapshot ledger 66,076,241 (09:29 UTC). **Direct pool WASM hash:** `a41fc53d6753b6c04eb15b021c55052366a4c8e0e21bc72700f461264ec1350e`. **Oracle WASM hash:** `41df04894bf2d8291492326f7a6ab9c90a90cc9828e31990ce8aeeab42680bfd`. Pool config also reports `max_positions=6`.

## Executive assessment

The Fixed V2.1 pool is a materially larger and more relevant oracle-risk target than the small YieldBlox pools examined earlier. The direct Soroban snapshot at ledger 66,076,241 reports approximately **$98.48M supplied**, **$11.95M borrowed**, and **12.13% aggregate utilization** across USDC, XLM and EURC. It uses one Reflector CEX feed through a Blend oracle aggregator, not the DEX-derived CALI2 feed.

The most notable configuration is the per-round deviation guard: **60% for XLM** and **20% for USDC/EURC**, with a 300-second feed resolution and 900-second maximum age. The official aggregator implementation compares the newest price to the previous available round; it does not calculate an independent TWAP or median across multiple oracle contracts. The 60% XLM guard is therefore permissive relative to the collateral sensitivity of at least one large borrower position.

A static account stress calculation using direct Soroban `get_positions` values, reserve exchange rates and Blend's actual collateral/liability-factor math finds one sampled account whose health factor reaches approximately 1 after an XLM price decline of about **36.38%**. A 60% XLM decline would reduce its modeled health factor to about **0.652**, with gross collateral value about **$6.51K below debt** before liquidation incentives, execution costs, accrued interest and other pool mechanics. This demonstrates that the configured deviation limit does not rule out a price move large enough to create a bad-debt candidate. It does **not** demonstrate that such a move can be induced in the Reflector CEX feed, nor that an attacker can profitably manipulate external exchange prices.

**Current classification: HIGH-PRIORITY ECONOMIC ORACLE RISK / NO CONFIRMED EXPLOIT.**

## 1. Pool liquidity and reserve configuration

| Asset | Supplied | Borrowed | Collateral factor | Liability factor |
|---|---:|---:|---:|---:|
| USDC | $13,635,537.91 | $11,825,054.62 | 95% | 95% |
| XLM | $84,796,864.98 | $80,539.97 | 75% | 75% |
| EURC | $52,297.46 | $41,873.56 | 95% | 95% |
| **Total** | **$98,484,700.35** | **$11,947,468.15** | — | — |

The XLM reserve is overwhelmingly collateral-oriented: large supply, very small borrowing. USDC carries most of the pool debt. Actual utilization is about 0.095% for XLM, 86.72% for USDC and 80.07% for EURC; the corresponding target utilizations are 40%, 80% and 80%, with maximum utilization caps of 70%, 90% and 90%. Direct reserve values and timestamps are preserved in `data/fixed_v21_direct_reserves_2026-12-19.csv`.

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

The latest on-chain prices were timestamped 09:25 UTC. The CEX feed also returned 21 historical points for each asset. Over those points, XLM's observed range was about 0.788%, and its largest adjacent five-minute move was about 0.257%. USDC and EURC had smaller observed movements. This was a calm market sample, not a stress test.

### What max_dev actually protects against

The deployed oracle aggregator's published source `src/price_data.rs` shows that it:
1. Fetches the latest available price at the feed's most recent timestamp, walking backward by the feed resolution while the result remains within `max_age`.
2. If `0 < max_dev < 100`, fetches the previous available price.
3. Returns `None` if no previous price can be found within the age window, or if the absolute difference is greater than `old_price * max_dev / 100`.
4. Otherwise returns the latest normalized price.

Consequences:
- It is a **consecutive-round deviation check**, not a TWAP.
- It is not a multi-feed median: the Fixed aggregator has only one configured source contract.
- With XLM's 60% threshold, a single price change up to and including 60% is not rejected by the strict `diff > max_dev` condition, assuming the prior round exists.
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

At the earlier 08:55 UTC cross-check, independent public price observations were close to the CEX feed. The 09:25 on-chain prices are separately recorded in `data/fixed_v21_oracle_config_2026-12-19.csv`.
- XLM: Reflector CEX $0.1215005; CoinGecko $0.121670; RedStone $0.121468.
- USDC: Reflector CEX $1.000311; CoinGecko $0.999697; RedStone $0.999820.
- EURC: Reflector CEX $1.066957; CoinGecko $1.066000. Other EURC observations were older.

These cross-checks reduce concern about a current pricing anomaly. They do not prove the feed cannot be manipulated during a future market event. Full observations are in `data/fixed_v21_price_crosscheck_2026-12-19.csv`.

Reflector sources:
- https://github.com/reflector-network/reflector-contract
- https://github.com/reflector-network/reflector-node/tree/v0.13.2
- https://github.com/reflector-network/reflector-node/blob/v0.13.2/src/domain/prices/price-manager.js
- https://github.com/reflector-network/reflector-node/blob/v0.13.2/src/utils/price-utils.js
- https://github.com/reflector-network/reflector-exchanges-connector/tree/v2.1.1

## 4. Borrower concentration and static health-factor stress

The top-position endpoint returned 24 USDC borrowers, 7 EURC borrowers and 5 XLM borrowers for this pool. Three relevant accounts were then read directly with Soroban `get_positions` at ledger 66,076,241. Their raw bToken/dToken positions were converted using each reserve's current b_rate/d_rate. Blend's V2 health-factor implementation applies collateral factors to supplied balances and divides liabilities by liability factors; the calculations below use that exact logic.

| Account (short) | Main collateral | Debt | Current modeled HF | XLM shock to HF 1 |
|---|---|---:|---:|---:|
| `GCTSFIIC...` | $84.59M XLM | $11.78M USDC | 5.118 | about -80.46% |
| `GB5F2BYP...` | USDC + EURC | $80.00K XLM | 1.907 | about +90.67% |
| `GA2T6Z2Y...` | $130.20K XLM + $4.26K EURC | $26.50K USDC + $35.48K EURC | 1.537 | about -36.38% |

The largest USDC borrower supplies approximately 99.75% of XLM supplied to the pool and accounts for approximately 99.59% of USDC borrowed in the 08:55 top-account indexer snapshot; its direct Soroban position read at ledger 66,076,121 confirms the same two-asset exposure. Despite this concentration, its modeled health factor is high in the snapshot; a very large XLM decline would be needed to reach HF 1.

The third account is more price-sensitive. A roughly 36.38% XLM decline is sufficient to bring its static health factor to 1; a 40% decline moves it to HF about 0.947. A 60% decline produces modeled HF around 0.652 and an estimated gross collateral shortfall around $6.51K before liquidation incentives and costs. This threshold is below the aggregator's 60% per-round XLM deviation ceiling.

This is a deterministic stress calculation over observed positions, not an exploit simulation. It assumes all other asset prices and balances remain unchanged. It does not model liquidation bonuses, auction dynamics, interest accrual, backstop losses, market slippage, or an attacker's cost.

The detailed calculations are in `data/fixed_v21_account_stress_2026-12-19.csv`. The direct Soroban position responses are retained in the latest CI artifact.

### Guard-boundary model results

A deterministic local model of the verified aggregator source was run in CI. A 36.38% XLM decline (the sampled borrower's HF=1 threshold) is accepted by the 60% guard. A 60% decline is also accepted because the source rejects only when `diff > max_dev`; a 60.01% decline is rejected and returns no price. Ten consecutive 10% declines all pass and compound to a 65.13% cumulative fall, confirming there is no cumulative drift limit. At 901 seconds, a price is too old for the 900-second max age. These are source-derived logic tests, not evidence that an attacker can force Reflector CEX to publish those prices. Scenario outputs are in `data/fixed_v21_guard_scenarios_2026-12-19.csv`.

## 5. Backstop coverage and withdrawal pressure

The Fixed V2.1 backstop contract was queried directly with `pool_data(Fixed)`. It reports 16,038.67 backstop LP tokens, a spot price of about $5.8171 per LP token, and a mark-to-market backstop value of approximately **$93.3K** before slippage/fees. Raw storage and the derived coverage ratios are preserved in `data/fixed_v21_backstop_2026-12-19.csv`. This is about **0.78% of the pool's $11.95M borrowed balance** and **0.095% of supplied value**. The reported queued-withdrawal percentage is only **0.02550%**, and Fixed V2.1 appears in the backstop reward zone. The pool remains Admin Active. The V2.1 factory's direct `is_pool(Fixed)` simulation returned `true`, confirming this pool is registered with the V2.1 factory.

The V2 bad-debt auction source prices the backstop-token lot at 120% of the bad-debt value, divided by the current backstop-token spot price, capped by available backstop tokens. At current spot, the $6.51K modeled deficit would require about **1,343 LP tokens**, or **8.37%** of the current backstop balance. The entire current balance could support roughly **$77.75K** of bad-debt auction notional at that 120% factor, assuming unchanged LP spot and successful auction fills. This is materially more informative than comparing LP market value directly with pool borrow. It remains a static estimate: BLND/USDC LP price, slippage, concurrent losses and actual auction execution can change recoverable coverage.

The official V2 liquidation path calls `create_user_liq_auction_data`, which computes `PositionData::calculate_from_positions` for the whole user position. That calculation calls `Pool::load_price` for each nonzero collateral/liability reserve. Since the deployed aggregator returns `None` when the price is stale or rejected by `max_dev`, and the verified pool's `load_price` unwraps the result, a rejected XLM quote can prevent creation of the user liquidation auction. This is a source-verified liveness consequence, not evidence that the current feed is failing. If a liquidation auction is filled while the user still has liabilities but no collateral, `check_and_handle_user_bad_debt` transfers the remaining debt to the backstop. The backstop can then create a bad-debt auction that offers LP tokens at a 20% premium to the debt value, capped by its token balance. Sources: `pool/src/auctions/user_liquidation_auction.rs`, `pool/src/pool/health_factor.rs`, `pool/src/pool/pool.rs`, `pool/src/pool/bad_debt.rs`, and `pool/src/auctions/bad_debt_auction.rs` in the verified V2.0.0 source.

## 6. Risk interpretation

### Confirmed from public reads
- The pool is active and has substantial supplied liquidity and outstanding debt.
- Its oracle aggregator uses one Reflector CEX feed.
- XLM has a 60% per-round max-deviation setting; USDC and EURC have 20%.
- Feed rounds are 300 seconds apart and aggregator max age is 900 seconds.
- Direct Soroban positions confirm one sampled borrower reaches HF 1 under an approximately 36.38% XLM price decline.
- Borrower and supplier positions are concentrated in a small number of accounts.

### Not confirmed
- That an attacker can move the Reflector CEX consensus price by 40–60%.
- Which exact exchanges are currently enabled in the live Reflector node cluster.
- A profitable flash-loan or collateral extraction route.
- Actual bad debt under a live or forked liquidation sequence.
- No WASM mismatch was found: both the deployed pool and aggregator match their official release artifacts.

The current pool census is partial: the snapshot marks its inventory `partial_activity_index_plus_seeded_pools`, with 17 activity-indexed Blend pools and 21 total known/discovered entries. Only one V2.1 lending pool is currently identified, but historical factory deploy-event coverage is not complete. Two 404s were asset metadata lookups, not pool-query failures. The latest CI run read 18 contracts, performed 119 view queries (109 simulations) across five reachable Soroban RPC endpoints, and matched both deployed WASM hashes to official release binaries.

## 7. Next read-only work

1. Reproduce the exact deployed aggregator's `max_dev` behavior in a local test harness and compare it with the static stress results.
2. Inspect reserve-specific liquidation parameters and simulate auction outcomes using the verified pool WASM.
3. Expand direct Soroban position reads to all large borrowers, not only the three sampled accounts.
4. Build a local, non-submitting test harness for the exact aggregator `max_dev` behavior: one-round shocks, cumulative sub-threshold drift, missing previous rounds, and stale-feed boundary cases.
5. Estimate liquidation and bad-debt outcomes under static price shocks without submitting any mainnet transaction.
6. Expand the pool census beyond the 21 currently indexed pools and keep V2, V2.1 and legacy deployments separate.
7. Verify the oracle aggregator WASM build and reproduce its deviation-check behavior in a local test harness.

All actions in this report were read-only. No wallet signing, transaction submission, borrowing, liquidation or market manipulation was performed.
