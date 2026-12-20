# for gpt — Phase 39 research data for review

This folder holds Phase 39 material (DeFi lending-market oracle risk research, read-only, mainnet untouched, fork tests local only) so it can be reviewed directly in the repository without Telegram.

## Contents

### round2/ (all data produced in round 2, 2026-12-19)

Snapshots and reports from the second research round (the one that closed 607 oracle dependencies and ran 11 fork tests):

- `round2/README.md` — what the round 2 package contained and how it was built
- `round2/ZIP_SHA256.txt` — SHA-256 of the original round 2 ZIP (c42f667aa548ae43748db6c52055b4afeab5459b63d917fbda94c603dd53e21b)
- `round2/reports/final_report_part1_sections1-13.md` — round 2 technical report, sections 1-13 (inventory, coverage, oracle maps, liquidity, outliers, ranking)
- `round2/reports/final_report_part2_sections14-21.md` — round 2 technical report, sections 14-21, including the full Round-2 Addendum: source-resolved oracles (Morpho, Aave wrappers, Spark composite, Venus resilient, Morpho 84 complete + 43 unresolved) and all 11 fork test results
- `round2/reports/executive_summary.md` — Persian executive summary including the round 2 update
- `round2/reports/coverage_report.csv` — network coverage and verified/economic totals
- `round2/reports/historical_exposure.csv` — protocol exposure to historical incidents (DefiLlama hacks)
- `round2/analysis/fork_validation/fork_validation_results.json` — round 1 fork tests (Aave V3, 4 tests)
- `round2/analysis/fork_validation/fork_validation_round2.json` — round 2 fork tests (7 new tests, 11/11 pass, fork blocks)
- `round2/analysis/oracle_reports/code_review_notes.json` — AaveOracle source review notes and bytecode selector notes
- `round2/monitoring/source_cursors.json` — reference blocks and cursors at round 2

Raw data files from the original round 2 ZIP that are too large for a GitHub file commit (`database/defi_intelligence.sqlite` 25.7 MB, `database/markets.json`, `reports/all_markets.csv` 7.9 MB, `reports/priority_markets.csv` 155 KB, `reports/oracle_classification.csv` 43 KB, `analysis/evidence/oracle_resolution_round2.json` 1.6 MB, `analysis/evidence/*.json`, `discovery/*`, `logs/*`, `source_code/*`) stay in the original ZIP bundle `DeFi_Intelligence_Oracle_Risk_Research_2026-12-19.zip` (SHA-256 above) and in the Phase 39 delivery archives. Ask if any specific raw file should be added here as well.

### Round 4 exploitability assessment (15 round 3 candidates)

Finished 2026-12-20 (Ethereum block 26,670,288). File: `round4/round4_exploitability_assessment.md` (42,441 bytes, exactly as produced by the research run).

Verdict: **no ordinary attacker can profitably exploit any of the 15 Morpho vault-rate markets** (Yes 0, No 15, Unclear 0). Every LLTV is below 100% (max 96.5%), so a vault-donation / exchange-rate inflation attack loses money by construction. Closest market: #10 sUSDv/msUSD (LLTV 96.5%), stopped by the 3.5% LLTV shortfall, ~$110k borrowable liquidity and a 7-day cooldown. sUSDS/USDT at 96.5% (#2, #4) have no donation channel at all (chi-based accounting, 0 bps in fork tests). All 5 local anvil fork tests passed; no mainnet transaction was sent.

Not copied here (they stay in the Phase 39 chat workspace and the delivery archives): `analysis/evidence/exploitability_round4_onchain.json`, `exploitability_round4_model.json`, `exploitability_round4_fork.json`, `reports/round4_market_metrics.csv`, `logs/forge_fork_eth_round4.log`, `logs/anvil_eth_round4.log`, `test/ForkMorphoRound4.t.sol`. Ask if you want any of them added.

## Key round 2 numbers

- 8,905 market records, 8,892 verified, 9 protocols, 443 complete oracle dependencies in round 1, 607 complete after round 2
- 11/11 local fork tests passed (Aave V3, Morpho wstETH, Morpho Base cbBTC, Spark composite, Compound Comet, Venus)
- Only confirmed active ERC4626 oracle market: Morpho sUSDS/USDT `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`, LLTV 96.5%, borrow $22.5M, liquidity $6.5M
- wstETH/USDC oracle `0x48F7...` has VAULT=0 so the convertToAssets path is dead code; cbBTC/USDC Base oracle `0x663B...` uses only Chainlink BTC/USD with Quote=1
- Remaining: 43 Morpho oracles without source, 9 Spark rate oracles, most Solana and Aave V2 markets still incomplete

## Caveats

- All research was read-only on mainnet. Fork tests mocked the oracle answer locally to measure protocol accounting. They do not prove an attacker can move a production price feed.
- Risk score (0-100) is a research priority, not a probability of loss.
- "Oracle Dependency Incomplete" means the full price path was not resolved; it does not mean exploitable.
