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
