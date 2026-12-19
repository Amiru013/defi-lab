# DeFi Lab

Read-only research workspace for DeFi oracle security and economic risk.

## Current research track

**Stellar lending markets: YieldBlox DAO / Blend V2 / Reflector**

The investigation maps lending pools, collateral and debt assets, configured oracle contracts, price-source dependencies, liquidity, active debt, and publicly documented mitigations. The February 2026 YieldBlox incident is treated as a historical case study, not evidence that the same condition remains exploitable.

Latest detailed results:
- [Blend V2.1 Reflector Pulse history analysis](research/blend-v21-pulse-history-analysis-2026-12-19.md): two 100-minute windows, 21 contiguous records per asset per window, observed 15-minute deviations, and comparison with temporal max_dev limits.
- [Blend V2.1 cumulative accepted oracle drift assessment](research/blend-v21-cumulative-drift-risk-2026-12-19.md): compounds sub-guard 5-minute price changes against exact borrower HF=1 thresholds; conditional model, not proof of price manipulation. New exact re-run script: `scripts/model_fixed_v21_cumulative_drift.py`.
- [Blend V2.1 / Reflector pricing-path review](research/reflector-pulse-v7.1.0-pricing-path-2026-12-19.md): Pulse v7.1.0 binary match, Blend adapter exact match to the official v2.0.0 release WASM, temporal guard semantics, and unresolved production node configuration.
- [Reflector node v0.14.0-rc9 source review](research/reflector-node-v0.14.0-rc9-source-review-2026-12-19.md): latest public volume-weighted pricing implementation, 15% cross-exchange outlier guard, provider defaults, and conditional USDC/USDT-at-par conversion risk. Production version/config remains unverified.
- Offline exact-integer depeg scenario model: `scripts/model_reflector_usdc_parity.py`.
- [Blend V2.1 live oracle and exposure follow-up](research/blend-v21-live-oracle-exposure-2026-12-19.md): active fixed pool snapshot, direct oracle configuration reads, reserve-level position concentration, and remaining verification tasks.
- [USTRY live oracle and market forensics](research/ustry-live-oracle-market-2026-12-19.md): residual attacker offer, current order-book concentration, USTRY reserve exposure, deployed oracle adapter configuration, and YieldBlox `max_dev` source logic. Historical exploit confirmed; current active USTRY-collateral exploitability not established.


### Latest oracle-risk deep dives (2026-12-19)

- [Kamino Scope stablecoin-floor and obligation review](research/kamino-scope-stablecoin-floor-review-2026-12-19.md): on-chain Scope price/TWAP dependency traces, fixed 0.97 stablecoin floors, reserve-level liquidity, cross-market stablecoin exposure, and the obligation-model correction/rerun status.
- [Morpho sUSDS/USDT and Base USDe/USDC MetaOracle review](research/morpho-susds-and-usde-metaoracle-review-2026-12-19.md): high-LLTV vault-exchange-rate pricing, feed freshness checks, Base MetaOracle challenge parameters, and a live-vs-documented deviation-formula discrepancy.
- [Loopscale incident and oracle triage](research/loopscale-solana-lending-incident-and-oracle-triage-2026-12-20.md): November 2026 Genesis Vault incident, live MarketInformation inventory (101 accounts / 1,574 asset slots), 185 on-chain oracle accounts, 47 Orca pool states, 4,744 Loan accounts, and eight outstanding loans linked to stale Pyth updates (conditional freshness finding).
- [Aave V3 multi-network oracle trace](research/aave-v3-multi-network-oracle-trace-2026-12-20.md): nine verified markets across six EVM networks, 174 reserve-source paths, zero fallback oracles, and the AaveOracle latestAnswer/freshness behavior.
- [Compound V3 Comet market and oracle discovery](research/compound-v3-comet-market-oracle-discovery-2026-12-20.md): official deployment roots across five EVM networks, custom composite/rate-based price feeds, and source-level freshness validation review. Scanner: `scripts/discover_compound_v3.py`.

## Safety boundary

- Read-only public data collection only.
- No mainnet transactions, wallet signing, order placement, borrowing, liquidation, or state-changing contract calls.
- No live manipulation attempts.
- Any reproduction must be isolated to a local simulation or test environment and must not be presented as a mainnet exploit.
- Label unverified items as candidates, not vulnerabilities.

## Repository map

- `research/`: dated investigation notes and methodology.
- `data/`: source-backed CSV registries.
- `scripts/`: read-only data collection utilities, including `scripts/probe_loopscale_oracle_registry.py` and `scripts/discover_compound_v3.py`.
- Loopscale focused workflow: `.github/workflows/loopscale-readonly.yml`.
- Compound V3 focused workflow: `.github/workflows/compound-v3-readonly.yml`.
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

## Blend oracle binary provenance check

The manual/push-triggered workflow `.github/workflows/blend-oracle-wasm-verification.yml` downloads the official Blend oracle-aggregator v2.0.0 release binary and compares its SHA-256 with the deployed V2.1 adapter hash. Successful run: [50531427392](https://github.com/Amiru013/defi-lab/actions/runs/50531427392). The official 16,039-byte release artifact matched the deployed hash exactly; the tag resolves to source commit `b97e0a83283e585ca92016c9388320f210268cf1`.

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

Latest verified CI run: `50474338562` (all three jobs succeeded). It produced Horizon, Soroban, and Blend snapshot artifacts. The Blend inventory remains partial: 17 activity-indexed pools and 21 total known/discovered entries; two missing asset-metadata lookups were not pool-query failures.


### Fixed V2.1 deeper verification (2026-12-19)

- Direct Soroban reserve snapshot: `data/fixed_v21_direct_reserves_2026-12-19.csv`
- Direct-position health-factor stress (Blend collateral and liability-factor math): `data/fixed_v21_account_stress_2026-12-19.csv`
- Oracle configuration and latest 10:05 UTC rounds: `data/fixed_v21_oracle_config_2026-12-19.csv`
- All four deployed WASM hashes (pool, V2.1 factory, backstop and oracle aggregator) match official release artifacts: `data/fixed_v21_wasm_verification_2026-12-19.csv`
- Research report: `research/blend-v2-1-fixed-oracle-risk-2026-12-19.md`

Latest successful CI run `50474338562` read 18 contracts, performed 143 view queries (133 simulations) across five reachable Soroban RPC endpoints, queried all 27 borrower positions, reconciled each reserve's liabilities exactly to `d_supply`, and matched all four deployed WASM hashes to official release binaries. The pool inventory remains partial: 17 activity-indexed pools and 21 total known/discovered entries.

- Direct backstop snapshot and coverage estimate: `data/fixed_v21_backstop_2026-12-19.csv`
- Source-derived max_dev/max_age guard scenarios: `data/fixed_v21_guard_scenarios_2026-12-19.csv`


### Latest Fixed V2.1 update (2026-12-19 10:07 UTC)

- Direct V2.1 factory membership: `data/fixed_v21_factory_membership_2026-12-19.csv` (factory `is_pool(Fixed)` returned true).
- Direct backstop state and bad-debt auction coverage: `data/fixed_v21_backstop_2026-12-19.csv`.
- Direct reserve balances: `data/fixed_v21_direct_reserves_2026-12-19.csv`.
- Latest direct borrower health-factor stress: `data/fixed_v21_account_stress_2026-12-19.csv`.
- Updated source-derived guard scenarios: `data/fixed_v21_guard_scenarios_2026-12-19.csv`.

The 10:05 UTC CEX snapshot / 10:06 UTC Soroban snapshot is ledger `66076690`. Fixed V2.1 is Admin Active with about **$98.07M supplied** and **$11.94M borrowed**. The most XLM-sensitive borrower reaches HF 1 after about a **6.07% XLM decline**; the maximum accepted near-60% shock places 15 of 27 borrowers below HF 1 and creates about **$11.75K** modeled gross collateral deficit across 13 accounts. The backstop's estimated bad-debt auction capacity is about **$77.70K** at current LP-token spot.

- Reflector CEX median/outlier edge cases: `data/reflector_cex_median_edge_cases_2026-12-19.csv` (reproduced from public Node v0.13.2 source).
- Local reproducer: `scripts/model_reflector_cex_median.py`.

- Full direct Soroban borrower scan (27 reconciled accounts): `data/fixed_v21_all_borrowers_2026-12-19.csv`.
- Aggregate XLM shock results for those borrowers: `data/fixed_v21_all_borrower_stress_summary_2026-12-19.csv`.

- Borrower account manifest and exact debt reconciliation: `data/fixed_v21_borrower_accounts_2026-12-19.csv`, `data/fixed_v21_borrower_reconciliation_2026-12-19.csv`.
- Exact integer fixed-point health-factor calculator: `scripts/calculate_fixed_v21_borrower_health.py` (outputs exact borrower/stress CSVs into the Soroban CI artifact).


### Phase 39 — Buff research integrated (2026-12-19)

- Review and corrected next-step plan: [research/phase39-buff-review-and-next-steps-2026-12-19.md](research/phase39-buff-review-and-next-steps-2026-12-19.md)
- Reconciled Round-2 network coverage: [data/phase39_round2_network_coverage.csv](data/phase39_round2_network_coverage.csv)
- Reconciled Round-2 protocol coverage: [data/phase39_round2_protocol_coverage.csv](data/phase39_round2_protocol_coverage.csv)
- sUSDS/USDT vault mechanics assessment: [data/phase39_susds_usdt_mechanics_2026-12-19.csv](data/phase39_susds_usdt_mechanics_2026-12-19.csv)

Key correction: the SQLite snapshot confirms 607 oracle-dependency-complete market rows (not the stale pre-Round-2 443). The sUSDS/USDT oracle has an active ERC4626 conversion path, but the reviewed sUSDS implementation computes conversions from chi/ssr/time rather than raw token balance; a direct donation attack is therefore not established. Continue with implementation-slot pinning, privileged-rate/upgrade review, feed freshness/depeg stress and executable liquidation-liquidity modelling.

- Old/new sUSDS/USDT market and migration-bot review: [research/morpho-susds-usdt-migration-and-oracle-2026-12-19.md](research/morpho-susds-usdt-migration-and-oracle-2026-12-19.md)
- Old/new market comparison: [data/morpho_susds_usdt_old_new_2026-12-19.csv](data/morpho_susds_usdt_old_new_2026-12-19.csv)


### Phase 39 — Raw Buff package intake and database reconciliation (2026-12-19)

- Detailed intake, scope, limitations and research candidates: [research/phase39-buff-dataset-intake-2026-12-19.md](research/phase39-buff-dataset-intake-2026-12-19.md)
- Protocol-level structured snapshot from the supplied SQLite database: [data/phase39-buff-db-snapshot-2026-12-19.csv](data/phase39-buff-db-snapshot-2026-12-19.csv)
- Archive SHA-256, file counts and SQLite table inventory: [data/phase39-buff-archive-manifest-2026-12-19.json](data/phase39-buff-archive-manifest-2026-12-19.json)

The supplied database and coverage CSV confirm **607** oracle-dependency-complete records (not 443); 443 is the pre-Round-2 figure retained in the opening report text. The original ZIP binaries are not stored in this Git commit; their SHA-256 hashes and package inventory are recorded in the manifest.


## DeFi Intelligence mission and discovery bootstrap

- Mission scope and evidence rules: [MISSION_CHARTER.md](MISSION_CHARTER.md)
- Free API and official source register: [research/discovery-source-register-2026-12-19.md](research/discovery-source-register-2026-12-19.md)
- Cross-network protocol candidate collector: `scripts/discover_protocol_candidates.py`
- Scheduled read-only discovery workflow: `.github/workflows/defi-intelligence-discovery.yml`

The first collector intentionally produces protocol candidates only. It does not claim market-level or on-chain verification. Market-level integrations (Morpho Read API, Aave official market data, EVM RPC and Solana program discovery) are staged separately and must preserve independent evidence.


## Cross-network DeFi Intelligence discovery (active)

- Mission charter and evidence policy: [MISSION_CHARTER.md](MISSION_CHARTER.md).
- Initial protocol directory collector: `scripts/discover_protocol_candidates.py`.
- Morpho Blue Read API collector: `scripts/discover_morpho_blue_markets.py`.
- Aave V3 AaveKit collector: `scripts/discover_aave_v3_markets.py`.
- Official source register and coverage caveats: [research/discovery-source-register-2026-12-19.md](research/discovery-source-register-2026-12-19.md).
- Workflow: [.github/workflows/defi-intelligence-discovery.yml](.github/workflows/defi-intelligence-discovery.yml).

Latest completed Morpho run: [50534699125](https://github.com/Amiru013/defi-lab/actions/runs/50534699125). It enumerated 7,463 Morpho Blue indexed market configurations across Ethereum (1,946), Arbitrum (276), Base (4,524), Optimism (18), and Polygon (699); 75 markets received bounded state and liquidity enrichment. The BNB Chain filter returned no rows and Morpho's documented supported-chain list does not include BNB or Solana. This is API-indexed discovery, not independent on-chain verification.

The initial DeFiLlama directory pass returned 9,307 raw protocol records and 400 lending/CDP/borrowing protocol candidates across the seven target networks. These are protocol candidates, not market deployments. The Aave V3 collector is now in the workflow and its first result is pending. Solana-specific account-level collectors remain outstanding.
