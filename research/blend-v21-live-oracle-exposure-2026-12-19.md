# Blend V2.1 live oracle and exposure follow-up

**Snapshot:** 2026-12-19 08:51:57 UTC (pool/index data); Soroban configuration probe completed at 08:52:40 UTC  
**Network:** Stellar Mainnet  
**Method:** public Stellar Index API plus Soroban `simulateTransaction` and `getLedgerEntries`; no signing, transaction submission, borrowing, swaps, liquidations, or state-changing calls.

## Executive summary

The active Blend V2.1 Fixed lending pool `CBAKAZUEJ...` is a materially larger live market than the older YieldBlox incident pool. The latest collector snapshot reports approximately **$98.86M supplied** and **$11.94M borrowed** across three reserves. The pool is `admin_active`; all three reserves are enabled and non-archived in the snapshot.

The pool's oracle adapter `CCVTV...` has **one configured oracle source**, `CAFJZQ...`, with a 300-second resolution. Its stored `MaxAge` is 900 seconds. The per-asset `max_dev` settings are 60 for XLM and 20 for USDC and EURC. These are configuration facts, not proof of a currently exploitable price path. The exact deployed WASM semantics and the upstream Reflector aggregation methodology still require independent source/build verification.

The strongest newly observed economic risk is **position concentration**, not a demonstrated oracle exploit:
- One account represents about **99.59% of the USDC debt** (approximately $11.76M of $11.82M).
- One account represents about **99.75% of XLM supplied** (approximately $84.97M of $85.18M).
- One account represents about **93.08% of USDC supplied**.
- One account represents about **75.20% of EURC supplied**.

This creates substantial dependency on a small number of counterparties and makes pool-wide utilization, withdrawal liquidity, and liquidation/backstop resilience sensitive to a small number of positions. Concentration alone is not a vulnerability and does not establish that any account is malicious.

**Verdict:** live, sizeable Blend V2.1 market confirmed; single-source Reflector dependency confirmed; concentrated reserve positions confirmed; current oracle manipulation profitability **not established**.

## 1. Live pool snapshot

Pool: `CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO`  
Oracle adapter: `CCVTVW2CVA7JLH4ROQGP3CU4T3EXVCK66AZGSM4MUQPXAI4QHCZPOATS`  
As-of ledger: 66,075,790 (pool/reserve snapshot); top-account records are between ledgers 66,075,746 and 66,075,793.

| Reserve | Supplied (USD) | Borrowed (USD) | Oracle price (USD) | Collateral factor | Liability factor |
|---|---:|---:|---:|---:|---:|
| USDC | $13,626,451.35 | $11,817,218.08 | 0.999915 | 0.95 | 0.95 |
| XLM | $85,180,725.58 | $80,904.54 | 0.121643 | 0.75 | 0.75 |
| EURC | $52,184.65 | $41,783.07 | 1.064710 | 0.95 | 0.95 |
| **Total** | **$98,859,361.58** | **$11,939,905.69** | — | — | — |

The pool-level utilization reported by the indexer is 12.08%. Reserve-level figures and pool-level figures are retained separately; they should not be recomputed by summing ratios.

## 2. Oracle configuration confirmed on-chain

A fresh Soroban probe queried the adapter directly. The `oracles` view returned exactly one entry:

- Source contract: `CAFJZQWSED6YAWZU3GWRTOCNPPCGBN32L7QV43XX5LZLFTK6JLN34DLN`
- Index: 0
- Resolution: 300 seconds
- Source decimals: 14
- Base: USD
- Adapter output decimals: 7
- `MaxAge`: 900 seconds

Asset configuration returned:

| Asset | Oracle index | max_dev |
|---|---:|---:|
| XLM SAC | 0 | 60 |
| USDC SAC | 0 | 20 |
| EURC SAC | 0 | 20 |

The adapter's `lastprice` views were successfully simulated for all three assets. The returned raw values decode to approximately:
- XLM: $0.1215191
- USDC: $1.0003079
- EURC: $1.0669695

These observations were timestamped 2026-12-19 08:50 UTC. The separate reserve snapshot's indexed prices are slightly earlier and differ slightly; do not combine them as if they were one atomic snapshot.

**Important interpretation:** one configured oracle source means the adapter has no independent second source in its own `oracles` list. It does not by itself prove that the upstream source has only one market input. The source contract's own aggregation, venue coverage, liquidity filters, and circuit breakers must be checked separately. Likewise, `max_dev` is a stored parameter; its actual comparison logic must be matched to the exact deployed WASM hash before drawing conclusions.

Deployed adapter WASM hash: `41df04894bf2d8291492326f7a6ab9c90a90cc9828e31990ce8aeeab42680bfd`.

## 3. Position concentration

The top-account endpoint returned complete, non-lower-bound reserve-specific position lists for the selected V2.1 reserves in this run. These are positions in one reserve, not account-wide portfolio totals.

| Side | Asset | Positions returned | Largest position share | Largest position value |
|---|---|---:|---:|---:|
| Borrow | USDC | 24 | 99.5888% | $11,763,724.60 |
| Borrow | XLM | 5 | 99.3276% | $80,186.29 |
| Borrow | EURC | 7 | 85.2715% | $35,629.07 |
| Supply | XLM | 42 | 99.7530% | $84,970,344.66 |
| Supply | USDC | 60 | 93.0762% | $12,682,987.45 |
| Supply | EURC | 15 | 75.2022% | $39,244.02 |

The largest USDC borrower is `GCTSFIICPYZW2R6HWA25IWDHQYSFBJJUAXVYHGUQ7K64G54ZQ6OOJUF6`. The largest XLM supplier is the same account shown at rank 1 in the XLM supply list; see the attached `blend_top_accounts_snapshot.csv` artifact for the exact account key and all rows.

These concentration readings are a risk signal for counterparty concentration and liquidity stress. They are not evidence of a protocol exploit, oracle manipulation, or an account's intent. The indexer reports reserve-level position amounts and shares; it does not establish the beneficial owner or off-protocol hedges of an account.

## 4. What the current evidence does and does not establish

### Confirmed
- The V2.1 Fixed pool is active and has three enabled reserves in the snapshot.
- The pool is backed by one configured oracle adapter address.
- That adapter has one configured source contract at 300-second resolution.
- The adapter's `MaxAge` is 900 seconds.
- XLM, USDC, and EURC all returned current `lastprice` results in read-only simulation.
- The reserve-specific position lists returned without lower-bound or excluded-position flags in this run.
- Position concentration is exceptionally high in the USDC debt and XLM supply reserves.

### Not established
- That the Reflector source can be economically manipulated at a profit.
- That its upstream market inputs are all thin, correlated, or controlled by one actor.
- That the `max_dev` check can be bypassed in this particular deployed build.
- That a flash loan or temporary liquidity event can affect the feed and be monetized before the pool updates.
- That the dominant supplier or borrower is one beneficial owner, or that its positions are coordinated.
- That all Blend V2/V2.1 pools have been enumerated. The public pool directory is activity-indexed, not a complete factory census.

## 5. Collector run quality and limitations

GitHub Actions run 65 completed on commit `ed1d3f7012d378eb57d77eb76418d18d1b058719`. All three jobs completed and uploaded artifacts:

- `blend-pool-snapshot` (437,267 bytes)
- `soroban-oracle-config` (47,601 bytes)
- `stellar-horizon-probe` (38,668 bytes)

The Soroban probe reported 16 contracts, 109 method queries, 99 simulated calls, and five reachable RPC endpoints. The Blend collector processed 21 known/discovered pools, including 17 from the activity directory. It recorded two 404 responses for asset metadata lookups; these are not evidence of missing reserves or zero balances.

The workflow uses `continue-on-error: true` for the Horizon and Blend collection steps. Therefore a green workflow status alone does not prove that every individual request succeeded. The collector's JSON error list and per-row status fields must be inspected. This run's pool inventory remains partial by design: the activity directory covers pools seen in its recent auction stream, while historical seed pools are not a complete factory-event enumeration.

## 6. Next defensive verification steps

1. Match the exact adapter WASM hash to a reproducible source revision and inspect its `max_dev`, missing-round, timestamp, and fallback behavior.
2. Resolve `CAFJZQ...` to its exact deployed WASM and source version; enumerate its configured upstream feeds and market inputs.
3. Compare XLM, USDC, and EURC observations across independent public sources and quantify timestamp skew, deviation, and stale-data handling.
4. Verify whether the Reflector external source uses market depth, minimum-volume, outlier, and venue-diversity filters. Treat public documentation as a hypothesis until matched to the deployed build.
5. Independently enumerate V2.1 factory deployment events and compare the resulting pool list with the activity-indexed directory.
6. Reconcile top-account position amounts against direct pool storage or a second indexer before using concentration as a hard economic input.
7. Keep all work read-only on mainnet. Any stress tests should be local simulations with synthetic data, not live price or liquidity manipulation.

## Sources

- Live pool and reserve API: https://api.stellarindex.io/v1/lending/pools/CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO/reserves
- Top USDC borrower positions: https://api.stellarindex.io/v1/lending/pools/CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO/top-accounts?side=borrow&asset=CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75&limit=100
- Top XLM supplier positions: https://api.stellarindex.io/v1/lending/pools/CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO/top-accounts?side=supply&asset=CAS3J7GYLGXMF6TDJBBYYSE3HQ6BBSMLNUQ34T6TZMYMW2EVH34XOWMA&limit=100
- Blend V2.1 mainnet deployments: https://docs.blend.capital/mainnet-deployments
- Blend V2.1 deployment discussion: https://github.com/blend-capital/blend-contracts-v2/discussions/64
- Blend V2.1 oracle adapter source candidate: https://github.com/blend-capital/oracle-aggregator
- Reflector oracle documentation: https://reflector.network/
- GitHub Actions run 65: https://github.com/Amiru013/defi-lab/actions/runs/50467490322
- Artifact: blend-pool-snapshot, run 65; soroban-oracle-config, run 65; stellar-horizon-probe, run 65.


## 7. Source-code follow-up (2026-12-19)

A deeper review after this snapshot identified the configured upstream feed as **Reflector Pulse v7.1.0**: the live Pulse contract WASM hash exactly matches the official release asset digest. The public Reflector node implementation includes a multi-exchange connector, median aggregation with a 4% outlier filter, and majority agreement on identical volume samples across nodes. The exact production node configuration for this Pulse contract remains off-chain and unverified.

The public Blend `oracle-aggregator` implementation's `max_dev` is a temporal check against an older price from the same feed, not a comparison against a second independent oracle. It returns no price if the temporal deviation exceeds the configured bound or if it cannot find an older record. For this pool, the live settings remain XLM 60%, USDC 20%, and EURC 20%. The deployed adapter WASM has not yet been reproducibly rebuilt to confirm byte-for-byte source equivalence.

The source-level methodology, exact Pulse release match, code paths, and caveats are documented in [Reflector Pulse v7.1.0 pricing-path review](reflector-pulse-v7.1.0-pricing-path-2026-12-19.md). The collector has been updated to request 20 historical Pulse observations for XLM, USDC, and EURC; the new run is tracked here: https://github.com/Amiru013/defi-lab/actions/runs/50467871348.
