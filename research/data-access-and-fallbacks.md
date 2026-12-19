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
