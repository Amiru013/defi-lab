# Buff Phase-39 Baseline: Inventory, Priority and Data-Quality Review

**Source archives**
- `DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part1_reports.zip`
- `DeFi_Intelligence_Oracle_Risk_Research_2026_12_19_part2_source_code.zip`

The report archive was materialized from the ChatGPT Library and its SQLite database was queried directly. The baseline below is a dated snapshot, not a live network state.

## 1. Inventory

| Metric | Baseline |
|---|---:|
| Protocol catalog entries | 503 |
| Markets | 8,905 |
| Verified markets | 8,892 |
| Unverified markets | 13 |
| Active markets | 3,708 |
| Oracle dependency marked complete | 607 |
| Oracle dependency marked incomplete | 8,298 |
| Risk tier P1 | 380 |
| Risk tier P2 | 1,447 |
| Risk tier P3 | 6,875 |
| Risk tier P4 | 203 |

The aggregate portfolio snapshot after anomaly removal recorded approximately **$38.53B supply**, **$20.67B borrow**, and **$17.55B available liquidity**. These are portfolio aggregates, not sums independently revalidated in this continuation.

The 503-entry protocol catalog is broader than the market inventory: only nine protocol names appear in the market table. The other catalog entries are discovery candidates and must not be described as fully verified deployments.

## 2. Network distribution

| Network | Market rows |
|---|---:|
| Base | 4,544 |
| Ethereum | 2,077 |
| Solana | 1,151 |
| Polygon | 735 |
| Arbitrum | 300 |
| BNB Chain | 63 |
| Optimism | 35 |

The distribution is highly concentrated in Morpho API market rows on Base and Ethereum. It does not prove complete coverage of any network.

## 3. Verification-source distribution

| Verification status | Rows |
|---|---:|
| Morpho official API | 7,324 |
| Save/Solend official API | 754 |
| Kamino official API | 306 |
| On-chain verified | 280 |
| On-chain verified with params and oracle price | 137 |
| Jupiter official API | 91 |
| Unverified | 13 |

The counts above are mutually exclusive values from the Buff database's `verification_status` field. API discovery is not equivalent to independent on-chain verification.

## 4. Highest-priority markets in the exported shortlist

The `reports/priority_markets.csv` file contains the top 150 shortlisted P1 markets; it is not the full set of all 380 P1 rows.

| Rank | Market | Network | Score | Borrow USD | Available liquidity USD | LLTV |
|---:|---|---|---:|---:|---:|---:|
| 1 | sUSDS/USDT | Ethereum | 91.3 | 22.51M | 6.52M | 96.5% |
| 2 | sUSDe/PYUSD | Ethereum | 86.3 | 47.05M | 5.08M | 91.5% |
| 3 | USDe/USDC | Base | 85.7 | 204.86M | 28.90M | 91.5% |
| 4 | syrupUSDC/PYUSD | Ethereum | 83.2 | 45.18M | 5.03M | 91.5% |
| 5 | wFalconX/USDC | Ethereum | 82.8 | 34.35M | 3.75M | 91.5% |
| 6 | USDe/PYUSD | Ethereum | 82.8 | 33.99M | 3.64M | 91.5% |
| 7 | USD3/USDC | Ethereum | 82.1 | 22.87M | 2.52M | 91.5% |
| 8 | sUSN/USDC | Base | 82.0 | 3.85M | 0.516M | 91.5% |
| 9 | VVV/USDC | Base | 81.9 | 6.84M | 0.260M | 77.0% |
| 10 | PST/USDC | Ethereum | 81.6 | 17.29M | 1.87M | 86.0% |
| 11 | mF-ONE/USDC | Ethereum | 81.5 | 16.00M | 1.76M | 91.5% |
| 12 | PRIME/USDC | Base | 81.5 | 15.59M | 1.47M | 91.5% |

These scores are investigation-priority scores, not exploit probabilities.

## 5. Oracle-dependency data-quality issue

The Buff database's normalized graph tables do not always contain the full dependency chain implied by the raw evidence.

Example: Morpho sUSDS/USDT:
- `markets.oracle_dependency_complete` is set to true.
- `oracle_dependencies` records only one layer and the oracle as the terminal address.
- `oracle_nodes` contains the oracle node but omits the sUSDS vault and its feed nodes.
- The raw `underlying_price_sources` and `extras_json` fields do contain the vault and feed details.

Therefore the boolean `oracle_dependency_complete` must be interpreted according to Buff's own resolution criteria, not as proof that the normalized node/edge graph is complete. A second-generation graph builder is needed to reconstruct market -> oracle -> vault/feed -> underlying asset/aggregator edges and to mark unresolved branches explicitly.

## 6. Priority follow-up

1. Complete on-chain immutable and live-feed verification for sUSDS/USDT. The direct-donation hypothesis has been rejected by the reviewed sUSDS accounting source; the remaining focus is Chainlink freshness and privileged rate/upgrade controls.
2. Investigate the Base USDe/USDC market (approximately $204.86M borrow in the Buff snapshot) and its shared custom oracle `0xF4b17C...`.
3. Investigate sUSDe/PYUSD and syrupUSDC/PYUSD custom oracles, where the Buff dependency chain remains incomplete.
4. Reconcile the top-150 shortlist against all P1 rows and current on-chain market states.
5. Build and validate the second-generation dependency graph before treating the 607 complete flag as full transitive dependency coverage.

## 7. Persistence note

The original Buff ZIP archives remain in the ChatGPT Library. The current GitHub Actions SQLite checkpoint is maintained independently from the Buff database. The importer `scripts/import_buff_baseline.py` is intended to merge the Buff tables under a `buff_*` namespace when the source ZIP is supplied to the workflow workspace; it will not overwrite the live-discovery tables.
