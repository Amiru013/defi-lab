# Morpho sUSDS/USDT: Oracle and Vault Accounting Review

**Status:** High-priority research candidate; no confirmed ordinary-attacker exploit.  
**Scope:** Ethereum, Morpho Blue market, read-only source and on-chain inspection.  
**Review date:** 2026-12-19.

## 1. Executive summary

The Buff Phase-39 inventory ranked the Ethereum Morpho Blue **sUSDS/USDT** market first among the exported priority markets (risk-priority score **91.3/100**). The snapshot recorded approximately **$22.51M borrowed**, **$6.52M available liquidity**, and **96.5% LLTV**. The market ID is:

`0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`

The deployed oracle is:

`0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`

Buff's Sourcify resolution record identifies this oracle as an **exact match**, match ID `40858071`, verified 2026-07-10, with the contract `MorphoChainlinkOracleV2`. The exact deployed-source files are retained in the Buff part-2 source archive under:

`source_code/oracle_contracts/sourcify_v2/1_0x1c7dbd66df93594ba08af8e72c75ba2004d92f9c/`

The oracle uses an active ERC-4626 conversion path for sUSDS. However, the initial donation-manipulation hypothesis is **not supported** by the sUSDS implementation reviewed: `convertToAssets` is calculated from the savings accounting variables `chi` and `ssr`, not from the vault's raw underlying-token balance. A direct USDS donation therefore does not, by itself, change the share conversion rate used by the Morpho oracle.

The more relevant residual risks are:
- The Morpho oracle's Chainlink library rejects negative answers but does not independently check `updatedAt`, `answeredInRound`, round completeness, or a staleness threshold.
- The sUSDS conversion rate is governed through privileged savings-rate controls and an upgradeable UUPS proxy. This is a privileged governance dependency, not an ordinary-attacker control.
- The market's high LLTV and material debt make accurate, timely valuation important.

No live price manipulation, profitable attack, or ordinary-attacker exploit has been established.

## 2. Market and deployment identity

| Field | Value |
|---|---|
| Network | Ethereum |
| Chain ID | 1 |
| Protocol | Morpho Blue |
| Morpho Blue singleton | `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb` |
| Market ID | `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96` |
| Collateral | sUSDS |
| Loan asset | USDT |
| Oracle | `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C` |
| LLTV | 96.5% |
| Buff snapshot borrow | approximately $22.51M |
| Buff snapshot available liquidity | approximately $6.52M |
| Priority score | 91.3/100 |

These economic values are the dated Buff snapshot, not a claim about the latest block. The read-only script `scripts/inspect_morpho_susds_oracle.py` now re-reads the market parameters and market accounting at one pinned Ethereum block on each discovery run.

## 3. Oracle dependency path

The exact deployed oracle source is `MorphoChainlinkOracleV2`. Its pricing path is structurally:

`Morpho market -> MorphoChainlinkOracleV2.price()`

`price() -> BASE_VAULT.convertToAssets(BASE_VAULT_CONVERSION_SAMPLE)`

`price() -> BASE_FEED_1.latestRoundData()`

`price() -> QUOTE_FEED_1.latestRoundData()`

The Buff Round-2 evidence identifies:
- Base vault: `0xa3931d71877c0e7a3148cb7eb4463524fec27fbd` (sUSDS)
- Base vault underlying asset: `0xdc035d45d973e3ec169d2276ddab16f1e407384f` (USDS)
- Base conversion sample: `1e18`
- Base feed: `0xff30586cd0f29ed462364c7e81375fc0c71219b1` (USDS/USD)
- Quote feed: `0x533244d8b685a9ca031f06130b38d718c489e4c6` (USDT/USD)
- No quote vault and no second base/quote feed were identified in the Buff snapshot.

The oracle computes a composite price using the vault conversion and the configured feed answers. The current immutable configuration, feed rounds, vault rate, and reconstructed oracle price are re-read by the on-chain inspection script and saved to:
- `artifacts/morpho/susds_usdt_oracle_inspection.json`
- `artifacts/morpho/susds_usdt_oracle_inspection.csv`
- `reports/latest_morpho_susds_usdt_oracle_inspection.json`

## 4. Chainlink feed validation

The deployed `ChainlinkDataFeedLib` calls `latestRoundData()` and rejects a negative answer. It does **not** independently validate:
- `updatedAt` freshness,
- `answeredInRound >= roundId`,
- non-zero or complete rounds,
- a configured maximum staleness interval.

The feed contracts may have their own operational heartbeat and update rules, but those are external dependencies. A stale feed answer can therefore remain usable by this oracle unless the feed itself reverts or another layer prevents it. The inspection script records round ID, answer, `startedAt`, `updatedAt`, `answeredInRound`, feed decimals, description, and computed age for each non-zero feed.

This is a confirmed source-level limitation, not proof that either feed is currently stale.

### Quote-feed wrapper: CappedOracleFeed

The quote feed is not a direct Chainlink proxy. It is the immutable `CappedOracleFeed` wrapper at `0x533244d8b685a9ca031f06130b38d718c489e4c6`, whose immutable source is Chainlink USDT/USD `0x3E7d1eAB13ad0104d2750B8863b489D65364e32D` and whose `maxPrice` is `100000000` (8-decimal $1.00).

The wrapper:
- passes `roundId`, `startedAt`, `updatedAt`, and `answeredInRound` through from the underlying feed;
- clamps only the answer to `min(sourceAnswer, 1.00)`;
- intentionally omits `description()`, `version()`, and `getRoundData()`;
- has no admin or upgrade path, and no independent staleness/validity checks.

The previously observed `description()` call failure is therefore expected wrapper behavior, not evidence that the underlying feed is unavailable. The live inspection now verifies the wrapper's `source()`, `maxPrice()`, answer cap, and round-metadata passthrough.

### Feed freshness at the pinned live snapshot

At Ethereum block **26,667,054** (2026-12-19 21:18:35 UTC):

| Feed | Answer | Updated-at age | Published heartbeat | Status |
|---|---:|---:|---:|---|
| USDS/USD | 0.99995777 | 21,984 s | 86,400 s | Within published heartbeat |
| USDT/USD underlying | 0.99929757 | 22,296 s | 86,400 s | Within published heartbeat |

The wrapper cap was **not binding** at this snapshot because USDT/USD was below $1.00. The wrapper's round metadata matched the underlying USDT/USD feed. The cited heartbeat parameters are published feed references, not an on-chain guarantee; the Morpho oracle itself still has no explicit `updatedAt` check.

The ChainSecurity CappedOracleFeed review reported no findings in its reviewed scope, while explicitly treating freshness/validity checks as a responsibility of downstream consumers. The reviewed audit commit was `7a07072f00a5712ca33dc4fad269c816ed752aae` (solc 0.8.28). The Soter Labs deployment source is pinned at `84ea89464c2ca35dd8b52a6c913734f881a6a720`; its deployment report identifies a solc 0.8.34 build and runtime code hash `0xe50e638f7072ed6cc7ccd5684ebe3a70c1871fde40914565e6d377a97e25bf12`. The deployed wrapper's source and cap are immutable. This distinction matters: an audit of the wrapper does not supply the missing consumer-side freshness check in Morpho's oracle.

## 5. sUSDS vault accounting and donation hypothesis

The reviewed sUSDS implementation source is:

[Sky `SUsds.sol`, branch commit `dfc7f41cb7599afcb0f0eb1ddaadbf9dd4015dce`](https://github.com/sky-ecosystem/sdai/blob/dfc7f41cb7599afcb0f0eb1ddaadbf9dd4015dce/src/SUsds.sol)

The deployed proxy identified by public contract records is `0xa3931d71877c0e7a3148cb7eb4463524fec27fbd`; its expected implementation is `0x4e7991e5c547ce825bdeb665ee14a3274f9f61e0`. The live inspection checks the EIP-1967 implementation slot and the `wards(PauseProxy)` mapping rather than assuming these values remain unchanged.

Relevant accounting behavior:
- `convertToAssets(shares)` derives the conversion from `chi`, `ssr`, `rho`, and elapsed time.
- `totalAssets()` is derived from `convertToAssets(totalSupply())`.
- The conversion path does not use the raw USDS balance of the vault as its share-price numerator.
- `ssr` is constrained to be at least RAY and is changed through privileged `wards` authorization.
- `drip()` is permissionless and accrues the configured savings rate; it does not grant callers authority to set `ssr`.
- The implementation is UUPS-upgradeable, so implementation changes remain a privileged governance risk.

**Assessment:** Directly transferring/donating USDS to the sUSDS contract is not a supported way to change `convertToAssets` under the reviewed implementation. This rejects the simple donation-driven exchange-rate manipulation hypothesis. It does not rule out privileged governance actions, implementation upgrades, feed staleness, or unrelated accounting defects.

## 6. Live on-chain snapshot

The read-only inspection at Ethereum block **26,667,054** returned:
- total supply assets: **29,270,793.408972 USDT**;
- total borrow assets: **22,934,054.070089 USDT**;
- available cash: **6,336,739.338883 USDT**;
- utilization: **78.3513%**;
- oracle price: `1121093045811404644858383`;
- reconstructed oracle price: exactly the same raw value (zero integer difference);
- sUSDS conversion sample: `1.120352868924890038` USDS per share;
- `ssr` annualized from the live per-second factor: approximately **3.8%**;
- sUSDS EIP-1967 implementation: `0x4e7991e5c547ce825bdeb665ee14a3274f9f61e0`;
- `wards(PauseProxy)`: true.

The vault's raw USDS balance was approximately **666.15 USDS below** the view-computed `totalAssets()`. The snapshot's `rho` age was 180 seconds. This is consistent with interest accrued by the time-based `convertToAssets` view but not yet materialized by permissionless `drip()`; it is not evidence of a donation-driven price change or a confirmed insolvency.

The inspection is reproducible with `scripts/inspect_morpho_susds_oracle.py`; machine-readable output is stored in `artifacts/morpho/susds_usdt_oracle_inspection.json` and `.csv`.

## 7. Economic risk interpretation

The 96.5% LLTV leaves a narrow collateralization margin. The oracle price is a composite of:
1. sUSDS accounting conversion into USDS,
2. USDS/USD feed value,
3. USDT/USD feed value.

The sUSDS conversion is not directly donation-sensitive under the reviewed source. The remaining oracle-specific concern is the absence of independent freshness/round-completeness checks in the Morpho oracle wrapper. A stale but non-negative Chainlink answer could be consumed if the feed continues returning it.

A privileged change to `ssr` affects future accrual rather than directly allowing an ordinary user to set the share rate. A privileged UUPS upgrade could change accounting semantics, but this is outside the ordinary-attacker threat model unless an authorization failure is separately demonstrated.

## 7. Evidence classification

| Claim | Evidence class | Result |
|---|---|---|
| Market ID and oracle address | Buff on-chain/API reconciliation; live verification pending in latest run | Identified |
| Oracle source | Sourcify exact match in Buff evidence | Confirmed |
| ERC-4626 conversion path is active | Oracle immutable/source evidence | Confirmed |
| Oracle wrapper lacks independent Chainlink staleness and round checks | Exact source review | Confirmed |
| sUSDS direct donation changes `convertToAssets` | Exact vault source review | Not supported |
| sUSDS rate controls are privileged | Exact vault source review | Confirmed |
| sUSDS proxy implementation and current ward set | Live read-only inspection | Pending/current run output |
| Current feed staleness or exploitable price gap | Live feed rounds plus heartbeat analysis | Not established |
| Profitable ordinary-attacker exploit | Fork/economic validation | Not established |

## 8. Next verification steps

1. Confirm Morpho's on-chain `idToMarketParams` and market accounting at a pinned block.
2. Read the oracle's immutable vault/feed addresses and reconstruct `price()` from the exact current components.
3. Confirm sUSDS implementation slot, Pause Proxy ward status, `chi`, `ssr`, `rho`, and `convertToAssets(1e18)`.
4. Compare feed round timestamps and completeness with the feed's documented heartbeat and deviation settings.
5. Run a local-fork negative test showing that a direct USDS donation changes the vault token balance but does not change `convertToAssets` or the Morpho oracle price. No mainnet transaction is permitted.

## 9. References

- Buff Phase-39 report archive: `DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part1_reports.zip`
- Buff exact-source archive: `DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part2_source_code.zip`
- Buff source resolution: `analysis/oracle_reports/source_resolution.json` (oracle exact match, match ID 40858071)
- Deployed oracle source: `source_code/oracle_contracts/sourcify_v2/1_0x1c7dbd66df93594ba08af8e72c75ba2004d92f9c/sources/src/morpho-chainlink/MorphoChainlinkOracleV2.sol`
- Vault conversion helper: `.../sources/src/morpho-chainlink/libraries/VaultLib.sol`
- Chainlink helper: `.../sources/src/morpho-chainlink/libraries/ChainlinkDataFeedLib.sol`
- sUSDS implementation source: https://github.com/sky-ecosystem/sdai/blob/dfc7f41cb7599afcb0f0eb1ddaadbf9dd4015dce/src/SUsds.sol
- CappedOracleFeed source: https://github.com/soterlabs/capped-oracle-feed/blob/84ea89464c2ca35dd8b52a6c913734f881a6a720/src/CappedOracleFeed.sol
- CappedOracleFeed audit source: https://github.com/Steakhouse-Financial/steakhouse-oracles/blob/main/audits/2025-06-23-metaoracledeviationtimelock-cantina-managed-review.pdf
- Sky sUSDS documentation: https://docs.sky.money/
- Ethereum explorer proxy record: https://etherscan.io/address/0xa3931d71877c0e7a3148cb7eb4463524fec27fbd
- Morpho Blue singleton: https://etherscan.io/address/0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb
