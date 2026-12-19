# Kamino KLend — Scope Oracle and Stablecoin Floor Review
**Research date:** 2026-12-19 UTC  
**Market:** SOL/BTC Market  
**Lending market:** `7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF`  
**Reference Solana slot:** `483551351` (obligation enumeration); Scope oracle accounts read at slots `483551349` and reserve accounts at `483551348`.  
**Method:** read-only public RPC/API snapshots and offline scenario modelling. No transactions were submitted.

## Executive summary
The selected Kamino market is a substantial multi-reserve lending pool: 53 markets were discovered in the Kamino configuration endpoint and independently owner-checked; the SOL/BTC market has 58 configured reserves. Its reserve-stat aggregate reports approximately **$569.42m supply**, **$248.65m borrow**, **$320.81m raw liquidity**, and **$16.73m cap-aware available borrow liquidity**. The latter is the relevant market-level borrowing-capacity measure in this snapshot; it is not equivalent to TVL or raw unborrowed supply.

The live Scope oracle graph for the sampled reserves is multi-layered. The PYUSD/USD path is a `CappedFloored` node around a `MostRecentOf` composite, with Chainlink and Pyth Lazer as sources, a 50 bps source-divergence limit, a fixed USD 1.00 cap and fixed USD 0.97 floor. The reserve separately enforces a 300-second price age, a 300-second TWAP age, a 300 bps price/TWAP divergence limit and a 0.98–1.01 heuristic range. At collection, PYUSD was $0.99966371 and its Pyth EMA/TWAP was $0.99969209; both were 17 seconds old and all observed checks passed. USDT showed a similar live composite path and passed the sampled checks.

The 0.97 floor is therefore a real, on-chain configured lower bound in the price graph. In a hypothetical deeper depeg below 0.97, the collateral price supplied to the lending market can remain bounded at 0.97 rather than following the full market decline. This is a conditional liquidation-recognition risk, not proof of an exploitable oracle manipulation or realizable bad debt.

## Verified market and reserve snapshot
| Item | Snapshot |
|---|---:|
| Kamino markets in config | 53 |
| Market accounts owner-checked | 53 / 53 |
| Reserves enriched across markets | 306 |
| Reserve accounts owner-checked | 307 / 307 |
| SOL/BTC market reserve count | 58 |
| SOL/BTC supply | $569.42m |
| SOL/BTC borrow | $248.65m |
| SOL/BTC raw liquidity | $320.81m |
| SOL/BTC cap-aware borrowable liquidity | $16.73m |
| Scope reserve price traces decoded | 306 |
| Scope OraclePrices accounts | 3 |
| Scope OracleMappings accounts | 2 |
| Unique mapping identifiers | 84 |
| CappedFloored entries | 168 |
| MostRecentOf entries | 233 |
| Reserve age-check failures | 19 |
| Reserve stale flags | 24 |
| Price-usage-blocked reserves | 56 |

### Stablecoin reserve observations
| Asset | Reserve | Supply | Borrow | Cap-aware liquidity | Max LTV | Liquidation LTV |
|---|---|---:|---:|---:|---:|---:|
| PYUSD | `2gc9Dm1eB6UgVYFBUN9bWks6Kes9PbWSaPaa9DqyvEiN` | $25.35m | $22.16m | $3.20m | 80% | 90% |
| USDT | `H3t6qZ1JkguCNTi9uzVKqQ7dvt2cum4XiXWom6Gn5e5S` | $7.42m | $6.36m | $1.06m | 80% | 90% |
| USDC | `D6q6wuQSrifJKZYpR1M8R4YawnLDtDsMmWM1NbBmgJ59` | $74.22m | $70.76m | $3.47m | 80% | 90% |
| USDS | `BHUi32TrEsfN2U821G4FprKrR4hTeK4LCWtA3BFetuqA` | $2.33m | $2.05m | $0.27m | 0% | 90% |

Amounts are API snapshot values from the same collection run. Reserve-level borrowable liquidity is cap-aware but does not incorporate every obligation-specific collateral constraint.

## PYUSD/USD dependency graph
1. Lending Reserve points to Scope `OraclePrices` account `3t4JZcueEzTbVP6kLxXrL3VpWx45jDer4eqysweBchNH`.
2. The corresponding Scope `OracleMappings` account is `4zh6bmb77qX2CL7t5AJYCqa6YqFafbz3QJNeFvZjLowg`.
3. Root entry 148 is `CappedFloored`.
4. Its source entry 147 is `MostRecentOf`, selecting between:
   - Chainlink PYUSD/USD (mapping identifier/feed ID `13jwv5KGJWyohGE9LBbrrHD8sZejCjM2kxcm3QX7UGY`).
   - Pyth Lazer PYUSD/USD (feed ID 156).
5. The composite source-divergence limit is 50 bps; source maximum age is 7,200 seconds.
6. Root cap entry 12 is fixed at 1.00; floor entry 189 is fixed at 0.97.
7. Reserve-level configuration: max price age 300 seconds, max TWAP age 300 seconds, max TWAP divergence 300 bps, heuristic bounds 0.98–1.01.
8. The separately configured TWAP chain resolves to Pyth Lazer EMA.

At collection: root price $0.99966371, Pyth EMA/TWAP $0.99969209, root/TWAP difference 0.284 bps, source spread 3.692 bps, price age 17 seconds, TWAP age 17 seconds. Stored and recomputed root price matched. The fixed floor entry's stored timestamp was older (946 seconds), but it is a fixed constant rather than a live market feed; this is not by itself a stale-market-price failure.

## USDT/USD dependency graph
The sampled USDT reserve uses a `CappedFloored` root around `MostRecentOf`, with Pyth Lazer and Chainlink source entries, the same fixed 1.00 cap and 0.97 floor, 300-second reserve price/TWAP age limits and 300 bps TWAP divergence limit. At collection, price was $0.9993143872, Pyth EMA/TWAP $0.99922273, price age 38 seconds and TWAP age 17 seconds. Source spread was 0.794 bps; all sampled live checks passed.

## Obligation enumeration and model quality gate
A read-only `getProgramAccounts` query returned 101,646 obligation accounts for the SOL/BTC market at slot 483551351. All 101,646 decoded with no owner mismatch and no decode failure; 48,610 had active debt. 33,971 active-debt positions had a non-stale last-update flag, while 14,639 were stale. The stored snapshot marked 5,434 obligations liquidatable, but **zero of those were both fresh and reconciled**. They must not be presented as currently liquidatable positions without refresh/repricing.

The first depeg-model run exposed a validation bug: the script treated `maxLTV=0` as if liquidation LTV were also zero and failed to use reserve-specific elevation-group liquidation terms. This caused material reconciliation failures and invalidated many scenario rows. The model was corrected to use the official reserve-stats `elevationGroups` mapping for the obligation's group and debt reserve, and to retain `liqLTV` even when new borrowing is disabled by `maxLTV=0`. A rerun is in progress. **The previous scenario totals are superseded and must not be used as findings.**

The final model will remain conditional: it revalues stored obligation positions under assumed stablecoin prices and is not a transaction-level liquidation simulation. The current snapshot shows that the overwhelming majority of stored obligation values are old; exact current health requires reserve refresh/repricing, cumulative borrow-rate accrual and the applicable collateral exchange rates. The small recent cohort showed no threshold crossing under the modeled 0.70–0.95 depegs, but no modeled deficit should be represented as realizable bad debt and the result must not be generalized to the entire market.

## Cross-market stablecoin floor exposure in the 53-market sample
A secondary aggregation of the 306 reserve-stat rows identified stablecoin reserves whose price chain contains `CappedFloored`. This is a bounded sample of the 53 Kamino markets returned by the configuration API, not a full Solana-wide inventory.

| Asset | Reserve rows | Supply | Borrow | Cap-aware liquidity |
|---|---:|---:|---:|---:|
| USDC | 55 | $219.53m | $204.79m | $9.89m |
| PYUSD | 10 | $117.64m | $97.14m | $15.60m |
| USDG | 23 | $54.52m | $52.60m | $1.51m |
| USDT | 10 | $9.06m | $7.84m | $1.20m |
| USDS | 5 | $3.27m | $2.90m | $0.27m |
| FDUSD | 3 | $56.54k | $22.97k | $0 |
| USD1 | 3 | $27.74k | $17.20k | $10.67k |
| **Total** | **109** | **$404.10m** | **$365.31m** | **$28.50m** |

These totals sum reserve rows across the 53-market sample. They are not a measure of immediately withdrawable liquidity, not a bad-debt estimate and not a proof that all collateral is currently eligible for borrowing. Per-market caps, utilization limits, collateral eligibility, elevation groups and obligation health still constrain actual use.

## Preliminary risk assessment
- **Confirmed architecture:** Scope `CappedFloored` with a fixed 0.97 lower bound exists in the sampled PYUSD and USDT reserve price paths.
- **Confirmed defense:** source divergence, source age, reserve price age, TWAP age/divergence and heuristic checks were all passing for the sampled PYUSD and USDT reserves at the collection instant.
- **Conditional risk:** a true depeg below 0.97 may be under-reflected in collateral valuation until other protocol controls, governance changes or market mechanisms intervene. The floor is a deliberate parameter, not evidence of malicious manipulation.
- **Not established:** attacker ability to move the underlying sources, ability to create a persistent depeg, profitability, liquidation bypass under current state, or realizable bad debt.
- **Operational observation:** the trace run found 19 reserve age-check failures, 24 stale reserves and 56 price-usage-blocked reserves across the sampled 306 reserve traces. These require per-reserve triage; they are not all stablecoin-related.

## Next verification tasks
1. Re-run obligation model with corrected elevation-group and `maxLTV=0` handling; inspect reconciliation distribution and retain only fresh, reconciled positions.
2. Independently validate the Scope source/TWAP calculations for all 168 CappedFloored and 233 MostRecentOf entries, not only the two stablecoin examples.
3. Investigate the 19 age-check failures, 24 stale reserves and 56 price-usage-blocked reserves by reserve and operation type.
4. Expand full collateral/debt-pair coverage beyond the bounded sample; reconcile historical obligations whose current pair is no longer represented in the API.
5. Extend EVM verification from the nine Aave V3 markets and 75 sampled Morpho markets to additional chains and market cohorts.

## Reproducibility and source references
- Kamino market API: https://api.kamino.finance/v2/kamino-market
- Kamino public API: https://api.kamino.finance
- KLend source, Obligation state: https://github.com/Kamino-Finance/klend/blob/master/libs/klend-interface/src/state/obligation.rs
- KLend source, LastUpdate and oracle checks: https://github.com/Kamino-Finance/klend/tree/master/programs/klend/src/state
- KLend program: `KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD`
- Solana RPC used for obligation enumeration: https://api.mainnet-beta.solana.com
- Earlier run artifact: https://github.com/Amiru013/defi-lab/actions/runs/50541437577
- Corrected slot-freshness run: https://github.com/Amiru013/defi-lab/actions/runs/50544504746
- Artifact ID: `17331326887`
- Key evidence files: `artifacts/solana/kamino_scope_entry_trees.csv`, `kamino_scope_reserve_traces.csv`, `kamino_scope_reserve_status.csv`, `kamino_reserve_full_stats.csv`, `kamino_obligations_snapshot.json`, `kamino_obligation_positions.csv`, `kamino_stablecoin_depeg_scenarios.csv`.

## Limitations
This is a bounded investigation of one high-priority Kamino market and a sample of other lending markets. It is not a complete scan of all Solana or EVM lending markets. Directory/API discovery results are candidates until market deployments and their relevant state are independently verified. All amounts and statuses are tied to the stated snapshot slots/timestamps.
