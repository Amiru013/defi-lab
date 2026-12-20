# Phase 39 — Final Technical Report (Round 2 snapshot, part 2 of 2: sections 14 to 21)

## 14. Confirmed Findings (round 1)

- **F1** Aave V3 zero/negative price answer rejected when fallback is unset; positive answer passes without an oracle-level staleness check (fork tests 01-04; AaveOracle.sol lines 101-117, commit `86f4239f036fc63919038e353bdbc8d8121f8b4f`).
- **F2** At -50% WETH oracle answer on fork: HF 0.657668713099770726; seized 99.047619 WETH (~$77,532); ~$22,447 liquidator shortfall.
- **F3** Doubling WETH oracle answer increases borrow capacity from $26,830.51 to $153,640.13.
- **F4** Spark WETH/cbBTC feeds are composite across Chronicle, Chainlink and RedStone per descriptions.
- **F5** Aave V3 capped stablecoin wrappers are one-layer price sources with unrevealed underlying feeds.
- **F6** Morpho chain-specific singletons; 137/137 selected markets passed on-chain verification.
- **F7** One selected Morpho oracle contains ERC4626 `convertToAssets` selector (`0x48F7...`, wstETH/USDC Ethereum); exploitable impact unconfirmed in round 1.
- **F8** Compound V3 complete oracle traces for all 20 Comets.
- **F9** Aave V2 Polygon provider addresses have no code; 13 markets unverified.
- **F10** 16 records with implausible economic notional.
- **F11** Historical dataset: 559 relevant, 166 oracle/price-tagged incidents; keyword matching broad.

## 15. Unconfirmed Hypotheses (round 1)

U1 wstETH/USDC Morpho ERC4626 donation (later resolved: VAULT=0, dead code); U2 cbBTC/USDC Base custom oracle depeg (later: single Chainlink BTC/USD feed, Quote=1); U3 Aave capped wrappers stale/mis-cap; U4 Spark composite failure (later: median of three feeds, 90,000s age threshold); U5 outliers are indexer/decimals errors; U6 Save shared oracle fragility; U7 Jupiter hidden single-provider dependency; U8 high utilization amplifies liquidation shortfall.

## 16. Incomplete Investigations (round 1)

Oracle dependency incomplete for 8,449 records; Morpho on-chain coverage selected only (137 of 7,461); Aave V4, Fluid, Euler, Curve LlamaLend, Fraxlend, Marginfi not market-verified; full source/audit/governance review not done; no monitoring diff history; fork validation limited to Aave V3 Ethereum; attack-cost quantification missing; Kamino complete is configuration-level; discovery not exhaustive; Aave V2 Polygon status undetermined.

## 17. Failed Data Sources & Fallbacks

21 deduplicated transport/auth/404 events; 433 raw events. Sourcify 404 (8), Ankr auth/rate (2), Polygon RPC 401 (2), Solana public RPC 403 (2), dRPC BSC 408/500 (2), dRPC Base 429 (1), probe duplicates (4). Fallbacks: publicnode/drpc; official Solana APIs; GitHub AaveOracle source.

## 18. Coverage & Limitations

7 networks; 503 catalog protocols; 1,850 pools; 559 incidents; 9 protocols; 8,905 records; 8,892 verified; 3,708 active; 16 outliers; 425 P1 records; 443 complete dependencies; economic totals $38.53B supply / $20.67B borrow / $17.55B liquidity; 4 fork tests passed.

Limitations: coverage bounded by DefiLlama + nine official sources; Morpho permissionless with spam/dead markets (725 null state); Solana APIs vary; reference prices for 4 non-USD Compound Comets; historical incidents secondary; bytecode selectors heuristic; fork test single asset pair/protocol/block; monitoring baseline only; risk score is research priority; run built around 08:10 UTC before 10:45 UTC deadline.

## 19. Technical Recommendations

Immediate source-review priorities: Morpho wstETH/USDC oracle source; Morpho Base cbBTC/USDC oracle components; other top Morpho oracles (sUSDe/PYUSD, PT-reUSD/USDC, USDe/USDC, sUSDS/USDT, syrupUSDG/USDG, kBTC/PYUSD); Aave V3 capped wrappers; Spark composite feeds; Venus per-asset prices; Save/Solend oracle accounts; reconcile outliers; monitor Base liquidity concentration.

## 20. Complete References

Key contracts: Aave V3 Pool `0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2`, Aave V3 Oracle `0x54586bE62E3c3580375aE3723C145253060Ca0C2`, Aave V3 WETH source `0x5424384B256154046E9667ddfaaa5e550145215e`, Aave V3 USDC source `0x3f73F03aa83B2A48ed27E964eD0fDb590332095B`, Aave V3 USDT source `0x260326c220E469358846b187eE53328303Efe19C`, Aave V3 WBTC source `0xDaa4B74C6bAc4e25188e64ebc68DB5050b690cAc`, SparkLend Pool `0xC13e21B648A5Ee794902342038FF3aDAB66BE987`, SparkLend Oracle `0x8105f69D9C41644c6A0803fDA7D03Aa70996cFD9`, Spark WETH composite `0x2750e4CB635aF1FCCFB10C0eA54B5b5bfC2759b6`, Spark cbBTC composite `0x4219aA1A99f3fe90C2ACB97fCbc1204f6485B537`, Spark legacy `0x42a03F81dd8A1cEcD746dc262e4d1CD9fD39F777`, Aave V2 LendingPool `0x7d2768dE32b0b80b7a3454c06BdAc94A69DDc7A9`, Aave V2 Oracle `0xA50ba011c48153De246E5192C8f9258A2ba79Ca9`, Venus Comptroller `0xfD36E2c2a6789Db23113685031d7F16329158384`, Venus Oracle `0x6592b5DE802159F3E74B2486b091D11a8256ab8A`, Morpho singleton Ethereum/Base `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb`, Arbitrum `0x6c247b1F6182318877311737BaC0844bAa518F5e`, Optimism `0xce95AfbB8EA029495c66020883F87aaE8864AF92`, Polygon `0x1bF0c2541F820E775182832f06c0B7Fc27A25f67`, Aave V3 fallback `0x0000000000000000000000000000000000000000`.

---

## 21. Round-2 Addendum (2026-12-19, before 10:45 UTC deadline)

### 21.1 Source-resolved oracles (Sourcify v2 + read-only eth_call batch)
- **Morpho wstETH/USDC Ethereum oracle `0x48F7E36EB6B826B2dF4B2E630B62Cd25e89E40e2`** is a verified `ChainlinkOracle`. `VAULT() == 0`; the ERC4626/`convertToAssets` selector is dead code (`VaultLib.getAssets` returns 1 when vault is zero). `BASE_FEED_1 = 0x4F67e4d9BD67eFa28236013288737D39AeF48e79` (`WstETHPriceFeed`: wstETH/ETH = Chainlink `STETH / ETH` feed `0x86392dc19c0b719886221c78ab11eb8cf5c52812` x Lido wstETH `tokensPerStEth`) and `QUOTE_FEED_1 = 0x986b5e1e1755e3c2440e960477f25201b0a8bbd4` (Chainlink USDC/ETH). Donation/vault-exchange-rate manipulation does **not** propagate through this oracle. Dependency complete. `ChainlinkDataFeedLib.getPrice` checks `answer >= 0` only; no staleness/min/max check (source lines 22-28).
- **Morpho cbBTC/USDC Base oracle `0x663BECd10daE6C4A3Dcd89F1d76c1174199639B9`** is a verified `MorphoChainlinkOracleV2`: `BASE_FEED_1 = 0x64c911996D3c6aC71f9b455B1E8E7266Bcbd848F` (Chainlink `BTC / USD`, 8 decimals, aggregator `0xe5ec87a39445b8d5b751b116802a53c5ae7e9df1`), `QUOTE_FEED_1 = 0`, vaults = 0. Quote asset (USDC) is assumed $1 with no quote feed. Dependency complete; the -50% simulated BTC/USD feed drop moves oracle price ~50% (fork block 72,421,369).
- **sUSDS/USDT Morpho market `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`** oracle `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C` (verified `MorphoChainlinkOracleV2`), non-zero **BASE_VAULT**; `convertToAssets` is active. The one confirmed Morpho market in this pass where ERC4626 vault donation/exchange-rate manipulation **can** propagate to collateral price (risk score 91.3; borrow $22.5M; liquidity $6.5M; LLTV 96.5%).
- **Aave V3 wrappers**: 30 market overrides resolved. USDC/USDT/DAI use `PriceCapAdapterStable` with an underlying Chainlink-style `... / USD` feed and a price cap ($1.04 for USDC/USDT; `isCapped=false` now). WBTC uses verified `CLSynchronicityPriceAdapterPegToBase` with `WBTC / BTC` (`0xfdfd9c85ad200c506cf9e21f1fd8dd01932fbb23`) x `BTC / USD` (`0xb41e773f507f7a7ea890b1afb7d2b660c30c8b0a`). All marked dependency complete.
- **SparkLend**: verified `OracleAggregator` for WETH (`0x2750e4CB635aF1FCCFB10C0eA54B5b5bfC2759b6`) and cbBTC (`0x4219aA1A99f3fe90C2ACB97fCbc1204f6485B537`), each median of three resolved feeds: Chainlink + RedStone + Chronicle; age threshold 90,000s; per-oracle gas limit 500k. Spark legacy stablecoin oracle `0x42a03F81dd8A1cEcD746dc262e4d1CD9fD39F777` is verified `FixedPriceOracle` (`price = 100000000`, immutable $1.00, 8 decimals) - no depeg detection, staleness check, or fallback. 11/20 Spark markets dependency-complete; 9 exchange-rate oracles (sDAI, EZETH, WEETH, WSTETH, RETH, RSETH, etc.) remain incomplete.
- **Venus Core Pool (BSC)**: ResilientOracle proxy `0x6592b5DE802159F3E74B2486b091D11a8256ab8A` implementation `0x90d840f463c4e341e37b1d51b1ab16bc5b34865c` verified (exact match). `getOracle(asset, role)` and `tokenConfigs(asset)` resolve enabled MAIN/PIVOT/FALLBACK roles to per-asset feeds with max stale periods. 39/55 markets resolved; 16 newer/small markets remain incomplete.
- **Morpho**: 84/7,461 markets across resolved oracles now dependency-complete. 43 oracle probes remained unresolved (Sourcify 404 or no verified source, including sUSDe/PYUSD `0xE621...`, USDe/USDC Base `0xF4b1...`, syrupUSDC/PYUSD `0xc804...`), marked explicitly incomplete.
- **Database impact**: 607 complete (was 443; +164 markets), 8,298 incomplete by explicit marker.

### 21.2 Local fork tests (anvil; read-only on mainnet; MockFeed only on local fork)
Logs: `logs/forge_fork_eth_multi.log`, `logs/forge_fork_base_morpho.log`, `logs/forge_fork_bsc_venus.log`, `logs/forge_fork_aave.log`. 11/11 passed.
- **Ethereum fork block 26,663,690** (anvil port 8551): `ForkMorphoEthTest` 2/2 pass. Position: 1,000 wstETH collateral, 1,606,173 USDC borrow on market `0xb323495f...` 86% LLTV. WstETHPriceFeed halved -> oracle price 1.96677e27 -> 9.83386e26; HF 1.0526 -> 0.5263; bad-debt gap if closed at mocked price = 623,466.93 USDC; price drop to HF=1 = 5.00%; drop to bad debt = 18.30%. Zero feed answer accepted by `ChainlinkDataFeedLib`/`ChainlinkOracle`: `price() = 0` (no revert). `ForkSparkCompoundEthTest` 3/3 pass: (a) Spark WETH composite with 2 of 3 feeds halved -> median 1563.06 -> 783.25 (8d), Spark HF 1.124 -> 0.563; (b) only 1 of 3 feeds halved -> median stays 1562.10; (c) Compound III cUSDCv3 WETH feed halved -> `getPrice` 1566.69 -> 783.35 USD, illustrative 10 WETH / 55% LTV HF 1.60 -> 0.80, bad-debt gap 783.35 USDC.
- **Base fork block 72,421,369** (anvil port 8552): `ForkMorphoBaseTest` 1/1 pass. Position: 1,000 cbBTC collateral, 38,354,987 USDC borrow on market `0x9103c3b4...` 86% LLTV. BTC/USD halved -> oracle price 4.7004e38 -> 2.3502e38; HF 1.0526 -> 0.5263; bad-debt gap 14,900,269 USDC; drop to HF=1 5.00%, drop to bad debt 18.30%.
- **BSC fork block 140,237,845** (anvil port 8553): `ForkVenusTest` 1/1 pass. USDT ResilientOracle: baseline $0.99924; only MAIN feed mocked to $0.50 -> oracle returns $0.99906; all three feeds mocked to $0.50 -> oracle returns $0.50000, illustrative HF 1.25 -> 0.625.
- Original Aave V3 Ethereum tests 4/4 pass.
- File: `source_code/tests/fork_aave/test/ForkMulti.t.sol` (+ `test/ForkAave.t.sol`).

### 21.3 Economic estimates and confirmations versus hypotheses
- **Confirmed**: wstETH/USDC `0x48F7...` and cbBTC/USDC Base `0x663B...` donation/vault manipulation does NOT reach collateral price (`VAULT=0`); source-level staleness checks absent in Morpho `ChainlinkDataFeedLib` and Aave V3 oracle wrappers; Aave WBTC adapter exposes both WBTC/BTC and BTC/USD; Spark WETH composite tolerates one of three feeds dropping; Venus ResilientOracle rejects a lone MAIN feed drop and uses fallback until all feeds move; fixed $1 Spark stablecoin oracle cannot react to depeg.
- **Hypothesis requiring more work**: sUSDS/USDT active ERC4626 vault conversion (confirmed active by `VAULT != 0` + `convertToAssets` getter); unresolved high-borrow Morpho markets (`sUSDe/PYUSD` $47.1M, `USDe/USDC base` $204.9M, `syrupUSDC/PYUSD` $45.2M, `wFalconX/USDC` $34.3M, `USDe/PYUSD` $34.0M, `USD3/USDC` $22.9M) remain incomplete because Sourcify has no source.
- **Priority candidates after round 2**: (1) Morpho `sUSDS/USDT` `0x26b178d4...` vault_rate, score 91.3, borrow $22.5M, availability $6.5M, LLTV 96.5%; (2) Morpho `sUSDe/PYUSD` `0x90ef0c5a...` score 86.3, borrow $47.1M, availability $5.1M; (3) Morpho Base `USDe/USDC` `0x54cf9be5...` score 85.7, borrow $204.9M, availability $28.9M; (4) Morpho `syrupUSDC/PYUSD` `0xc9629945...` score 83.2, borrow $45.2M, availability $5.0M.
- **Remaining gaps**: (a) no automated DEX pool liquidity/capital-to-deviate calculation for wstETH/ETH or BTC/USD feeds; fork tests use MockFeed; (b) 43 Morpho oracles and 9 Spark exchange-rate oracles plus 16 Venus small markets, 72 Aave-V3 and most Solana/Aave-V2/Morpho markets remain incomplete; (c) Compound Comet position creation/borrow reverted on fork; (d) monitoring round-2 diff and audit/proxy history updates were not completed before the deadline.
