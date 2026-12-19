# Buff Phase 39 — Strict Oracle and Record-Granularity Reassessment

Date: 2026-12-19

This note supersedes any interpretation that the Buff database's 607 oracle_dependency_complete flags represent 607 fully verified end-to-end price paths.

## 1. Why the 607 flag is overstated

The Phase 39 source code was inspected, including source_code/analysis_scripts/05_solana.py and 07_build_db.py.

- Kamino rows are marked complete when a non-empty provider list is present (bool(providers)). This proves that the API returned a provider/type composition, not that every on-chain Scope mapping, source entry, feed identifier and timestamp was independently decoded.
- Jupiter Lend rows are marked complete when the returned oracle provider names are in a recognized allow-list. This does not independently verify each source account or the full price path.
- These two protocol groups contribute 306 + 59 = 365 of the 607 database-flagged complete records.

Therefore:
- 607 is the raw database completeness flag count.
- 365 Solana rows are provider-metadata classifications and must be downgraded to Oracle Dependency Partially Identified until account-level tracing is completed.
- 242 EVM rows remain candidates for strict source-resolution review. They are not automatically declared fully verified; each still requires independent checks of current deployed source addresses, freshness and wrapper behavior.
- A conservative upper bound for complete dependencies after this correction is 242 / 8,892 verified records (2.72%). The true end-to-end verified count may be lower.
- Under this conservative treatment, at least 8,650 of 8,892 verified records remain incomplete or only partially identified. The 13 unverified records remain separate.

## 2. Record granularity is heterogeneous

The 8,905 rows in the Buff markets table are market/reserve records, not 8,905 distinct lending markets.

| Protocol | Buff rows | Actual row granularity / current interpretation |
|---|---:|---|
| Morpho Blue | 7,461 | Distinct Blue market configurations |
| Save/Solend | 754 | Reserve records, not 754 independent lending-market deployments |
| Kamino Lend | 306 | Reserve records across 53 current lending-market accounts |
| Aave V3 | 148 | Reserve records across 9 current Pool deployments in the AaveKit snapshot |
| Jupiter Lend | 91 | Vault/market-pair records; not necessarily 91 independent lending programs |
| Venus Core | 55 | Reserve records |
| Aave V2 | 50 | Reserve records |
| SparkLend | 20 | Reserve records |
| Compound V3 | 20 | Comet market records |

Future coverage reports must publish separate counts for protocol deployments, lending markets, reserve accounts, vaults/pairs and underlying assets. Do not call every row a market.

## 3. New independent Kamino verification

The current repository workflow has added a separate Solana read-only collection and verification path.

Latest successful run before Scope account decoding:
- 53 / 53 Kamino lending-market accounts found and owned by the official KLend program.
- 307 / 307 reserve accounts found and owned by KLend.
- 306 reserve metric records returned by Kamino's batch stats API.
- 299 oracleStatus=live; 7 oracleStatus=stale.
- 109 reserves report proofOfReserves.verified=true.
- 367 price-chain entries and 339 TWAP-chain entries were exposed by the API.

Across the 53 markets:
- Total supply: approximately $1.484B.
- Total borrow: approximately $590.58M.
- Raw liquidity: approximately $893.83M.
- Cap-aware available borrowing liquidity: approximately $49.99M.

This confirms why raw reserve liquidity must not be used as borrowable capacity.

### SOL/BTC Market

Market account: 7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF

- 58 reserve records.
- Supply approximately $566.03M.
- Borrow approximately $247.62M.
- Raw liquidity approximately $318.45M.
- Cap-aware available borrowing liquidity approximately $16.61M.
- 46 of 58 reserves report zero cap-aware borrowable liquidity.
- All 58 reserve oracle statuses were live in the captured API snapshot.

The largest borrow reserves include SOL, USDC, USDT and BTC-related assets. USDT and USDC are configured as collateral in market pair rules.

### Conditional stablecoin depeg risk

The API-reported Scope price composition for the USDC and USDT reserve paths is:
- Price chain: CappedFloored.
- Underlying source: MostRecentOf.
- Source providers: Chainlink and Pyth Lazer.
- Upper cap: fixed $1.00.
- Lower floor: fixed $0.97.
- TWAP chain: PythLazerEMA.

The official Scope CappedFloored implementation clamps the source price to the configured cap/floor. If the underlying stablecoin source falls below $0.97, the oracle output can remain at $0.97. Since these stablecoins are collateral in allowed borrow pairs, this creates a conditional collateral-overvaluation risk during a sufficiently deep depeg.

This is not a confirmed exploit. The following still require direct account decoding:
1. The Reserve's ScopeConfiguration.price_feed, price_chain and twap_chain fields.
2. The exact live OraclePrices and OracleMappings accounts and their owners.
3. CappedFloored source/cap/floor entry IDs and sources_max_age_s.
4. MostRecentOf source IDs, max_divergence_bps and sources_max_age_s.
5. The current stored price timestamps, frozen flags and reserve max-age limits.
6. Recomputed composite prices compared with the stored Scope entries.

The repository now includes scripts/trace_kamino_scope_oracles.py to perform these checks directly from public Solana RPC. Its first workflow execution is pending.

## 4. Corrected reporting language

Use these labels consistently:
- API provider metadata identified: provider name/type is visible in an official API response.
- On-chain account ownership verified: the account exists and is owned by the expected program.
- On-chain oracle mapping decoded: the actual consumer configuration and mapping entries have been decoded.
- Feed identifier resolved: the mapping's Chainlink/Pyth/etc. feed identifier has been extracted.
- Freshness validated: on-chain timestamps have been compared with reserve and composite max-age settings.
- End-to-end dependency verified: all required steps above have been independently confirmed.

Do not promote a market to End-to-end dependency verified merely because an API returned a provider name.
