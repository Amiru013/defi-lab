# DeFi Lending-Market Economic Security Discovery & Oracle Risk Research
## Phase 39 — Final Technical Report (Round 2 snapshot, part 1 of 2: sections 1 to 13)

**Research window:** 2026-12-19 05:46:12 UTC to 10:45 UTC hard deadline (09:15–14:15 Asia/Tehran).  
**Report build time:** 2026-12-19 08:10 UTC.  
**Nature of work:** independent, read-only, defensive research. No mainnet transaction, price manipulation, withdrawal, borrowing, or state change was performed. All aggressive tests ran only on a local anvil fork. No paid API or API key was used.  
**Scope:** Ethereum, Arbitrum, Base, Optimism, BNB Chain (BSC), Polygon and Solana.  

> **Reading rule.** "Oracle Dependency Incomplete" means the full price path was not resolved to every underlying source. It does **not** mean "no oracle" and it does **not** mean the market is exploitable. Risk score is a research-priority score (0–100), not a probability of loss.

---

## 1. Executive Summary

This phase built a reproducible inventory of **8,905 lending/CDP market records** across 7 networks. **8,892 records are verified** (417 by direct on-chain calls and 8,475 by official protocol APIs), and **13 Aave V2 Polygon records remain unverified** because the provider returned oracle/data-provider addresses with no code. A total of **16 records carry anomalous notional values** and are flagged `economic_outlier`; they stay in the database but are excluded from headline economic totals and the priority ranking.

Headline economic totals after excluding the 16 outliers are **$38.53B supply, $20.67B borrow and $17.55B available liquidity**. These are the sum of the nine market-verified protocols (Aave V3, SparkLend, Aave V2, Compound V3, Venus Core, Morpho Blue, Kamino Lend, Jupiter Lend, Save/Solend). They are **not** a claim of total DeFi lending TVL.

Oracle dependency was resolved completely for only **443 of 8,892 verified records (5.0%)**; **8,449 verified records remain Oracle Dependency Incomplete**. Most of the gap is Morpho Blue (7,461 permissionless markets; only the selected top 137 were verified on-chain). Other large gaps: Venus Core (55), Save/Solend (754), SparkLend (20), part of Aave V3 (102 of 148).

The strongest confirmed defense finding is from a local Aave V3 Core Ethereum fork (block **26662877**): a zero oracle answer is rejected because `AaveOracle.getAssetPrice` falls back to an unset fallback oracle (zero address), so the call reverts. The same fork test showed that a -50% WETH answer pushes a 100 WETH / 100,000 USDC position from HF 1.3153 to HF 0.6577 and leaves a **~$22,447 shortfall** for a liquidator that clears the full debt; a +100% answer more than doubles borrow capacity. This confirms the accounting mechanics under a changed answer; it does **not** show that an attacker can change the production feed.

The top research-priority item is Morpho Blue `wstETH/USDC` on Ethereum (score 89.2, borrow $24.61M, 90.7% utilization). Its oracle `0x48F7E36EB6B826B2dF4B2E630B62Cd25e89E40e2` contains the `convertToAssets(uint256)` selector (`0x07a2d13a`) in bytecode. This is a **hypothesis for source review**, not a confirmed exploit. The largest eligible market by borrow is Morpho Blue `cbBTC/USDC` on Base (borrow $978.57M, available $111.47M, score 88.4) with a custom oracle `0x663BECd10daE6C4A3Dcd89F1d76c1174199639B9` confirmed on-chain at block 72363464.

Other confirmed findings:

- **Morpho Blue economic outliers (16).** Examples: PAXG/USDC on Ethereum with a reported $56.38B borrow against ~$216.51 collateral; K/USDC on Arbitrum with $65.10B borrow and zero collateral; sdeUSD/USDC with $43.79B borrow against ~$0.096 collateral; wstUSR/USDC with $1.38B borrow against ~$247,089 collateral. Save/Solend USDC reserve (ScarCoin) reports $93.79M borrow, $93.79M supply and zero liquidity. Venus Core vTUSDOLD reports $1.32M borrow versus $39.9k supply (utilization 3,299%). These are recorded and excluded, not silently deleted.
- **Oracle singletons differ by chain for Morpho.** Ethereum and Base use `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb`; Arbitrum uses `0x6c247b1F6182318877311737BaC0844bAa518F5e`, Optimism uses `0xce95AfbB8EA029495c66020883F87aaE8864AF92` and Polygon uses `0x1bF0c2541F820E775182832f06c0B7Fc27A25f67`. After the per-chain fix, **137/137 selected Morpho markets matched on-chain params and oracle price**.
- **Compound V3 is the best-covered EVM protocol.** All 20 Comets across 5 chains have complete collateral oracle traces (16 wrapped Chainlink, 4 Chainlink), and 4 Comets with non-USD base accounting are converted using DefiLlama reference prices for USD reporting only.
- **Aave V2 Polygon is stale/unverified.** Oracle `0x0229F777B0fAb107F9591a41d5F02E4e15DDBcA0` and data provider `0x7551b5D2763518aD37d8455f8452782f05b02188` had no code at the snapshot; 13 markets are excluded from verified counts.
- **Historical incident data is triage, not attribution.** DefiLlama's hacks dataset gives 559 incidents matching target chains/protocol keywords, 166 with an oracle/price tag. Keyword mapping is broad (Aave V3's list includes CREAM and Eminence), so counts in `historical_exposure.csv` are exposure indicators, not confirmed protocol-specific incidents.

---

## 2. Scope & Methodology

**Data sources (free/public only).**

- DefiLlama protocols, yields pools, hacks and coins prices: `https://api.llama.fi/protocols`, `https://yields.llama.fi/pools`, `https://api.llama.fi/hacks`, `https://coins.llama.fi/prices/current/...`.
- Morpho Blue official GraphQL: `https://blue-api.morpho.org/graphql`.
- Compound V3 deployment manifests: `https://raw.githubusercontent.com/compound-finance/comet/main/deployments/<network>/<combo>/roots.json`, then direct Comet calls.
- Kamino official API: `https://api.kamino.finance/v2/kamino-market`, `/markets/batch/metadata`, `/reserves/batch/stats?market=...`, `/kamino-market/<pk>/reserves/metrics`.
- Jupiter Lend Borrow/Earn API: `https://api.jup.ag/lend/v1/borrow/vaults?market=main|ethena`, `https://api.jup.ag/lend/v1/earn/tokens`.
- Save/Solend API: `https://api.solend.fi/v1/reserves?scope=all`, `https://api.solend.fi/v1/markets/configs?scope=all`.
- Public RPCs with failover: publicnode endpoints primary (`https://ethereum-rpc.publicnode.com`, `https://arbitrum-one-rpc.publicnode.com`, `https://base-rpc.publicnode.com`, `https://optimism-rpc.publicnode.com`, `https://bsc-rpc.publicnode.com`, `https://polygon-bor-rpc.publicnode.com`, `https://solana-rpc.publicnode.com`), plus `https://eth.drpc.org`, `https://cloudflare-eth.com`, `https://arb1.arbitrum.io/rpc`, `https://mainnet.base.org`, `https://mainnet.optimism.io`, `https://bsc-dataseed.binance.org` as alternatives.

**Read-only enforcement.** EVM collectors use only `eth_call`, `eth_getCode`, `eth_blockNumber` and `eth_getBalance`; no `eth_sendRawTransaction`, signing key or write method is present in any collector. The local fork used `vm.etch` on an anvil fork; no public state was touched.

**Verification policy.**

1. On-chain records require successful reserve/Comet/market-parameter calls and an oracle price/trace at the recorded block. Calls that revert during ABI discovery are retained in `analysis/evidence/source_failures_raw.csv` but are not reported as source failures.
2. API records (Morpho, Kamino, Jupiter, Save) require official API state fields. Missing state is stored as `null`, not zero.
3. Conflicting data is kept. A record is flagged `economic_outlier` when reported borrow/supply/collateral ratios are implausible, borrow exceeds supply, or utilization is extreme; it is excluded from headline totals and `priority_markets.csv`, but remains in SQLite and `all_markets.csv`.
4. Oracle tracing follows `aggregator()`, `latestRoundData()`, `latestAnswer()`, `description()`, and bytecode selectors. A trace is called complete only when the terminal source is identified as a direct/wrapped Chainlink feed with code; composite, capped, fixed, custom, exchange-rate, DEX-spot or unparsed feeds are `Oracle Dependency Incomplete`.
5. Risk score uses the brief's weights: oracle complexity/dependency 25, available liquidity 20, existing borrow 15, price-source/collateral liquidity 15, probable price-validation weakness 15, economic/historical evidence 10. It is a **research priority**, not exploit probability.

**Source code reviewed.** The Aave V3 origin `AaveOracle.sol` was fetched from GitHub (commit `86f4239f036fc63919038e353bdbc8d8121f8b4f`, 2026-12-17) and saved at `source_code/oracle_contracts/aave-v3-origin/AaveOracle.sol`. Sourcify metadata returned HTTP 404 for the four sampled deployed contracts (`full_match` and `partial_match`), so no deployment source was fabricated; bytecode selector scans are labelled as dependency indicators only.

---

## 3. Network Coverage

| Network | Chain ID | Reference block / slot | Protocols discovered (catalog) | Market records | Verified | On-chain verified | Active (supply or borrow > 0) | Outliers | Oracle complete | Economic supply (USD) | Economic borrow (USD) | Economic liquidity (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ethereum | 1 | 26,662,493 (Aave V3); Spark 26,663,031; Morpho verify 26,662,725; fork 26,662,877 | 284 | 2,077 | 2,077 | 211 | 1,631 | 6 | 34 | 26.64B | 12.17B | 14.41B |
| Arbitrum | 42,161 | 534,691,229 (Aave V3); Morpho verify 534,710,042 | 142 | 300 | 300 | 30 | 191 | 2 | 11 | 1.07B | 0.64B | 0.39B |
| Base | 8,453 | 72,351,428 (Aave V3); Morpho verify 72,363,464 | 110 | 4,544 | 4,544 | 72 | 604 | 6 | 9 | 6.70B | 6.13B | 0.57B |
| Optimism | 10 | 161,030,862 (Aave V3) | 60 | 35 | 35 | 18 | 32 | 0 | 8 | 0.06B | 0.02B | 0.03B |
| BNB Chain (BSC) | 56 | 140,210,221 (Aave V3) | 110 | 63 | 63 | 63 | 60 | 1 | 4 | 1.17B | 0.24B | 0.93B |
| Polygon | 137 | 99,303,348 (Aave V3); 99,307,932 (Aave V2) | 82 | 735 | 722 | 23 | 354 | 0 | 12 | 0.13B | 0.04B | 0.09B |
| Solana | — (mainnet) | Slot 483,303,175 | 48 | 1,151 | 1,151 | 0 | 836 | 1 | 365 | 2.77B | 1.43B | 1.14B |
| **Total** | | | **503 unique (836 network listings)** | **8,905** | **8,892** | **417** | **3,708** | **16** | **443** | **38.53B** | **20.67B** | **17.55B** |

Notes: unique catalog count is 503. On-chain verified = 417 (Aave V3 148, SparkLend 20, Aave V2 Ethereum 37, Compound V3 20, Venus Core 55, Morpho Blue 137); remaining 8,475 verified records are official-API verified (Morpho 7,324 + Kamino 306 + Jupiter 91 + Save 754). The 13 unverified records are Aave V2 Polygon. Economic totals exclude the 16 outlier records. Solana on-chain verified is 0 because its three protocols were verified through official APIs; 306 Kamino + 59 Jupiter records have complete published oracle-source configuration.

---

## 4. Protocol Discovery Results

**Catalog discovery.** 503 lending/CDP protocols on the seven target networks, **1,850 lending yield pools**, **559 historical incidents** matching target-chain/protocol keywords (166 oracle/price-tagged).

| Protocol | Type | Networks with market inventory | Markets | Verification method | Oracle complete |
|---|---|---|---:|---|---:|
| Aave V3 | Pooled lending | Ethereum, Arbitrum, Optimism, Polygon, Base, BSC | 148 | On-chain reserve config, balances, oracle trace | 46 |
| SparkLend | Aave V3 fork, Ethereum | Ethereum | 20 | On-chain reserve config, balances, oracle trace | 0 |
| Aave V2 | Legacy pooled lending | Ethereum, Polygon | 50 (37 verified) | On-chain; oracle traces; ETH-base converted via Chainlink ETH/USD | 12 |
| Compound V3 (Comet) | Isolated markets | Ethereum, Base, Arbitrum, Optimism, Polygon | 20 | Official roots manifest + on-chain Comet calls | 20 |
| Venus Core Pool | Pooled lending (BSC) | BSC | 55 | On-chain vToken + Comptroller/oracle calls | 0 |
| Morpho Blue | Permissionless isolated markets | Ethereum, Base, Arbitrum, Optimism, Polygon | 7,461 | Official GraphQL; 137 selected verified on-chain | 0 |
| Kamino Lend | Solana lending | Solana | 306 | Official Kamino API | 306 |
| Jupiter Lend | Solana vault lending | Solana | 91 | Official Jupiter Borrow API | 59 |
| Save / Solend | Solana pooled + permissionless | Solana | 754 | Official Solend reserves/configs API | 0 |

**Discovered but not market-verified:** Aave V4, Aave Horizon RWA, AetherFi/EtherFi Aave market, Fluid, Euler, Curve LlamaLend, Fraxlend, Marginfi and others appear at catalog level only.

---

## 5. Lending Market Inventory

Primary inventory: `database/defi_intelligence.sqlite` (table `markets`) and `reports/all_markets.csv` (8,905 rows).

| Protocol | Markets | Verified | Active | Supply (USD) | Borrow (USD) | Liquidity (USD) | P1-Critical records |
|---|---:|---:|---:|---:|---:|---:|---:|
| Morpho Blue | 7,461 | 7,461 | 2,596 | 9.37B | 8.94B | 0.43B | 358 |
| Save / Solend | 754 | 754 | 443 | 0.13B | 0.06B | 0.07B | 4 |
| Kamino Lend | 306 | 306 | 302 | 1.49B | 0.59B | 0.90B | 0 |
| Aave V3 | 148 | 148 | 148 | 20.33B | 8.14B | 12.06B | 22 |
| Jupiter Lend | 91 | 91 | 91 | 1.15B | 0.78B | 0.17B | 15 |
| Venus Core | 55 | 55 | 52 | 0.97B | 0.19B | 0.78B | 19 |
| Aave V2 | 50 | 37 | 37 | 0.07B | 0.01B | 0.06B | 3 |
| SparkLend | 20 | 20 | 19 | 4.43B | 1.55B | 2.89B | 4 |
| Compound V3 | 20 | 20 | 20 | 0.58B | 0.40B | 0.20B | 0 |
| **Total** | **8,905** | **8,892** | **3,708** | **38.53B** | **20.67B** | **17.55B** | **425** |

**Notable facts.** Aave V3 Ethereum: $18.63B supply, $7.50B borrow across 69 reserves; USDC reserve $2.94B supply, $2.42B borrow, $526.3M liquidity, oracle `0x3f73F03aa83B2A48ed27E964eD0fDb590332095B` ("Capped USDC / USD"); WBTC reserve $1.76B supply, $38.6M borrow, oracle `0xDaa4B74C6bAc4e25188e64ebc68DB5050b690cAc`. SparkLend $4.43B supply / $1.55B borrow; WETH $886.4M supply / $629.0M borrow; USDT $265.7M / $253.0M (95.2% utilization, $12.8M available); legacy oracle `0x42a03F81dd8A1cEcD746dc262e4d1CD9fD39F777` serves USDS, USDT, DAI, PYUSD, USDC. Compound V3 20 Comets: Ethereum 6, Base 5, Arbitrum 4, Optimism 3, Polygon 2. Morpho active markets: $9.37B supply, $8.94B borrow, $0.43B available liquidity.

---

## 6. Oracle Architecture Classification

| Protocol | Classification summary | Count / notes |
|---|---|---|
| Aave V3 | Wrapped/multi-layer Chainlink AggregatorV3 (complete) | 44; direct Chainlink 2 (complete) |
| Aave V3 | Capped/fixed wrappers; custom latestAnswer; incomplete | 102 incomplete |
| SparkLend | Multi-source composite (Chronicle + Chainlink + RedStone descriptions) | 4; 0 complete |
| SparkLend | Legacy latestAnswer / custom / non-standard | 16; 0 complete |
| Aave V2 | Wrapped Chainlink AggregatorV3 (complete) | 12 on Ethereum |
| Aave V2 | Custom latestAnswer, custom wrappers, incomplete; Polygon no-code | 25 Ethereum incomplete + 13 unverified Polygon |
| Compound V3 | Wrapped/multi-layer Chainlink (16) + direct Chainlink (4) | 20 complete |
| Venus Core | Shared oracle `0x6592b5DE802159F3E74B2486b091D11a8256ab8A` | 55; 0 complete |
| Morpho Blue | Per-market custom oracles; selected 137 bytecode-scanned | 137 on-chain verified; 1 ERC4626/vault-rate flag; 7,324 API-only; 0 complete |
| Kamino Lend | Kamino Scope oracle with API-reported provider tags | 306 config-level complete |
| Jupiter Lend | Composite price source recorded by API | 59 complete; 32 incomplete |
| Save / Solend | Custom/legacy Solana price feeds | 754; 0 complete |

"Complete" means the dependency path was resolved, not an audit of source correctness, staleness bounds, or manipulation resistance.

---

## 7. Oracle Dependency Maps (summary)

- **Aave V3 / SparkLend:** AaveOracle `getAssetPrice` (AaveOracle.sol lines 101–117, commit `86f4239f036fc63919038e353bdbc8d8121f8b4f`): reads `assetsSources[asset]`; zero address source calls fallback; `latestAnswer()` <= 0 calls fallback; no staleness check. Aave V3 Ethereum fallback is zero address so zero answer reverts. Aave V3 oracle `0x54586bE62E3c3580375aE3723C145253060Ca0C2`; Spark oracle `0x8105f69D9C41644c6A0803fDA7D03Aa70996cFD9`. Spark WETH source `0x2750e4CB635aF1FCCFB10C0eA54B5b5bfC2759b6` ("Aggregated price feed ETH/USD from Chronicle, Chainlink, and RedStone oracles"), Spark cbBTC `0x4219aA1A99f3fe90C2ACB97fCbc1204f6485B537`. Capped wrappers: USDC `0x3f73F03aa83B2A48ed27E964eD0fDb590332095B`, USDT `0x260326c220E469358846b187eE53328303Efe19C`, WBTC `0xDaa4B74C6bAc4e25188e64ebc68DB5050b690cAc`.
- **Compound V3:** all 20 Comets fully traced to Chainlink AggregatorV3; 4 non-USD base Comets use reference price for reporting only.
- **Morpho Blue:** per-chain singleton (see section 1); 137 selected markets matched 137/137. wstETH/USDC market `0xb323495f7e4148be5643a4ea4a8221eef163e4bccfdedc2a6f4696baacbc86cc`, oracle `0x48F7E36EB6B826B2dF4B2E630B62Cd25e89E40e2` has `convertToAssets(uint256)` selector. Base cbBTC/USDC market `0x9103c3b4e834476c9a62ea009ba2c884ee42e94e6e314a26f04d312434191836`, oracle `0x663BECd10daE6C4A3Dcd89F1d76c1174199639B9`. Ethereum WBTC/USDC oracle `0xDddd770BADd886dF3864029e4B377B5F6a2B6b83` shared by 29 markets. 7,324 markets API-only.
- **Solana:** Kamino 306 configuration-complete; Jupiter 59 composite, 32 incomplete; Save 754 incomplete, shared placeholder oracle `nu11111111111111111111111111111111111111111`, anomalous ScarCoin reserve `9wXKZmEwNoUZ4phqNpdtSVL6UWhiJZQicedygefPuvYE` $93.79M borrow, zero liquidity; one Save USDC reserve stale flag=1.

---

## 8. Liquidity & Debt Analysis

| Network | Economic supply | Economic borrow | Economic liquidity | Borrow/supply |
|---|---:|---:|---:|---:|
| Ethereum | $26.64B | $12.17B | $14.41B | 45.7% |
| Base | $6.70B | $6.13B | $0.57B | 91.5% |
| Solana | $2.77B | $1.43B | $1.14B | 51.7% |
| BSC | $1.17B | $0.24B | $0.93B | 20.9% |
| Arbitrum | $1.07B | $0.64B | $0.39B | 59.3% |
| Polygon | $0.13B | $0.04B | $0.09B | 29.7% |
| Optimism | $0.06B | $0.02B | $0.03B | 43.7% |

Base is tightest: $6.13B borrow against $0.57B available. Morpho cbBTC/USDC Base $978.57M borrow / $111.47M available (89.8% utilization); Base USDe/USDC $204.86M / $28.90M (87.6%). Morpho liquidity $0.43B against $8.94B borrow (4.8%). SparkLend USDT $253.0M borrow vs $12.8M liquidity (95.2%); USDC $22.0M vs $0.9M (96.3%). Aave V3 Ethereum USDC 82.1% utilization, $526.3M available.

---

## 9. Economic Risk Assessment

**A. Notional/accounting anomalies (16 records, retained and excluded).**

| Protocol / network | Market | Reported borrow | Reported supply | Reported liquidity | Reported collateral | Why flagged |
|---|---|---:|---:|---:|---:|---|
| Morpho / Arbitrum | K/USDC (`0xfdb8221e`) | $65.10B | $65.10B | $0 | null | Implausible notional; zero liquidity |
| Morpho / Ethereum | PAXG/USDC (`0x8eaf7b29`) | $56.38B | $56.38B | $0 | $216.51 | Borrow vs collateral extreme |
| Morpho / Ethereum | sdeUSD/USDC (`0x0f956344`) | $43.79B | $43.79B | $0 | $0.096 | Borrow vs collateral extreme |
| Morpho / Ethereum | BONDUSD/USR (`0x1dca6989`) | $8.44B | $8.44B | $4 | null | Implausible notional; null collateral |
| Morpho / Base | COPS/cbBTC (`0x2f8575b9`) | $3.25B | $3.25B | $0 | null | Implausible notional; null collateral |
| Morpho / Ethereum | wstUSR/USDC (`0xd9e34b1e`) | $1.38B | $1.38B | $0 | $247,089 | Borrow vs collateral extreme |
| Morpho / Base | HERMES/USDC (`0xe1986e80`) | $1.12B | $1.12B | $0 | null | Implausible notional; null collateral |
| Morpho / Base | GUARD/USDC (`0xac26ed5f`) | $828.5M | $828.5M | $0 | null | Implausible notional; null collateral |
| Morpho / Base | COPS/USDC (`0xc7acdf59`) | $828.5M | $828.5M | $0 | null | Implausible notional; null collateral |
| Morpho / Base | REMIT/USDC (`0x691dc50d`) | $828.5M | $828.5M | $0 | null | Implausible notional; null collateral |
| Morpho / Ethereum | msY/USDC (`0x23a7d0ff`) | $746.6M | $746.6M | $0 | $16.98M | Near-zero liquidity; ratio extreme |
| Morpho / Ethereum | USDT/USDT (`0xb74aae3b`) | $594.1M | $594.1M | $0 | null | Same-asset market, null collateral |
| Morpho / Base | eUSD/USDC (`0x5d46483a`) | $527.5M | $527.5M | $0 | null | Implausible notional; null collateral |
| Morpho / Arbitrum | xUSD/USDC (`0x9e90aec7`) | $513.1M | $513.1M | $0 | null | Implausible notional; null collateral |
| Save / Solana | USDC reserve (ScarCoin), `9wXKZmEwNoUZ4phqNpdtSVL6UWhiJZQicedygefPuvYE` | $93.79M | $93.79M | $0 | null | 100% utilization, zero liquidity, shared placeholder oracle |
| Venus / BSC | vTUSDOLD (TUSD), `0x08CEB3F4a7ed3500cA0982bcd0FC7816688084c3` | $1.32M | $39.9k | $0 | null | Borrow > supply; utilization 3,299%; deprecated market |

Possible causes include indexer/API notional errors, decimals errors, permissionless market spam, or genuine bad debt. **The cause is not confirmed.**

**B. Oracle/economic risk structure (confirmed patterns).** Vault/ERC4626-style dependency; custom/permissionless oracle opacity; capped/fixed wrappers; composite feeds (Spark Chronicle + Chainlink + RedStone); stale/legacy Solana feeds; collateral concentration (cbBTC, USDe/sUSDe, wstETH, PYUSD); liquidation capacity (-50% WETH fork: liquidator seizes 99.047619 WETH worth ~$77,532 against ~$99,979 debt, a ~$22,447 shortfall).

**C. What was not quantified.** Required attack capital, slippage, pool depth, donation cost and bad-debt probability were not computed for most markets.

---

## 10. Potential Oracle Risk Scenarios (Defensive Analysis)

Scenarios A–G (spot price dependency, TWAP dependency, LP token oracle, vault/ERC4626, LST/LRT, multi-source, bridged/wrapped assets). No confirmed Morpho oracle among 137 selected carried a DEX `slot0`/`getReserves` selector; vault/ERC4626 dependency flagged only for `0x48F7...` (later resolved as dead code in round 2); Spark composite names three providers but weights/quorum hidden.

---

## 11. Local Fork Validation Results (round 1)

Foundry 1.5.1-stable; anvil fork `127.0.0.1:8549`; fork block **26,662,877**; Aave V3 Pool `0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2`, Oracle `0x54586bE62E3c3580375aE3723C145253060Ca0C2`, WETH `0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2`, USDC `0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48`. `MockFeed` etched onto WETH source `0x5424384B256154046E9667ddfaaa5e550145215e`. Position: 100 WETH collateral, 100,000 USDC debt; liquidation threshold 8,400 bps.

| Test | Result | Key observations |
|---|---|---|
| testFork01 Baseline | PASS | WETH $1,565.55; debt $99,979.12; available borrows $26,830.51; HF 1.315337426208027225 |
| testFork02 Drop 50% | PASS | HF 0.657668713099770726; seized 99.047619047619047618 WETH ($77,532.05); liquidator shortfall $22,447.07 |
| testFork03 Zero price | PASS | fallback zero address; getAssetPrice reverted |
| testFork04 Spike +100% | PASS | HF 2.630674852416138468; available borrows $153,640.13 |

---

## 12. Historical Exploits & Audit Findings

DefiLlama hacks: 559 relevant incidents, 166 oracle/price-tagged. Per-protocol keyword matches: Aave V3 13 (4 oracle), Aave V2 13 (4), Compound V3 10 (6), Venus Core 8 (7), Morpho Blue 7 (5), SparkLend 0, Kamino 1, Jupiter 0, Save 5 (2). Keyword matching is broad; treat as triage.

---

## 13. Market Ranking

Top 10 eligible markets: Morpho wstETH/USDC Ethereum 89.2 ($24.61M borrow); Morpho cbBTC/USDC Base 88.4 ($978.57M); Morpho sUSDe/PYUSD Ethereum 86.3 ($47.05M); Morpho cbBTC/USDC Ethereum 85.9 ($220.05M); Morpho Base USDe/USDC 85.7 ($204.86M); Morpho PT-reUSD-20MAY2027/USDC 85.0 ($20.96M); Morpho kBTC/PYUSD 84.8 ($115.09M); Morpho Arbitrum syrupUSDG/USDG 84.5 ($97.26M); Morpho sUSDS/USDT 84.3 ($22.51M); Morpho Base mGLO/USDC 84.2 ($83.34M).

Non-Morpho highlights: Aave V3 Ethereum WBTC 82.6; Venus Core vUSDT 82.4; Aave V3 Ethereum GHO 81.0; Aave V3 Ethereum USDC 80.9 ($2.42B borrow, capped wrapper `0x3f73F03aa83B2A48ed27E964eD0fDb590332095B`); Venus vBTC 80.8; Venus vBNB 80.4; Aave V3 Ethereum USDT 80.0; Save Solana USDC reserve 78.0.
