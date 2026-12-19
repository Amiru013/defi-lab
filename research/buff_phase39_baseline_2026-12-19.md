# Buff Phase 39 Baseline Reconciliation — 2026-12-19

## Provenance and integrity

The two Buff deliverables were re-opened from the ChatGPT Library and inspected as ZIP archives.

| Archive | Files | Size | SHA-256 |
|---|---:|---:|---|
| DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part1_reports.zip | 59 | 11,698,607 bytes | 1a8079b48fa7cb807ea86449f2de01230b9f3f5e545a4be648fad8e6aca7ca2c |
| DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part2_source_code.zip | 2,426 | 9,050,593 bytes | 2d02ceb4b85e0a96584785b52defe93c8534f02b1b572cdabf4d51208b4933a6 |

Part 1 contains the 8,905-row market CSV, SQLite database, oracle classifications, source failures, fork evidence, monitoring snapshots, Solana raw API captures and reports. Part 2 contains 2,426 source files: 2,292 Solidity, 14 Python, 118 JSON, one TOML and one compiled Python cache file.

The package-wide SHA256SUMS.txt lists 2,484 paths across both parts. All 2,484 paths were present and checked; 2,483 hashes matched. The sole mismatch is the hash entry for ZIP_SHA256.txt itself. This is recorded as a packaging-manifest inconsistency, not evidence that the underlying source files were altered.

## Canonical dataset counts

The SQLite database and reports/coverage_report.csv are treated as the authoritative Round-2 data sources. The final report and executive summary contain stale Round-1 oracle-completeness figures; see the reconciliation below.

| Metric | Canonical value |
|---|---:|
| Protocol catalog entries | 503 |
| Lending/CDP market records | 8,905 |
| Verified market records | 8,892 |
| Direct on-chain verified records | 417 |
| Official-API verified records | 8,475 |
| Unverified records | 13 |
| Active verified markets | 3,708 |
| Economic outlier records retained but excluded from headline totals | 16 |
| Oracle dependency complete (SQLite) | 607 |
| Oracle dependency incomplete among verified records | 8,285 |
| Oracle dependency incomplete including the 13 unverified records | 8,298 |
| Oracle nodes | 446 |
| Historical incident records | 559 |
| Yield/pool discovery candidates | 1,850 |

After excluding the 16 anomalous records, the nine market-verified protocols reported $38.531B supply, $20.669B borrow and $17.554B available liquidity. These are not a claim about all DeFi lending TVL.

## Oracle-completeness reconciliation

There is a material stale-summary inconsistency in the Buff package:

- reports/executive_summary.md, reports/final_report.md and README.md state 443 complete / 8,449 incomplete among 8,892 verified records.
- The SQLite markets and oracle_dependencies tables each count 607 complete.
- reports/coverage_report.csv also reports 607 complete in its ALL row, and its per-network counts sum to 607.

The per-network complete counts in the coverage CSV are Ethereum 122, Arbitrum 17, Base 29, Optimism 12, BNB Chain 46, Polygon 16 and Solana 365. These sum to 607.

**Canonical Round-2 interpretation:** 607 / 8,892 verified records are complete (6.83%); 8,285 verified records remain incomplete. The 443 / 8,449 figures are stale and must not be used in new reporting.

The database's complete dependencies by protocol are:

| Protocol | Market rows | Complete oracle dependencies | Incomplete rows |
|---|---:|---:|---:|
| Morpho Blue | 7,461 | 84 | 7,377 |
| Save/Solend | 754 | 0 | 754 |
| Kamino Lend | 306 | 306 | 0 |
| Aave V3 | 148 | 76 | 72 |
| Jupiter Lend | 91 | 59 | 32 |
| Venus Core | 55 | 39 | 16 |
| Aave V2 | 50 | 12 | 38 |
| SparkLend | 20 | 11 | 9 |
| Compound V3 | 20 | 20 | 0 |
| **Total** | **8,905** | **607** | **8,298** |

The 13 unverified Aave V2 Polygon rows are included in the 38 incomplete Aave V2 rows. Among verified Aave V2 rows, 25 are incomplete.

## Network coverage from coverage_report.csv

| Network | Chain ID | Market records | Verified | On-chain verified | Active verified | Outliers | Oracle complete | Oracle incomplete | Economic supply | Economic borrow | Economic liquidity |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ethereum | 1 | 2,077 | 2,077 | 211 | 1,631 | 6 | 122 | 1,955 | $26.636B | $12.165B | $14.408B |
| Arbitrum | 42161 | 300 | 300 | 30 | 191 | 2 | 17 | 283 | $1.075B | $0.637B | $0.391B |
| Base | 8453 | 4,544 | 4,544 | 72 | 604 | 6 | 29 | 4,515 | $6.696B | $6.127B | $0.570B |
| Optimism | 10 | 35 | 35 | 18 | 32 | 0 | 12 | 23 | $55.2M | $24.1M | $31.3M |
| BNB Chain | 56 | 63 | 63 | 63 | 60 | 1 | 46 | 17 | $1.171B | $244.6M | $926.6M |
| Polygon | 137 | 735 | 722 | 23 | 354 | 0 | 16 | 706 | $127.2M | $37.8M | $89.6M |
| Solana | — | 1,151 | 1,151 | 0 | 836 | 1 | 365 | 786 | $2.771B | $1.434B | $1.137B |
| **ALL** | — | **8,905** | **8,892** | **417** | **3,708** | **16** | **607** | **8,285** | **$38.531B** | **$20.669B** | **$17.554B** |

The ALL-row incomplete count excludes the 13 unverified records; the raw SQLite count of rows with oracle_dependency_complete=0 is 8,298.

## Priority markets from priority_markets.csv

The following are Buff's highest-ranked economically coherent markets in its 2026-12-19 snapshot. Scores are research priorities, not exploit probabilities. These are historical snapshot values, not live quotes.

| Rank | Network / Market | Oracle | Supply | Borrow | Available liquidity | Utilization | LLTV | Score | Dependency |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | Ethereum Morpho sUSDS/USDT | 0x1C7DBd66...4d92F9C | $29.03M | $22.51M | $6.52M | 77.53% | 96.5% | 91.3 | Complete; ERC4626 convertToAssets active |
| 2 | Ethereum Morpho sUSDe/PYUSD | 0xE6212D05...724F9E7E | $52.14M | $47.05M | $5.09M | 90.24% | 91.5% | 86.3 | Incomplete custom oracle |
| 3 | Base Morpho USDe/USDC | 0xF4b17C79...54A39A47 | $233.76M | $204.86M | $28.90M | 87.64% | 91.5% | 85.7 | Incomplete custom oracle |
| 4 | Ethereum Morpho syrupUSDC/PYUSD | 0xc8043d24...c827039 | $50.22M | $45.19M | $5.03M | 89.98% | 91.5% | 83.2 | Incomplete custom oracle |
| 5 | Ethereum Morpho wFalconX/USDC | 0x52eA2C12...206493Fc | $38.11M | $34.35M | $3.76M | 90.14% | 91.5% | 82.8 | Incomplete custom oracle |
| 6 | Ethereum Morpho USDe/PYUSD | 0x5AC5FE8A...2BeEC8d7 | $37.64M | $34.00M | $3.64M | 90.32% | 91.5% | 82.8 | Incomplete custom oracle |
| 7 | Ethereum Morpho USD3/USDC | 0x68b4c2B2...4f029C06 | $25.40M | $22.87M | $2.53M | 90.05% | 91.5% | 82.1 | Incomplete custom oracle |
| 8 | Base Morpho sUSN/USDC | 0x29cde719...2c91a6cB | $4.37M | $3.85M | $0.52M | 88.17% | 91.5% | 82.0 | Incomplete custom oracle |
| 9 | Base Morpho VVV/USDC | 0xFc48e69A...182A1ED9 | $7.10M | $6.84M | $0.26M | 96.33% | 77.0% | 81.9 | Incomplete custom oracle |
| 10 | Ethereum Morpho PST/USDC | 0xa5657B40...aFEC8ac0 | $19.16M | $17.29M | $1.87M | 90.24% | 86.0% | 81.6 | Incomplete custom oracle |

The sUSDS/USDT market is the strongest next source-review target because the Buff snapshot confirms its MorphoChainlinkOracleV2 vault path is active (VAULT != 0) and the oracle's convertToAssets path is used. It is not a confirmed exploit. The next required work is to quantify vault NAV mechanics, donation sensitivity, actual redeemable liquidity, market borrowability and net economic cost on a local fork.

## Historical and fork evidence caveats

- The incident dataset has 559 relevant records and 166 oracle/price-tagged records. It is keyword-matched triage, not proof that each incident affected the named protocol.
- The Aave V3 fork test suite reported 4/4 PASS on a local Anvil fork. Its price changes were mocked locally; they do not prove an attacker can change a production oracle.
- The report itself states that Morpho, Venus, Spark, Compound and Solana were not all given full local fork validation. Keep static review, on-chain verification, API verification and fork simulation as distinct evidence classes.

## Current repository continuation

New collectors added after the Buff snapshot:
- scripts/discover_morpho_blue_markets.py: official Morpho Blue Read API market pagination plus bounded dynamic state/liquidity checks. The Buff sUSDS/USDT market is explicitly prioritized for enrichment.
- scripts/discover_aave_v3_markets.py: official AaveKit GraphQL market/reserve inventory, including borrowing-state and cap flags.
- scripts/verify_aave_v3_markets_onchain.py: direct Pool code and getReservesList() comparison through public RPC.
- scripts/discover_solana_lending_candidates.py and scripts/verify_kamino_markets_onchain.py: Kamino market listing and owner checks, plus Save and marginfi program probes.
- scripts/enrich_kamino_markets.py: full batch reserve stats, cap-aware liquidity, collateral/borrow pairs, Scope price/TWAP chains and reserve-owner checks.

The original Buff ZIPs remain archived in the ChatGPT Library; they have not been copied wholesale into this GitHub repository. The canonical source snapshot is the pair of archives named above and their SHA-256 values.
