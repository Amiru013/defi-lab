# Blend V2.1 — Reflector Pulse 20-round history analysis

**Snapshot time:** 2026-12-19 08:57:04 UTC (Soroban read-only simulation)  
**Pulse contract:** `CAFJZQWSED6YAWZU3GWRTOCNPPCGBN32L7QV43XX5LZLFTK6JLN34DLN`  
**Blend V2.1 Fixed pool:** `CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO`  
**Adapter:** `CCVTVW2CVA7JLH4ROQGP3CU4T3EXVCK66AZGSM4MUQPXAI4QHCZPOATS`  
**Method:** unsigned Soroban calls sent only to `simulateTransaction`; no signing, restore, transaction submission, borrowing, swaps, liquidations, or state changes.

## Executive result

The latest GitHub Actions run (run ID `50467871348`, commit `166c4f2120229ce132884ad1301691f27ae02597`) successfully read 21 consecutive Pulse price records for each of XLM, USDC, and EURC. All records were spaced exactly 300 seconds apart, covering 100 minutes from 07:15:00 to 08:55:00 UTC.

Across the most relevant 15-minute window (up to three 300-second intervals, matching the adapter's `MaxAge=900` horizon), the largest observed absolute price change was:

| Asset | Blend `max_dev` | Max absolute change over 1 round | Max over 2 rounds | Max over 3 rounds / 15 min |
|---|---:|---:|---:|---:|
| XLM | 60% | 0.257229% | 0.383096% | 0.433517% |
| USDC | 20% | 0.031661% | 0.033221% | 0.035032% |
| EURC | 20% | 0.014183% | 0.021503% | 0.028414% |

The largest observed 15-minute move used only about 0.72% of the configured XLM threshold, 0.18% of the USDC threshold, and 0.15% of the EURC threshold. No observed round-to-round movement approached the configured temporal guard.

**Interpretation:** this snapshot does not indicate that ordinary observed price movement is being rejected by Blend's temporal `max_dev` check. It does not prove that the guard is effective against every path, that the oracle cannot be manipulated, or that the thresholds are economically appropriate. A gradual move can remain below a per-window threshold, and this analysis covers only one 100-minute historical sample.

## 1. On-chain configuration and observation quality

The Soroban artifact records:
- Pulse contract WASM hash: `25fc306065cbb9b05461db78ec259802cb916053ba5b3ab911b0a72dd1a81439`, matching the previously identified official Reflector Pulse v7.1.0 release digest.
- Pulse resolution: 300 seconds.
- Blend adapter `MaxAge`: 900 seconds.
- Blend adapter source count: one configured Pulse contract.
- Asset thresholds: XLM 60%, USDC 20%, EURC 20%.
- All five configured public Soroban RPC endpoints returned the same latest ledger, 66,075,846, and the same ledger hash.
- The price-history reads succeeded with empty error arrays and returned contiguous 300-second timestamps.

The 21 returned records represent 20 consecutive intervals. The requested history argument was 20; the contract returned 21 records in this run. The analysis uses the records actually returned and labels the count explicitly.

## 2. Full-window price ranges

| Asset | Oldest price (07:15 UTC) | Newest price (08:55 UTC) | Full 100-minute high/low range |
|---|---:|---:|---:|
| XLM | 0.12129179381782 | 0.12150052864082 | 0.698690% |
| USDC | 1.00062798262740 | 1.00031096796544 | 0.037059% |
| EURC | 1.06755499048124 | 1.06695713557364 | 0.057062% |

The high/low range is not a directional return and is not an estimate of manipulation cost. It is included only to describe dispersion inside the observed 100-minute sample.

## 3. Interpretation of the Blend guard

The reviewed public Blend oracle-aggregator implementation compares a new observation with an older observation from the same configured feed. It is not a comparison against an independent second provider. When the configured deviation is exceeded, or a required older record cannot be found, the public implementation returns no price rather than substituting the old value.

Because the adapter's `MaxAge` is 900 seconds and Pulse resolution is 300 seconds, the meaningful historical comparison horizon is at most three intervals (15 minutes). The three-interval results above are therefore more relevant to the configured guard than the 100-minute high/low range.

A low observed deviation relative to a high threshold has two different implications:
1. **Availability:** ordinary observed fluctuations in this sample are unlikely to trip the configured temporal guard.
2. **Integrity:** the guard is permissive and does not provide independent-feed redundancy. It cannot, by itself, establish that a price is economically correct.

The deployed adapter WASM hash is `41df04894bf2d8291492326f7a6ab9c90a90cc9828e31990ce8aeeab42680bfd`. A later GitHub Actions check downloaded the official Blend oracle-aggregator v2.0.0 release WASM (16,039 bytes) and confirmed an exact SHA-256 match with the deployed adapter. The release tag resolves to source commit `b97e0a83283e585ca92016c9388320f210268cf1`. This confirms byte identity with the official release artifact, although an independent source rebuild has not been run. See the [updated pricing-path review](reflector-pulse-v7.1.0-pricing-path-2026-12-19.md).

## 4. Updated pool context

The same run's Blend collector recorded the V2.1 Fixed pool at ledger 66,075,840:
- Pool status: `admin_active`.
- Supplied value: approximately $98.49M.
- Borrowed value: approximately $11.93M.
- Reported utilization: approximately 12.11%.
- Three reserves were priced; none were omitted.
- Collector flags: stale=false; reserve read status=ok.

These are a separate indexed pool snapshot and should not be treated as atomic with the Pulse contract reads, which completed at a later ledger. The prior position-concentration findings remain a distinct economic-risk signal and are not changed by this price-history analysis.

## 5. What this establishes and what remains open

### Established in this run
- 21 contiguous Pulse records per asset were read successfully.
- The sample contains 20 exact 5-minute intervals and no missing timestamps.
- Maximum observed 15-minute deviation was 0.433517% for XLM, 0.035032% for USDC, and 0.028414% for EURC.
- Those observed changes are far below the configured 60% / 20% / 20% thresholds.
- Five public RPC endpoints agreed on the latest ledger hash in the run diagnostics.

### Not established
- An independently reproduced Rust/stellar-cli build from the pinned source commit (the official release artifact itself has been verified byte-identical to the deployed WASM).
- The exact production Reflector node `dataSource` and provider configuration for this Pulse feed.
- Whether the 60% / 20% / 20% limits are economically well-calibrated under severe market stress.
- Exchange-level dispersion, venue depth, source weighting, or the cost to move the published Pulse value.
- Whether a gradual or coordinated multi-round move could affect borrowing or liquidation economics while each individual temporal comparison remains under the configured limit.
- Any profitable manipulation, exploitable lending path, or attributable bad debt.

## 6. Next read-only work

1. Reproduce the Blend oracle-aggregator WASM from a pinned source revision and build toolchain; compare its SHA-256 with the deployed adapter hash.
2. Obtain and verify the exact Reflector production node configuration or explicitly retain it as unavailable.
3. Extend the Pulse history collection over multiple time windows and compare it with independent USD price references; record timestamp skew, outliers, and missing rounds.
4. Review the pool's actual operation paths when the adapter returns no price, distinguishing user-facing liveness effects from liquidation/backstop effects.
5. Keep all mainnet work read-only. Any stress testing must use local simulations and synthetic inputs only.

## Sources and provenance

- GitHub Actions run: https://github.com/Amiru013/defi-lab/actions/runs/50467871348
- Repository collector: `scripts/soroban_oracle_config_probe.mjs`
- Repository pool collector: `scripts/blend_pool_snapshot.py`
- Pulse official release: https://github.com/reflector-network/reflector-contract/releases/tag/v7.1.0_reflector-pulse-contract_cli28.1.0
- Reflector contract source: https://github.com/reflector-network/reflector-contract
- Reflector node source: https://github.com/reflector-network/reflector-node
- Blend oracle aggregator source: https://github.com/blend-capital/oracle-aggregator

**Evidence boundary:** all results in this report are from the supplied workflow artifacts and public source references. This is a dated historical snapshot, not a live market claim.


## 7. Follow-up verification (2026-12-19)

The next Soroban collection completed at 10:15:38 UTC (GitHub Actions run `50475026188`). It collected a second 100-minute window, 08:30–10:10 UTC, with 21 records per asset and exact 300-second intervals. Maximum absolute 15-minute changes were XLM 0.433517%, USDC 0.028328%, and EURC 0.012036%, still far below configured max_dev values of 60%, 20%, and 20%. The latest five RPC diagnostics showed a one-ledger head skew (three endpoints at ledger 66,076,785 and two at 66,076,786); all three price-history reads succeeded without errors.

Separately, GitHub Actions run [50531427392](https://github.com/Amiru013/defi-lab/actions/runs/50531427392) downloaded the official Blend oracle-aggregator v2.0.0 release binary and matched its SHA-256 exactly to the deployed adapter hash. Full provenance and caveats are recorded in the [updated Reflector pricing-path review](reflector-pulse-v7.1.0-pricing-path-2026-12-19.md).
