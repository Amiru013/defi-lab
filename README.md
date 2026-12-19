# DeFi Lab

Read-only research workspace for DeFi oracle security and economic risk.

## Current research track

**Stellar lending markets: YieldBlox DAO / Blend V2 / Reflector**

The investigation maps lending pools, collateral and debt assets, configured oracle contracts, price-source dependencies, liquidity, active debt, and publicly documented mitigations. The February 2026 YieldBlox incident is treated as a historical case study, not evidence that the same condition remains exploitable.

Latest detailed results:
- [Blend V2.1 live oracle and exposure follow-up](research/blend-v21-live-oracle-exposure-2026-12-19.md): active fixed pool snapshot, direct oracle configuration reads, reserve-level position concentration, and remaining verification tasks.
- [Reflector Pulse v7.1.0 pricing-path review](research/reflector-pulse-v7.1.0-pricing-path-2026-12-19.md): exact Pulse WASM hash match, public Reflector node aggregation path, exchange connector logic, and Blend's temporal `max_dev` semantics.
- [USTRY live oracle and market forensics](research/ustry-live-oracle-market-2026-12-19.md): residual attacker offer, current order-book concentration, USTRY reserve exposure, deployed oracle adapter configuration, and YieldBlox `max_dev` source logic. Historical exploit confirmed; current active USTRY-collateral exploitability not established.

## Safety boundary

- Read-only public data collection only.
- No mainnet transactions, wallet signing, order placement, borrowing, liquidation, or state-changing contract calls.
- No live manipulation attempts.
- Any reproduction must be isolated to a local simulation or test environment and must not be presented as a mainnet exploit.
- Label unverified items as candidates, not vulnerabilities.

## Repository map

- `research/`: dated investigation notes and methodology.
- `data/`: source-backed CSV registries.
- `scripts/`: read-only data collection utilities.
- `.github/workflows/`: scheduled/manual CI for reproducible collection.

## Running the public Horizon probe

Requires Python 3.10+ and `requests`:

```bash
python -m pip install requests
python scripts/stellar_horizon_probe.py --asset-code USTRY --issuer GCRYUGD5NVARGXT56XEZI5CIFCQETYHAPQQTHO2O3IQZTHDH4LATMYWC --limit 50
```

The probe uses Stellar's public Horizon API and only performs GET requests. It inspects classic Stellar order-book/trade endpoints; it does not read Soroban contract storage or prove what an oracle consumer contract currently uses.

## Soroban oracle configuration probe

The Soroban probe requires Node 22 and uses public RPC endpoints with fallbacks and sends unsigned contract-call envelopes only to `simulateTransaction`. It never signs, restores, prepares, or submits a transaction. It reads adapter storage such as `oracles`, `asset_configs`, and `max_age`, plus selected `lastprice` and price-history views. Install the SDK and run:

```bash
npm install --no-save @stellar/stellar-sdk@16.4.1
node scripts/soroban_oracle_config_probe.mjs
```

Target contracts are listed in `data/stellar_oracle_contracts.csv`. The current verified configuration snapshot is summarized in `data/oracle_adapter_configs_2026-12-19.csv`; direct on-chain price observations are in `data/ustry_oracle_prices_2026-12-19.csv`; the newer YieldBlox per-asset price availability comparison is in `data/cbwl_price_availability_2026-12-19.csv`. Targeted per-account supply/borrow positions are captured in the `blend_top_accounts_snapshot.csv` and `blend_top_accounts_summary.csv` GitHub Actions artifacts.

## Reproducible Blend snapshots

`scripts/blend_pool_snapshot.py` collects public pool, reserve, asset, oracle-WASM, code-history, and latest indexed oracle-observation data. It records endpoint failures separately and uses fallback API bases. The scheduled/manual workflow uploads the generated CSV and JSON files as artifacts.

### USTRY oracle and market-liquidity follow-up

- Cross-pool oracle exposure: `data/ustry_cross_pool_exposure_2026-12-19.csv`
- Current USTRY/USDC and USTRY/XLM market liquidity: `data/ustry_market_liquidity_2026-12-19.csv`
- Constant-product LP spot-impact estimates (not a proven oracle manipulation cost): `data/ustry_lp_spot_impact_estimates_2026-12-19.csv`
- Adapter configuration and per-asset freshness/deviation settings: `data/oracle_adapter_configs_2026-12-19.csv`


### Blend V2.1 Fixed pool oracle assessment (2026-12-19)

- Research report: `research/blend-v2-1-fixed-oracle-risk-2026-12-19.md`
- Live reserve snapshot: `data/fixed_v21_reserves_2026-12-19.csv`
- On-chain oracle configuration and round behavior: `data/fixed_v21_oracle_config_2026-12-19.csv`
- Top borrower static health-factor stress: `data/fixed_v21_account_stress_2026-12-19.csv`
- Independent price cross-checks: `data/fixed_v21_price_crosscheck_2026-12-19.csv`

Latest verified CI run: `50467871348` (all three jobs succeeded). The run produced Horizon, Soroban oracle configuration, and Blend pool snapshot artifacts. The Blend snapshot covered 21 pools and reported 2 data errors; see the report for scope limitations.


### Fixed V2.1 deeper verification (2026-12-19)

- Direct Soroban reserve snapshot: `data/fixed_v21_direct_reserves_2026-12-19.csv`
- Direct-position health-factor stress (Blend collateral and liability-factor math): `data/fixed_v21_account_stress_2026-12-19.csv`
- Oracle configuration and latest 09:15 UTC rounds: `data/fixed_v21_oracle_config_2026-12-19.csv`
- Both deployed WASM hashes match official release artifacts: `data/fixed_v21_wasm_verification_2026-12-19.csv`
- Research report: `research/blend-v2-1-fixed-oracle-risk-2026-12-19.md`

Latest CI run `50470397974` succeeded. The Soroban job read 17 contracts, completed 118 view simulations across 5 reachable RPC endpoints, read the Fixed V2.1 backstop and three large borrower positions, and verified both pool and oracle WASM hashes against official release binaries. The pool census still covers 21 indexed pools and reports 2 missing asset metadata lookups (404); those are not pool-snapshot failures.

- Direct backstop snapshot and coverage estimate: `data/fixed_v21_backstop_2026-12-19.csv`
- Source-derived max_dev/max_age guard scenarios: `data/fixed_v21_guard_scenarios_2026-12-19.csv`


### Latest Fixed V2.1 update (2026-12-19 09:29 UTC)

- Direct V2.1 factory membership: `data/fixed_v21_factory_membership_2026-12-19.csv` (factory `is_pool(Fixed)` returned true).
- Direct backstop state and bad-debt auction coverage: `data/fixed_v21_backstop_2026-12-19.csv`.
- Direct reserve balances: `data/fixed_v21_direct_reserves_2026-12-19.csv`.
- Latest direct borrower health-factor stress: `data/fixed_v21_account_stress_2026-12-19.csv`.
- Updated source-derived guard scenarios: `data/fixed_v21_guard_scenarios_2026-12-19.csv`.

The 09:29 UTC snapshot is ledger `66076241`. It read 18 contracts, executed 119 view queries (109 simulations) over five reachable Soroban RPC endpoints, and verified both pool and oracle-aggregator WASM hashes against official release binaries. The pool inventory remains partial: 17 activity-indexed Blend pools plus seeded candidates, 21 known/discovered entries total.

- Reflector CEX median/outlier edge cases: `data/reflector_cex_median_edge_cases_2026-12-19.csv` (reproduced from public Node v0.13.2 source).
- Local reproducer: `scripts/model_reflector_cex_median.py`.

- Full direct Soroban borrower scan (27 indexer-surfaced accounts): `data/fixed_v21_all_borrowers_2026-12-19.csv`.
- Aggregate XLM shock results for those borrowers: `data/fixed_v21_all_borrower_stress_summary_2026-12-19.csv`.

- Borrower account manifest and exact debt reconciliation: `data/fixed_v21_borrower_accounts_2026-12-19.csv`, `data/fixed_v21_borrower_reconciliation_2026-12-19.csv`.
- Exact integer fixed-point health-factor calculator: `scripts/calculate_fixed_v21_borrower_health.py` (outputs exact borrower/stress CSVs into the Soroban CI artifact).
