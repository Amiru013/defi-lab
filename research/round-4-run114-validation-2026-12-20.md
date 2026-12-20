# Round 4 — Run 114 Evidence Review

**Research date:** 2026-12-20  
**Repository:** https://github.com/Amiru013/defi-lab  
**Latest workflow:** [Run 114](https://github.com/Amiru013/defi-lab/actions/runs/50615216449), success  
**Artifact:** defi-intelligence-discovery, 29,406,314 bytes, artifact ID 17362531113  
**Method:** read-only public RPC/API reads, local/offline calculations and eth_call simulations. No public-network transactions or state-changing calls were submitted.

This report supersedes the stale automation-status and executive-summary paragraphs at the top of Round 3. Round 3's detailed sections remain historical snapshots unless explicitly updated below.

## Executive summary

Run 114 completed successfully. Its job executed the cross-network discovery pipeline, persisted snapshots and uploaded the evidence artifact. The key current results are:

1. **Aave SVR rollback coverage (Run 114 scope):** 51 reserve assets across Ethereum Core, Base and Arbitrum; Ethereum Lido was not yet included. Guardian-call simulations: 29 success, 22 actual reverts, zero RPC-unavailable classifications. Revert classes: 14 Aave Oracle ACL denials, four NoCachedOracle and four UnknownOracle. The 14 ACL denials are all Ethereum Core. UnknownOracle occurs for eBTC and LBTC on Ethereum and FRAX and LUSD on Arbitrum. The separate Ethereum Lido steward has now been added to the scanner; its expanded result is pending Run 117.
2. **Feed registry:** 87 deduplicated Aave/Compound feed records from 88 observation rows. Exact Chainlink Reference Data Directory proxy matches: 52. Heartbeat and deviation parameters were resolved for 55 records. Twelve official SVR variants were identified, but only three had independently sourced parameters. Thirty-five records remain without an exact proxy match; these must stay unresolved rather than inheriting parameters from a nearby feed.
3. **DualAggregator metadata:** 10 instances identified, four Ethereum constructor payloads decoded and six Base/Arbitrum instances unresolved. All four decoded instances use a 30-second cutoff and 20 maximum sync iterations. Do not generalize this configuration to the six unresolved deployments.
4. **Morpho Base USDe/USDC:** block 72,867,934; debt about $214.087M, supply about $243.070M, cash about $28.983M, utilization 88.076%, LLTV 91.5%. Primary price is 1.0; backup price is 0.99997658; on-chain deviation is about 0.0023421% versus a 0.5% threshold. No active challenge was observed. Both legs omit the USDC/USD denominator, which is a structural peg assumption, not a demonstrated exploit.
5. **Kamino Scope:** 307 configured reserves; 306 price and mapping traces independently verified. There are 43 cached/live status mismatches, eight of those with the reserve stale flag, and 19 reserve age-check failures. All 43 mismatches pass the live Borrow and Liquidation model checks, but this does not prove an on-chain refresh transaction would succeed or that an attacker controls a source. Eight configured TWAP chains have validation disabled because their divergence threshold is zero.
6. **Kamino obligations:** 101,633 SOL/BTC-market obligations decoded with no owner mismatch; 48,609 have active debt. Only eight active-debt accounts pass the conservative 5,000-slot freshness gate, and none has eligible floor collateral. No fresh account-level depeg/bad-debt cohort is established. In Plume Vaults, all 39 active-debt obligations are stale by the same conservative gate.

No profitable exploit, attacker-controlled price path, or realized protocol loss has been established.

## Workflow status

- [Run 114](https://github.com/Amiru013/defi-lab/actions/runs/50615216449): **success**; job and all listed steps completed.
- [Run 113](https://github.com/Amiru013/defi-lab/actions/runs/50614865645): **success**.
- [Run 111](https://github.com/Amiru013/defi-lab/actions/runs/50614290319): **success**.
- Run 112 and Run 110 were cancelled as superseded.
- Run 114 artifact contains 104 files, including Aave, Compound, Morpho, oracle registry, Kamino/Solana evidence and the SQLite checkpoint.

## 1. Aave SVR rollback coverage

The latest coverage artifact records three chains and 51 SVR-related assets:

| Chain | Related assets | Configured + cached | Guardian simulation success | Reverted |
|---|---:|---:|---:|---:|
| Ethereum Core (Lido excluded) | 20 | 16 | 0 | 20 |
| Base | 14 | 14 | 14 | 0 |
| Arbitrum | 17 | 17 | 15 | 2 |
| **Total** | **51** | **47** | **29** | **22** |

The 22 reverts have three distinct causes. **Fourteen Ethereum Core assets hit an Aave Oracle ACL denial:** the Guardian caller passes the Steward's onlyGuardian gate, but the Steward contract itself is neither AssetListingAdmin nor PoolAdmin, so the downstream AaveOracle.setAssetSources call reverts with Aave error code 5. This is confirmed by the on-chain role reads and the AaveOracle source. The error is not a Guardian-caller failure.

Aave governance proposal #461, executed on 2026-03-28, explicitly removed AssetListingAdmin from the Ethereum Core and Ethereum Lido SVR stewards after describing their activation work as complete. That permission removal conflicts with the Steward's documented Guardian rollback path, because disableSvrOracle still calls AaveOracle.setAssetSources, which requires AssetListingAdmin or PoolAdmin. The current Ethereum Core steward role reads are both false. This is a **confirmed operational rollback blocker at the captured state**, not evidence of price manipulation or realized loss.

The 14 ACL-blocked Ethereum Core reserve rows represent approximately $14.459B supplied, $5.349B borrowed (one reserve row has no borrow metric), and $8.936B available liquidity in the captured reserve snapshot. Seven of the 14 are collateral-enabled, representing about $10.952B supplied and $2.961B borrowed. These are reserve-level metrics, not account-level collateral exposure or potential loss.

The four NoCachedOracle cases are cirBTC, BTC.b, FBTC and ezETH. The first three use the BTC/USD SVR feed directly; ezETH is an adapter dependency on ETH/USD SVR. Their Steward cache is zero, so disableSvrOracle stops before reaching AaveOracle and cannot restore a previous source. cirBTC is the only one of these four currently collateral-enabled in the captured reserve metrics (about $5.79M supplied); the other three are frozen/non-collateral at the snapshot.

The four UnknownOracle cases are eBTC and LBTC on Ethereum, plus FRAX and LUSD on Arbitrum. In each case the current Aave Oracle source differs from the Steward's configured SVR source. The contract deliberately refuses to overwrite an unexpected current source; this is a protective guard, not an ACL failure.

The scanner writes rollback_failure_class per asset and now also adds per-chain and global failure-class totals. It has been extended to enumerate each independent Steward/PoolAddressesProvider pair, including the previously omitted Ethereum Lido steward (0x84f2C90f2D66E700baA4CF3cbF66bE7D8f21Bd87). Run 117 will establish the updated Lido coverage and revised totals.

## 2. Chainlink feed configuration registry

The registry successfully fetched all six configured network directory files (Ethereum, Optimism, Polygon, Arbitrum, BNB Chain and Base). Exact proxy matching produced 52 matches from 87 deduplicated records. Heartbeat and deviation were both resolved for 55 records; 35 remain unmatched. Twelve SVR variants were identified, while only three variants have parameters independently resolved. Directory metadata is not proof of the configuration of arbitrary adapters or wrappers; exact proxy identity is required.

## 3. DualAggregator constructor metadata

The latest artifact reports 10 candidate instances: four Ethereum instances decoded with cutoff_time_seconds=30 and max_sync_iterations=20; six Base/Arbitrum instances remain unresolved because explorer APIs returned 403/NOTOK responses. The unresolved instances must not inherit the four decoded instances' settings. Continue with verified explorer metadata, Blockscout/Etherscan V2 fallbacks, and explicit source/bytecode verification. If the explorer does not expose verified constructor arguments, preserve the unresolved status rather than guessing.

## 4. Morpho Base USDe/USDC MetaOracle

- Market ID: 0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354.
- Snapshot: Base block 72,867,934.
- Debt: 214,087,350.386711 USDC; supply: 243,069,956.062149 USDC; cash: 28,982,605.675438 USDC.
- Utilization: 88.076434%; LLTV: 91.5%.
- Primary: 1.0; backup: 0.99997658; on-chain getDeviation(): 0.00234205485%; configured threshold: 0.5%.
- isChallenged=false; no active challenge or healing state was observed.
- The backup getter graph identifies a USDe/USD feed and no USDC/USD feed; the primary is fixed at 1.0. Both legs therefore omit the USDC/USD denominator.
- Public Morpho market-history collateral snapshot: 254.673M collateral tokens; approximate USD value $254.646M using a sampled current token price. The history index was two blocks ahead of the RPC snapshot; this is not a block-atomic historical USD valuation.

Verdict: a structural assumption about USDC/USD is confirmed; no live challenge, manipulation route, or profitable attack is confirmed.

## 5. Kamino / Scope and obligations

Run 114's Scope trace:

- 307 reserves with Scope configuration; 306 verified price chains and 306 verified mapping chains.
- 1,953 entry-detail rows, 706 entry-tree rows and 84 unique mapping identifiers.
- 43 cached/live status mismatches; all 43 have stored price_status=0, all 43 pass live Borrow and Liquidation model checks, and eight have a stale reserve flag.
- 19 reserve age-check failures; 44 price-usage-blocked reserves.
- 270 reserves have TWAP validation enabled; eight have a configured TWAP chain but zero divergence threshold, disabling the comparison branch.
- One OraclePrices account decode failure remains documented as a discriminator/size mismatch; the other 306 verified traces remain intact.

The SOL/BTC market snapshot is approximately $565.50M supply, $246.83M borrow, $318.70M raw liquidity and $17.88M cap-aware borrowable liquidity. The cap-aware figure is not the same as obligation-specific borrowing capacity.

The SOL/BTC obligation snapshot decoded 101,633 accounts, including 48,609 active-debt obligations. Eight active-debt obligations passed the conservative freshness gate; none had eligible floor collateral. Of 5,433 stored liquidatable obligations, none passed the freshness gate. Plume Vaults had 60 decoded obligations and 39 active-debt accounts, all stale under this research gate. These results do not support a current depeg loss estimate.

## 6. Follow-up priorities

1. **Aave SVR:** resolve the Ethereum Core and Lido role-removal design conflict with the Guardian rollback promise; assess whether to regrant AssetListingAdmin or implement a narrower rollback-only path. Investigate the four NoCachedOracle cases and preserve UnknownOracle as a separate protective condition. Re-run coverage for all steward/pool pairs.
2. **DualAggregator:** resolve six Base/Arbitrum constructor configurations; compare cutoff/sync settings against secondary proxy identity and observed round behavior.
3. **Feed registry:** investigate 35 unmatched records and 9 of 12 SVR variants without independently sourced parameters. Never infer heartbeat from observed age.
4. **Kamino:** prioritize the eight TWAP-disabled reserves and exact feed/source linkage; separately refresh/reconcile obligation snapshots before any economic loss calculation.
5. **Morpho Base:** validate the stablecoin denominator assumption against current source/upgrade authority and historical oracle configuration, without treating the small observed deviation as an exploit.

## External source references

- BGD Labs, SvrOracleSteward source: https://github.com/bgd-labs/aave-stewards/blob/main/src/risk/SvrOracleSteward.sol
- Aave, AaveOracle source (setAssetSources role guard): https://github.com/aave-dao/aave-v3-origin/blob/main/src/contracts/misc/AaveOracle.sol
- Aave, Aave V3 error code 5 (CALLER_NOT_ASSET_LISTING_OR_POOL_ADMIN): https://github.com/aave/aave-v3-core/blob/master/contracts/protocol/libraries/helpers/Errors.sol
- Aave governance proposal 461, removal of Ethereum Core and Lido Steward AssetListingAdmin roles: https://app.kvorum.watch/daos/aave/proposals/aave_governance_v3/461
- Aave governance proposal 274, initial Ethereum SVR activation and Steward role grant: https://app.kvorum.watch/daos/aave/proposals/aave_governance_v3/274
- Aave governance proposal 318, FBTC and SVR BTC/USD feed: https://app.kvorum.watch/daos/aave/proposals/aave_governance_v3/318
- Aave governance proposal 463, BTC.b and SVR BTC/USD feed: https://app.kvorum.watch/daos/aave/proposals/aave_governance_v3/463
- Aave governance proposal 539, cirBTC and SVR BTC/USD feed: https://app.aave.com/governance/v3/proposal/?proposalId=539
- Aave ACL Manager documentation: https://aave.com/docs/aave-v3/smart-contracts/acl-manager

## Evidence paths in Run 114 artifact

- artifacts/aave/aave_svr_steward_asset_coverage.json and .csv
- artifacts/aave/aave_dual_aggregator_constructor_args.json
- artifacts/oracles/feed_configuration_registry.json and .csv
- artifacts/morpho/usde_usdc_base_metaoracle_inspection.json
- artifacts/solana/kamino_scope_oracle_trace_run.json
- artifacts/solana/kamino_scope_cached_live_mismatches_2026-12-20.json
- artifacts/solana/kamino_obligations_snapshot.json
- artifacts/solana/plume_vaults/kamino_obligations_snapshot.json
