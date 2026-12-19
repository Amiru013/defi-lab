# Reflector Pulse v7.1.0 and Blend V2.1 pricing-path source review

**Date:** 2026-12-19  
**Target:** Blend V2.1 Fixed pool oracle adapter `CCVTVW2C...` -> Reflector Pulse `CAFJZQW...`  
**Scope:** source-level defensive review of the public implementation and the live configuration captured in GitHub Actions. No live transaction or price manipulation was performed.

## Executive finding

The Blend V2.1 pool's only configured source is a Reflector Pulse contract. The live Pulse contract WASM hash is:

`25fc306065cbb9b05461db78ec259802cb916053ba5b3ab911b0a72dd1a81439`

This exactly matches the SHA-256 digest published for the official `reflector-pulse-contract_v7.1.0.wasm` release. The source contract version is therefore identified with high confidence.

The Blend adapter has one configured source, not multiple independent oracle providers. Its `max_dev` setting is a **temporal jump guard** in the public Blend aggregator implementation: it compares the newest available price against an older price from the same feed. It is not a cross-provider median or an independent-source quorum. The configured values observed for this pool are 60 for XLM and 20 for USDC and EURC.

The open-source Reflector node implementation has multiple resilience layers: per-node source collection, majority agreement on identical trade-volume samples, and median aggregation across configured price sources. The public node package includes a six-exchange connector. However, the exact off-chain `dataSource` and provider configuration used by the currently running production nodes is not stored in the Pulse contract and has not been independently obtained. The live Pulse contract's base and asset representation is consistent with the USD-denominated generic-asset path, but the precise production node configuration remains an evidence gap.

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

**Source-build caveat:** the deployed adapter WASM hash is recorded in the live snapshot, while the public repository is a source candidate. A reproducible build matching that exact adapter hash has not yet been completed. Treat the above as the semantics of the public implementation, pending byte-for-byte build verification against the deployed adapter.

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
- The exact source commit/build of the deployed Blend adapter WASM.
- The exact production `dataSource` and provider configuration for the Pulse contract.
- Current exchange-by-exchange price dispersion, order-book depth, and venue contribution weights.
- Whether a single exchange, several correlated exchanges, or a stale but quorum-consistent sample could materially affect the Pulse output.
- A profitable borrowing/liquidation path or an amount of bad debt attributable to this oracle.

### Risk classification
- **Single configured upstream source:** confirmed.
- **Distributed oracle-node consensus:** supported by public source; current live node set not independently enumerated.
- **Independent-feed redundancy at the Blend adapter:** absent in the observed adapter configuration.
- **Temporal deviation filter:** confirmed in the public Blend source implementation; exact live WASM build match pending.
- **Exploitability/profit:** not established.

## 6. Next read-only work

1. The updated Soroban probe now requests 20 historical Pulse observations for XLM, USDC, and EURC. Once the new GitHub Actions run completes, compare consecutive valid records and calculate the observed per-round deviations against the 60%/20% settings.
2. Reproduce the Blend adapter build from the public source and compare the resulting WASM hash with the live hash.
3. Identify the production Reflector node version and the exact source/provider configuration for this Pulse feed, if those are publicly disclosed.
4. Compare the Pulse history with independent spot references and record timestamp skew, deviation, and any missing rounds.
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
