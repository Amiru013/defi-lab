# DeFi Intelligence — Phase 39: Oracle Risk Discovery & Continuous Monitoring (Round 2 snapshot)

Research run date: 2026-12-19. Scope: lending/borrowing markets on Ethereum, Arbitrum, Base, Optimism, BNB Chain, Polygon and Solana. All mainnet access is read-only. No private keys, no transactions, no price manipulation.

## What is in this package (original round 2 delivery)

- reports/final_report.md: technical report (English)
- reports/executive_summary.md: Persian management summary (includes Round-2 update)
- reports/priority_markets.csv: top 150 ranked active markets
- reports/oracle_classification.csv: oracle type aggregates per protocol
- reports/historical_exposure.csv: protocol exposure to historical incidents
- reports/source_failures.csv: real data-source failures
- reports/coverage_report.csv: network coverage and totals
- database/defi_intelligence.sqlite: primary SQLite database
- discovery/, analysis/evidence/, analysis/oracle_reports/, monitoring/: raw evidence and snapshots
- analysis/fork_validation/: local Foundry/anvil fork test results (round 1 and round 2)

## Key round 2 numbers

- 8,905 market records, 8,892 verified, 9 protocols, 443 complete oracle dependencies
- 11 of 11 local fork tests passed (Aave V3, Morpho wstETH, Morpho Base cbBTC, Spark composite, Compound Comet, Venus)
- Only confirmed active ERC4626 oracle market: Morpho sUSDS/USDT 0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96, LLTV 96.5%, borrow $22.5M, liquidity $6.5M
- Remaining: 43 Morpho oracles without source, 9 Spark rate oracles, most Solana and Aave V2 markets still incomplete

## Regenerate

Requirements: Python 3.12, Foundry 1.5.1-stable, eth-abi, pycryptodome. No API keys used.
Full scripts were in the original delivery under source_code/analysis_scripts/ and source_code/tests/fork_aave/.
Original ZIP name: DeFi_Intelligence_Oracle_Risk_Research_2026-12-19.zip
SHA-256 of ZIP: c42f667aa548ae43748db6c52055b4afeab5459b63d917fbda94c603dd53e21b

## Caveats

- oracle_dependency_complete = 0 means the full price path was not resolved. It does not mean the market is exploitable.
- Risk score (0-100) is a research priority, not a probability of loss.
- Local fork tests mock the oracle answer to prove protocol accounting behavior. They do not prove an attacker can change a production feed.
