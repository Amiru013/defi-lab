# Aave V3 — Multi-network Oracle Dependency Snapshot
**Research date:** 2026-12-19 UTC  
**Method:** read-only RPC calls to Pool, PoolAddressesProvider, AaveOracle and each reserve's configured price source. No transactions were submitted.

## Executive summary
Nine Aave V3 markets were discovered and independently read on-chain across six EVM networks: Ethereum (four markets), Arbitrum, Base, Optimism, BNB Chain and Polygon. All nine Pool deployments, providers and oracle contracts returned successfully. The pass traced 174 reserve-to-source relationships and found 148 unique source contracts; all 174 source addresses had deployed code. All nine markets returned a zero fallback-oracle address.

The canonical Aave V3 `AaveOracle` implementation calls `latestAnswer()` and checks only whether the answer is positive. It does not inspect `updatedAt`, `answeredInRound`, round completeness or a maximum feed age. If the answer is non-positive, it delegates to the fallback oracle. With the fallback address set to zero in all nine markets, there is no configured secondary fallback in this snapshot. This is a consumer-level freshness/availability design property, not proof of a currently exploitable price.

A large part of the observed source set consists of custom `Capped`, `Fixed` and `PT Capped` adapters. In the first trace pass, 121 reserve rows did not support `latestRoundData()`, even though the source contracts had code and the AaveOracle returned prices. The next tracer revision therefore tests `latestAnswer()` directly, fingerprints source bytecode and checks LlamaGuard-style max-deviation and asset-authorization methods. Do not treat a missing V3 round method as a missing oracle.

## Verified market coverage
| Network | Market | Pool | AaveOracle | Reserves | Block |
|---|---|---|---|---:|---:|
| Ethereum | Aave V3 Ethereum | `0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2` | `0x54586be62e3c3580375ae3723c145253060ca0c2` | 69 | 26,667,231 |
| Ethereum | Aave V3 EtherFi | `0x0aa97c284e98396202b6a04024f5e2c65026f3c0` | `0x43b64f28a678944e0655404b0b98e443851cc34f` | 4 | 26,667,231 |
| Ethereum | Aave V3 Horizon | `0xae05cd22df81871bc7cc2a04becfb516bfe332c8` | `0x985bcfab7e0f4ef2606cc5b64fc1a16311880442` | 13 | 26,667,231 |
| Ethereum | Aave V3 Lido | `0x4e033931ad43597d96d6bcc25c280717730b58b1` | `0xe3c061981870c0c7b1f3c4f4bb36b95f1f260be6` | 9 | 26,667,231 |
| Arbitrum | Aave V3 Arbitrum | `0x794a61358d6845594f94dc1db02a252b5b4814ad` | `0xb56c2f0b653b2e0b10c9b928c8580ac5df02c7c7` | 21 | 534,887,429 |
| Base | Aave V3 Base | `0xa238dd80c259a72e81d7e4664a9801593f98d1c5` | `0x2cc0fc26ed4563a5ce5e8bdcfe1a2878676ae156` | 15 | 72,634,335 |
| Optimism | Aave V3 Optimism | `0x794a61358d6845594f94dc1db02a252b5b4814ad` | `0xd81eb3728a631871a7ebbad631b5f424909f0c77` | 14 | 161,059,232 |
| BNB Chain | Aave V3 BNB | `0x6807dc923806fe8fd134338eabca509979a7e0cb` | `0x39bc1bfda2130d6bb6dbefd366939b4c7aa7c697` | 8 | 140,332,462 |
| Polygon | Aave V3 Polygon | `0x794a61358d6845594f94dc1db02a252b5b4814ad` | `0xb023e699f5a33916ea823a16485e259257ca8bd1` | 21 | 99,341,145 |

**Coverage totals:** 9/9 markets successful; 174 reserve-source rows; 148 unique sources; 0 nonzero fallback-oracle addresses; 0 market-level RPC failures.

## AaveOracle consumer semantics
The official Aave `AaveOracle.sol` source implements this price path:
1. If the asset is the base currency, return `BASE_CURRENCY_UNIT`.
2. If the configured source is zero, call the fallback oracle.
3. Otherwise call `source.latestAnswer()`.
4. If the answer is positive, return it.
5. If the answer is non-positive, call the fallback oracle.

The consumer does not call `latestRoundData()` and does not check `updatedAt`, `answeredInRound` or maximum age. This means the source contract's own update policy, guardrails and operational continuity are important. A source may expose a timestamp that the AaveOracle consumer itself does not read.

All nine markets returned a zero fallback oracle. This removes a configured secondary source for zero/unset or non-positive primary prices. It does not by itself imply an incorrect price, but it is an availability and failover limitation worth documenting.

## Custom source types observed
The Ethereum reserve source descriptions include multiple custom adapters, such as:
- `Capped USDC/USD`, `Capped USDT/USD`, `Capped DAI/USD`, `Capped PYUSD/USD`
- `Fixed FRAX/USD`, `Fixed LUSD/USD`, `Fixed mUSD/USD`, `Fixed RPL/USD`
- `PT Capped USDe/USDT/USD` and `PT Capped sUSDe/USDT/USD` with maturity labels
- exchange-rate/composite descriptions such as `wstETH / stETH(ETH) / USD`, `wBTC/BTC/USD`, `Capped rsETH / ETH / USD`, `Capped weETH / eETH(ETH) / USD`

These names are source descriptions, not complete dependency graphs. The source contracts must be traced individually to their underlying feeds, caps, exchange-rate inputs, discount curves and configuration authorities. The updated tracer checks `latestAnswer()`, bytecode hashes, `maxPriceDeviation()`, `getLatestRoundId()` and `isAuthorizedMarket(asset)` where supported.

## Verified capped adapter example: USDC/USD
One Ethereum reserve source is independently identified as `PriceCapAdapterStable` at `0xb6557f02f0a5da7b9d3c2d979cc19e00e756f6da`. Its published ABI exposes:
- `ASSET_TO_USD_AGGREGATOR()`: underlying aggregator `0x08fffffd4afb6115b954bd326cbe7b4ba576818f6`
- `getPriceCap()`: configured cap
- `isCapped()`: whether the cap is currently binding
- `ACL_MANAGER()`: parameter-control contract
- `latestAnswer()`: value consumed by AaveOracle
- `setPriceCap(int256)`: risk-parameter update, with the contract error surface identifying Risk Admin or Pool Admin authorization

The deployed constructor bytecode encodes a cap of `104000000` at 8 decimals (USD 1.04). This is an upper cap, not a lower price floor: it limits an excessive positive price but does not stop the underlying feed from reflecting a decline below USD 1.00. The adapter exposes `latestAnswer()` but not `latestRoundData()`, explaining why the first tracer saw this adapter as a non-standard round-data source. Its underlying aggregator must be inspected for timestamp, round-completeness and heartbeat behavior.

This example is confirmed for the named Ethereum adapter only; do not assume every `Capped` or `PT Capped` source has the same implementation or cap semantics.

## Aave PriceCapAdapter family: verified source-code behavior
The official `aave-dao/aave-price-feeds` repository contains two distinct adapter families that should not be conflated:

### Stable-asset cap adapter
`PriceCapAdapterStable` reads `ASSET_TO_USD_AGGREGATOR.latestAnswer()` and returns the lower of that answer and its configured upper cap. `isCapped()` reports whether the underlying answer currently exceeds the cap. `setPriceCap` is restricted to Aave Risk Admin or Pool Admin through the configured ACL manager. It does not expose a Chainlink `latestRoundData()` interface and its own consumer path uses `latestAnswer()`; the underlying aggregator's timestamp/heartbeat therefore remains important.

### LST/LRT ratio-cap adapter
`PriceCapAdapterBase` combines `BASE_TO_USD_AGGREGATOR.latestAnswer()` with a current ratio from `RATIO_PROVIDER`. It limits upward ratio growth using a stored snapshot ratio, snapshot timestamp and maximum yearly growth percentage. The cap parameters are updateable only by Risk Admin or Pool Admin. The adapter exposes `getRatio()`, `getSnapshotRatio()`, `getSnapshotTimestamp()`, `getMaxYearlyGrowthRatePercent()`, `getMaxRatioGrowthPerSecond()`, `RATIO_PROVIDER()`, `BASE_TO_USD_AGGREGATOR()` and `isCapped()`. It does not itself enforce the timestamp freshness of either underlying price input.

Specialized ratio providers include:
- `CLRatePriceCapAdapter`: ratio is read from `RATIO_PROVIDER.latestAnswer()`.
- `EUSDePriceCapAdapter`: ratio is `IERC4626(RATIO_PROVIDER).convertToAssets(10 ** RATIO_DECIMALS)`. The official source comments identify eUSDe's balance-based accounting/inflation risk and describe a zero maximum yearly ratio growth setting as the upward-price cap.
- `RsETHPriceCapAdapter`: ratio is read from `RATIO_PROVIDER.rsETHPrice()`. The official source comments discuss donation sensitivity of the underlying exchange-rate calculation and note the then-current Aave borrow restriction. The current reserve configuration must be checked before applying that historical restriction to the live market.

The updated tracer now reads the cap snapshot parameters and probes `RATIO_PROVIDER` for `latestAnswer`, `rsETHPrice`, `getRate`, ERC-4626 `convertToAssets(1e18)`, `totalAssets` and `totalSupply` where available. This is intended to identify the actual ratio source, not infer it from the adapter description.

## Horizon NAV example: ACRED
The Aave address book identifies `0x60AEd7d20AC6328f7BA771aD58931c996aff30E8` as `ACRED_ORACLE` / `ACRED_NAV_Aave_LlamaGuard` for Aave Horizon. At the trace snapshot its `latestRoundData()` age was 86,604 seconds. A separate public risk-review repository records a 97,200-second documented heartbeat for this feed, so the observed age was still within that referenced heartbeat. This is not a stale-feed finding.

LlamaRisk's published LlamaGuard NAV architecture describes off-chain dynamic NAV bounds, feed validation, the ability to freeze at the last known good value and protective circuit breakers. The feed can therefore remain positive and return an old accepted value during a freeze; AaveOracle's `latestAnswer()`-only consumer path does not independently expire that value. This is an explicit design tradeoff: invalid NAV changes can be rejected, but a prolonged freeze can leave a last-known-good price in use until the market is otherwise restricted or the feed resumes.

At the snapshot, the ACRED feed was within its referenced heartbeat. No current stale-price or exploit claim is made.

## Preliminary risk assessment
- **Confirmed:** all nine selected Aave V3 markets have deployed Pool, provider and oracle contracts; 174 configured reserve sources are nonzero and have code; fallback oracle is zero in all nine.
- **Confirmed from canonical Aave source:** AaveOracle reads `latestAnswer()`, checks positivity, and delegates to fallback only for unset/non-positive sources; no feed timestamp or round-completeness check is made by this consumer.
- **Confirmed from source descriptions:** many reserves use custom capped/fixed/PT adapters rather than direct market feeds.
- **Not confirmed:** any currently stale or manipulated price, wrong wrapper configuration, profitable price attack or bad debt.
- **Next priority:** trace the custom adapters' underlying sources and verify their update bounds, caps, TWAPs, source freshness and upgrade/admin control.

## References
- Aave V3 canonical `AaveOracle.sol`: https://github.com/aave/aave-v3-core/blob/master/contracts/misc/AaveOracle.sol
- Verified `PriceCapAdapterStable` ABI, constructor and dependencies: https://www.codeslaw.app/contracts/ethereum/0xb6557f02f0a5da7b9d3c2d979cc19e00e756f6da?tab=dependencies
- Aave V3 Address Book: https://github.com/aave-dao/aave-address-book
- Aave Horizon reserve and oracle addresses: https://github.com/aave-dao/aave-address-book/blob/main/src/AaveV3EthereumHorizon.sol
- Chainlink feed registry in Aave address book: https://github.com/aave-dao/aave-address-book/blob/main/src/ChainlinkEthereum.sol
- LlamaGuard NAV documentation: https://www.llamarisk.com/research/llamaguard-release
- LlamaGuard contracts: https://github.com/llama-risk/llamaguard-contracts
- Aave PriceCapAdapterBase: https://github.com/aave-dao/aave-price-feeds/blob/main/src/contracts/PriceCapAdapterBase.sol
- Aave PriceCapAdapterStable: https://github.com/aave-dao/aave-price-feeds/blob/main/src/contracts/PriceCapAdapterStable.sol
- Aave CLRatePriceCapAdapter: https://github.com/aave-dao/aave-price-feeds/blob/main/src/contracts/CLRatePriceCapAdapter.sol
- Aave EUSDePriceCapAdapter: https://github.com/aave-dao/aave-price-feeds/blob/main/src/contracts/lst-adapters/EUSDePriceCapAdapter.sol
- Aave RsETHPriceCapAdapter: https://github.com/aave-dao/aave-price-feeds/blob/main/src/contracts/lst-adapters/RsETHPriceCapAdapter.sol
- LlamaRisk Epoch 4 update (Dec 2, 2026): https://governance.aave.com/t/llamarisk-mid-term-update-epoch-4/26630
- ACRED 97,200-second heartbeat reference (secondary research dataset): https://github.com/TokenBrice/pharos-watch
- Workflow evidence: https://github.com/Amiru013/defi-lab/actions/runs/50544339323
- Evidence files: `artifacts/aave/aave_oracle_markets.csv`, `aave_oracle_reserve_sources.csv`, `aave_oracle_trace_run.json`.

## Limitations
This is a bounded set of nine Aave V3 deployments, not every Aave deployment or Aave V4 market. The first run did not resolve every custom adapter's underlying feeds. The updated tracer adds `latestAnswer` and LlamaGuard-style method probes; its output must be reviewed before treating source freshness or deviation guards as verified.
