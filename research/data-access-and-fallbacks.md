# Data Access and Fallback Policy

**Policy:** prefer free, public, read-only sources. Never silently treat a partial response as a complete dataset.

## Stellar sources

| Source | Mainnet availability | Cost / limits | Use |
|---|---|---|---|
| Horizon | `https://horizon.stellar.org` | Public endpoint; rate limits apply | Classic assets, accounts, offers, trades, payments |
| StellarExpert API | `https://api.stellar.expert/explorer/public/` | Endpoint-specific; contract event history is marked paid | Indexed account/asset/contract data only where endpoint is explicitly free |
| Stellar Soroban RPC | Provider-specific on mainnet | No SDF-hosted public mainnet RPC; provider free tiers may require signup/key | Contract state, simulation/read-only invocation, recent events |
| GitHub source/manifests | Public repositories | Free, subject to GitHub limits | Source code, deployment manifests, audits, configuration history |
| Explorer web pages | Public browsing | UI access; API access may be separately paid | Manual cross-check and discovery leads |

## Required fallback behavior

1. Try each configured read endpoint in order.
2. Apply a bounded timeout and retry only transient failures (429, 5xx, connection timeout).
3. Record endpoint, UTC timestamp, request method, status/error, and ledger range.
4. Continue with the next source after failure.
5. Distinguish `complete`, `partial`, `retention_limited`, `paid_endpoint_unavailable`, and `not_found`.
6. Never replace missing on-chain state with an assumption from docs or social posts.
7. Do not submit transactions, sign payloads, or call state-changing methods.

## Current limitation

The initial GitHub workflow runs a Horizon market probe only. It does **not** yet enumerate Soroban pools or read contract storage. Full Blend pool inventory requires a contract-event/indexer source or a Soroban RPC provider with sufficient historical retention. This limitation is explicit, not a reason to fabricate an inventory.


## Public Stellar Index API (added 2026-12-19)

The Stellar Index landing page advertises anonymous public API reads at a published rate limit of 1,000 requests per minute per IP. The API base is `https://api.stellarindex.io`. The Blend collector uses:
- `GET /v1/lending/protocols` for aggregate protocol totals and exclusions;
- `GET /v1/lending/pools` for the recent Blend pool directory;
- `GET /v1/lending/pools/{pool}/reserves` for per-pool reserve state.

**Completeness warning:** the server source documents `GET /v1/lending/pools` as one row per Blend pool seen in the trailing seven-day auction stream. The explorer page additionally says a pool appears once an indexed auction or position exists. It is not a full factory-event census. Blend V1 and V2 are combined in the `blend` protocol aggregate, and aggregate totals may be lower bounds when a pool or reserve is excluded. Do not treat a short list, missing row, null USD value, or failed read as zero exposure.

The collector is `scripts/blend_pool_snapshot.py`. It reads seeded legacy V2 pools and the reported V2.1 fixed pool from repository CSVs, queries them individually, preserves raw responses/errors, and writes JSON/CSV artifacts. Set `STELLAR_INDEX_API_URLS` to a comma-separated list of API base URLs to enable endpoint fallback. The public API hostname could not be resolved from the assistant's execution environment on 2026-12-19, so no live balances are claimed until the workflow or a local run produces an artifact.

Sources:
- Public API and anonymous rate limit: https://stellarindex.io/
- Blend pool list semantics: https://github.com/Stellar-Index/StellarIndex/blob/main/internal/api/v1/lending.go
- Blend UI coverage note: https://stellarindex.io/lending/blend/
- Blend API implementation notes: https://github.com/Stellar-Index/StellarIndex/blob/main/docs/protocols/blend.md


## Additional Stellar oracle endpoints verified — 2026-12-19

The Blend collector now uses these additional public Stellar Index endpoints:

- `GET /v1/oracle/latest?asset=<SAC-or-asset-id>`: latest indexed on-chain oracle observation per source/quote. The response includes source, publishing contract, quote asset, price, timestamp, and quality flags. For USTRY, the latest observed source was `reflector-dex` at contract `CALI2...`, quoted in USDC SAC.
- `GET /v1/contracts/<contract-id>/wasm`: current deployed WASM hash, export names, source note, and TTL metadata.
- `GET /v1/contracts/<contract-id>/code-history`: version history and ledger ranges used to compare current WASM against the latest recorded version.

Horizon's public GET endpoints are also used for both sides of each market:

- `GET /order_book`: aggregated bids and asks.
- `GET /offers`: individual resting offers, including seller accounts, amount, price, and last-modified time. This is necessary to detect concentration hidden by aggregated depth.
- `GET /offers/<offer-id>/trades`: historical fills for a specific offer.
- `GET /operations/<operation-id>` and `GET /transactions/<hash>`: resolve an unusual offer fill to its operation and transaction.
- `GET /trades`: recent executed trades. The collector records `trade_type` so liquidity-pool trades are not confused with order-book trades.

For Soroban storage, the repository's `scripts/soroban_oracle_config_probe.mjs` uses public RPC fallbacks and unsigned `simulateTransaction` calls only. It never signs, restores, or submits. This is the preferred route for reading adapter `oracles`, `asset_configs`, and `max_age` storage, and selected `lastprice` / `prices` methods. If a method fails on one RPC, the script tries the next configured endpoint and records the errors. A failed query is not interpreted as an absent oracle or a zero price.

Important source distinction: `/v1/oracle/latest` reports the latest indexed source observation; it does not, by itself, prove that a given lending adapter has configured that source. The adapter's own on-chain storage must be read separately and matched by `oracle_index`.


## Soroban contract-instance and circuit-breaker storage reads

The Soroban probe now uses `getLedgerEntries` with XDR-encoded `LedgerKey.contractData` keys. It reads the special contract-instance key to recover instance storage (for example `DEFOrcl`, `USDCOrcl`, `Base`, and `Decimals`) and queries asset-scoped `AggregatorDataKey` variants (`AssetConfig`, `CircuitBreakerStatus`, `CircuitBreakerTimeout`, and `Blocked`) under both persistent and temporary durability. These are read-only RPC calls. Missing entries are reported as absent, not converted to false or zero; only an explicit decoded boolean is treated as a value. The current YieldBlox custom oracle instance confirms `DEFOrcl=CALI2...` and `USDCOrcl=CAFJZQ...`; one explicit `Blocked(USDC_SAC)=false` entry was found. The absence of other per-asset entries is not proof of their effective state if the contract applies defaults or derives state elsewhere.


## Per-account reserve positions (read-only)

The Blend snapshot now also queries `GET /v1/lending/pools/{pool}/top-accounts?side=supply|borrow&asset={C-strkey}&limit=100` for the targeted USTRY pools and the newer YieldBlox XLM/EURC/USDC/AQUA reserves. Each row is one account's position in one reserve, not an account-wide total. The endpoint reports the as-of ledger, lower-bound status, excluded positions, unattributed reserve totals, and per-position last-modified ledger. When an asset filter is present, rows rank by underlying token amount within that reserve; without the filter they rank by USD value. Treat a lower-bound result or any excluded/unattributed amount as incomplete, and do not infer the absence of borrowers from a partial response.
