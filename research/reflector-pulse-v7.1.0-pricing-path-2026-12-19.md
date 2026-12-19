# Reflector Pulse v7.1.0 and Blend V2.1 pricing-path source review

**Date:** 2026-12-19  
**Target:** Blend V2.1 Fixed pool oracle adapter `CCVTVW2C...` -> Reflector Pulse `CAFJZQW...`  
**Scope:** source-level defensive review of the public implementation and the live configuration captured in GitHub Actions. No live transaction or price manipulation was performed.

## Executive finding

The Blend V2.1 pool's only configured source is a Reflector Pulse contract. The live Pulse contract WASM hash is:

`25fc306065cbb9b05461db78ec259802cb916053ba5b3ab911b0a72dd1a81439`

This exactly matches the SHA-256 digest published for the official `reflector-pulse-contract_v7.1.0.wasm` release. The source contract version is therefore identified with high confidence.

The Blend adapter has one configured source, not multiple independent oracle providers. Its `max_dev` setting is a **temporal jump guard** in the public Blend aggregator implementation: it compares the newest available price against an older price from the same feed. It is not a cross-provider median or an independent-source quorum. The configured values observed for this pool are 60 for XLM and 20 for USDC and EURC.

The open-source Reflector node implementation has multiple resilience layers, including per-node source collection and majority agreement on identical trade-volume samples. **Version correction:** the latest public node release candidate identified on 2026-12-19 (`v0.14.0-rc9`) uses volume-weighted pricing for the `exchanges` source, with a 15% cross-exchange outlier guard; it does not use a median as the final exchange-source price. Its connector also documents conditional USDC/USDT-at-par behavior when an exchange has no stablecoin/USD rate market. See [the version-pinned node and stablecoin-conversion review](reflector-node-v0.14.0-rc9-source-review-2026-12-19.md). The exact off-chain `dataSources` and provider configuration used by the currently running production nodes is not stored in the Pulse contract and has not been independently obtained. The live Pulse contract's base and asset representation is consistent with the USD-denominated generic-asset path, but the precise production node configuration remains an evidence gap.

**Verdict:** no confirmed profitable manipulation. The important risk is narrower and more accurately described as a single-source lending adapter consuming a distributed oracle feed, protected by a relatively permissive per-asset temporal deviation check. This is an oracle-dependency and parameter-risk finding, not a confirmed exploit.

## 1. Exact deployed Pulse version match

Live Soroban instance storage for `CAFJZQWSED6YAWZU3GWRTOCNPPCGBN32L7QV43XX5LZLFTK6JLN34DLN` reported WASM hash:

`25fc306065cbb9b05461db78ec259802cb916053ba5b3ab911b0a72dd1a81439`

GitHub's official Reflector contract release metadata publishes the same digest for:

- Release: `v7.1.0_reflector-pulse-contract_cli28.1.0`
- Asset: `reflector-pulse-contract_v7.1.0.wasm`
- SHA-256: `25fc306065cbb9b05461db78ec259802cb916053ba5b3ab911b0a72dd1a81439`

This is a bytecode hash match, not just a contract name or version string.

The Pulse contract exposes read methods such as `base`, `assets`, `resolution`, `last_timestamp`, `lastprice`, and `prices`, and an authorized `set_price` method. Price aggregation itself is not performed by the Pulse contract; the contract stores price updates submitted by the oracle node system.

## 2. Blend adapter semantics: max_dev is temporal

The deployed Blend pool adapter's live state showed:
- One oracle entry: Reflector Pulse `CAFJZQ...`
- Pulse resolution: 300 seconds
- Adapter `MaxAge`: 900 seconds
- XLM `max_dev`: 60
- USDC `max_dev`: 20
- EURC `max_dev`: 20

The public Blend `oracle-aggregator` source implementation documents and implements the following behavior in `src/price_data.rs`:

1. Read the newest available price from the configured oracle, walking backward by the oracle's resolution while the record is missing and while the search remains within `max_age`.
2. If `0 < max_dev < 100`, look for an older price record from the **same oracle**.
3. Compare the absolute difference between the newest and older values against `old_price * max_dev / 100`.
4. Return `None` if the difference exceeds the configured bound.
5. Also return `None` if no older price can be found to validate the bound.

For this pool, the public implementation therefore describes a comparison against a prior Pulse observation, not an independent second feed. With 900 seconds max age and 300 seconds resolution, the search is limited to a small historical window. The configured 60% XLM and 20% stablecoin thresholds are wide bounds for a per-update change check.

The code does not replace a rejected new price with the old price; it returns no price. That is a fail-closed behavior for price validity, but may affect protocol liveness if the lending pool requires a valid oracle price for an operation.

**Binary provenance update (2026-12-19):** the deployed adapter hash has now been compared against the official Blend oracle-aggregator v2.0.0 release asset. GitHub Actions downloaded the official 16,039-byte WASM and calculated SHA-256 `41df04894bf2d8291492326f7a6ab9c90a90cc9828e31990ce8aeeab42680bfd`, exactly matching the deployed adapter. The release tag `v2.0.0_oracle-aggregator_cli22.0.1` resolves to source commit `b97e0a83283e585ca92016c9388320f210268cf1`. This establishes byte-for-byte identity with the official release artifact and pins the corresponding source revision. It is not a separately reproduced source build; the official release artifact is the byte-identical object used for comparison.

## 3. Reflector node aggregation path in the public implementation

The public `reflector-node` package currently declares:
- `@reflector/reflector-exchanges-connector` v2.1.1
- `@reflector/reflector-stellar-connector` v4.3.0
- `@reflector/reflector-shared` v7.2.0

Its data-source manager maps `exchanges` to the exchanges connector and Stellar network sources such as `pubnet` to the Stellar connector. The default base for `exchanges` is generic USD; the default base for `pubnet` is Stellar USDC.

### Exchange connector

The published v2.1.1 README documents spot-candle inputs from:
- Binance
- Bybit
- Coinbase
- Gate
- Kraken
- OKX

The node price manager converts each source's `volume / quoteVolume` into a VWAP, takes the median across configured sources, and removes values more than 4% away from the median before recalculating it. A provider that fails or times out contributes zero-volume data rather than silently fabricating a price. The connector's overall fetch deadline is 45 seconds.

### Node-to-node agreement

The public node price manager compares the volume and quote-volume sample for each asset and source across cluster nodes. A sample is retained only when a majority of the configured node set reports identical values. If a majority is not possible, the sample is skipped. The implementation then chooses the most frequent agreement set for the relevant time window.

This is distinct from the adapter's `max_dev` check:
- Reflector node consensus compares matching samples across nodes.
- Reflector's median logic compares the price estimates across configured data sources.
- Blend's `max_dev` compares a new Pulse price against an older Pulse price.

These are separate layers and must not be conflated.

## 4. What is known about the active Blend V2.1 path

On-chain configuration shows the Pulse base is generic USD and its asset identifiers include generic symbols `Other:XLM`, `Other:USDC`, and `Other:EURC`. The adapter maps the Blend reserve assets to those generic Pulse symbols.

This is consistent with a USD-denominated external market-data path. It is not the same as the Stellar connector's `pubnet` path, whose default base is Stellar USDC and whose tracked assets are Stellar assets.

However, the node's production `app.config.json`, including the exact `dataSource` and `providers` block for this Pulse contract, is not present in the on-chain contract state. The public repository proves what the published code can do, not which optional provider configuration is currently deployed on each production node. The exact exchange list, provider inclusion/exclusion, and live node quorum membership therefore remain unverified.

## 5. Security interpretation

### Confirmed
- The Blend V2.1 Fixed pool adapter has one configured Pulse source.
- The live source's bytecode matches official Reflector Pulse v7.1.0.
- Pulse uses 300-second resolution; Blend adapter MaxAge is 900 seconds.
- The observed Blend adapter values are XLM 60%, USDC 20%, EURC 20%.
- Public Blend aggregator source implements `max_dev` as a same-feed historical comparison.
- Public Reflector node source includes multi-exchange aggregation and majority agreement across nodes.

### Not confirmed
- Whether a separate, independently reproduced build from the pinned source commit yields the same official release bytes (the official release artifact itself is an exact match).
- The exact production `dataSource` and provider configuration for the Pulse contract.
- Current exchange-by-exchange price dispersion, order-book depth, and venue contribution weights.
- Whether a single exchange, several correlated exchanges, or a stale but quorum-consistent sample could materially affect the Pulse output.
- A profitable borrowing/liquidation path or an amount of bad debt attributable to this oracle.

### Risk classification
- **Single configured upstream source:** confirmed.
- **Distributed oracle-node consensus:** supported by public source; current live node set not independently enumerated.
- **Independent-feed redundancy at the Blend adapter:** absent in the observed adapter configuration.
- **Temporal deviation filter:** confirmed in the public Blend source implementation; deployed WASM matches the official v2.0.0 release artifact byte-for-byte.
- **Exploitability/profit:** not established.

## 6. Next read-only work

1. Two separate 100-minute Pulse history windows have now been collected; continue sampling over multiple market regimes and compare them with independent USD references.
2. Identify the production Reflector node version and the exact source/provider configuration for this Pulse feed, if those are publicly disclosed.
3. Quantify exchange-level dispersion, venue depth, source weighting, and timestamp skew where independent public data permits.
4. Review the pool's actual operation paths when the adapter returns no price, distinguishing user-facing liveness effects from liquidation/backstop effects.
5. Keep all verification read-only. Any stress testing should use a local simulation with synthetic prices and must not submit market transactions or alter live liquidity.

## Sources

- Official Reflector Pulse v7.1.0 release and WASM digest: https://github.com/reflector-network/reflector-contract/releases/tag/v7.1.0_reflector-pulse-contract_cli28.1.0
- Reflector contract source: https://github.com/reflector-network/reflector-contract
- Reflector node source: https://github.com/reflector-network/reflector-node
- Reflector exchanges connector v2.1.1: https://github.com/reflector-network/reflector-exchanges-connector/tree/v2.1.1
- Reflector Stellar connector v4.3.0: https://github.com/reflector-network/reflector-stellar-connector/tree/v4.3.0
- Blend oracle aggregator source: https://github.com/blend-capital/oracle-aggregator
- Blend V2.1 live deployments: https://docs.blend.capital/mainnet-deployments
- Live GitHub Actions run with new history probes: https://github.com/Amiru013/defi-lab/actions/runs/50467871348


## 7. Official deployed adapter release binary verification (2026-12-19)

The deployed Blend V2.1 adapter WASM hash was independently compared with the official Blend release asset:

- Official release: `v2.0.0_oracle-aggregator_cli22.0.1`
- Release asset: `oracle-aggregator_v2.0.0.wasm`
- Official source tag resolves to commit: `b97e0a83283e585ca92016c9388320f210268cf1`
- Downloaded release asset size: 16,039 bytes
- Downloaded release asset SHA-256: `41df04894bf2d8291492326f7a6ab9c90a90cc9828e31990ce8aeeab42680bfd`
- On-chain deployed adapter SHA-256: `41df04894bf2d8291492326f7a6ab9c90a90cc9828e31990ce8aeeab42680bfd`

The values match exactly. The check was performed by GitHub Actions run [50531427392](https://github.com/Amiru013/defi-lab/actions/runs/50531427392). Its job downloaded the official asset, computed SHA-256, printed the 16,039-byte size and matched the deployed hash.

This resolves the prior uncertainty about whether the public Blend `oracle-aggregator` source revision corresponds to the deployed adapter: the official release artifact is byte-identical to the on-chain binary, and the release tag pins the source commit above. The verification is an artifact-to-deployed-binary comparison, not an independently reproduced Rust/stellar-cli build.

## 8. Second Pulse history window (2026-12-19 10:15 UTC)

A later successful Soroban collection (GitHub Actions run `50475026188`, artifact `soroban-oracle-config`) read another 21 contiguous records per asset, spanning 08:30:00–10:10:00 UTC. Each adjacent record is exactly 300 seconds apart; no missing intervals were found.

| Asset | max_dev | Max absolute change over 1 round | Max over 2 rounds | Max over 3 rounds / 15 min | Full 100-minute high/low range |
|---|---:|---:|---:|---:|---:|
| XLM | 60% | 0.375781% | 0.407049% | 0.433517% | 1.278235% |
| USDC | 20% | 0.028701% | 0.030226% | 0.028328% | 0.035172% |
| EURC | 20% | 0.008138% | 0.010517% | 0.012036% | 0.018300% |

The largest 15-minute movement again remained far below each configured threshold. For this window, the five RPC diagnostics were not perfectly synchronized: three endpoints reported ledger 66,076,785 and two reported 66,076,786. All three price-history view calls succeeded without errors and returned exact 300-second intervals. This one-ledger head skew is recorded as RPC timing variance, not a price-history gap.

The Pulse instance itself was read at ledger 66,076,790 and retained the same official v7.1.0 WASM hash. This is a second historical sample, not a continuous or statistically sufficient market study. It still does not establish that the price source cannot be manipulated, and it does not reveal the production node provider configuration.


## 9. Versioned node implementation correction

The older node aggregation summary in Section 3 must not be treated as the current public implementation. The latest public release candidate identified during follow-up research is Reflector node `v0.14.0-rc9` (source commit `1a21274d97d3f4ddf89e607ca5880637067f5a71`), with exchanges connector `v2.2.1`. Its exchange-source pricing is volume-weighted, uses a 15% exchange outlier guard, and includes a conditional stablecoin quote conversion path. The exact deployed production node version and providers list remain unverified. Full source-level details and conditional depeg scenarios are in [the dedicated v0.14.0-rc9 review](reflector-node-v0.14.0-rc9-source-review-2026-12-19.md).
