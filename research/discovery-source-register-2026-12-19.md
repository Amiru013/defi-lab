# Discovery Source Register — Initial Cross-Network Pass

**Checked:** 2026-12-19  
**Mode:** Documentation review; public/free endpoints only  
**Status:** Source candidates, not yet integrated unless marked otherwise.

## 1. DeFiLlama protocol directory

- Docs: https://api-docs.defillama.com/
- Public endpoint used by the initial collector: https://api.llama.fi/protocols
- Authentication: docs state the free API requires no key.
- Intended use: broad protocol candidate discovery and chain/category hints.
- Limitations: a protocol directory record is not a market deployment, not proof of an active borrow market, and its TVL is not available borrow liquidity. Must be followed by official protocol API and on-chain deployment verification.
- Collector: `scripts/discover_protocol_candidates.py`
- Output: `artifacts/discovery/defillama_protocols_raw.json`, `protocol_candidates.csv`, `discovery_run.json`, SQLite checkpoint.

## 2. Morpho Read API

- Docs: https://docs.morpho.org/api/
- Public base: https://api.morpho.org
- Read API uses GET and does not require an API key for public endpoints.
- Covers Blue markets, Midnight markets, vaults, oracle state, tokens and chains.
- The legacy GraphQL API is scheduled to shut down on 2027-01-31. New integrations should target the Read API, not create new dependency on GraphQL.
- Required next integration: enumerate markets for the in-scope chain IDs; persist market unique keys, loan/collateral assets, LLTV, oracle, IRM, supply/borrow/cash and timestamps; independently verify deployment and selected fields on-chain.

## 3. Aave V3 market data

- Docs: https://aave.com/docs/aave-v3/markets/data
- Reserve docs: https://aave.com/docs/aave-v3/concepts/reserve
- Official market data describes markets, reserves, supply/borrow data, available liquidity, caps, collateral configuration and market mechanics.
- Required next integration: enumerate each in-scope chain market, then verify Pool/PoolAddressesProvider, reserve configuration, token addresses, oracle and reserve data with public RPC at a recorded block.

## 4. Solana discovery

Solana is in scope but the first collector does not enumerate Solana lending markets. A separate adapter is required for protocol registries and program/account state. Directory records alone are insufficient. Candidate protocol integrations should use official program IDs and public RPC reads; record slot, commitment, account owner and source API for each snapshot.

## 5. Source failure policy

Every collector must preserve HTTP status, timeout, retry count, endpoint, retrieval timestamp and error body excerpt where safe. Missing fields remain null. A failed endpoint must not be interpreted as an empty protocol universe.

## 6. Next integration sequence

1. Confirm first DeFiLlama candidate snapshot and preserve it.
2. Integrate Morpho public Read API for all target EVM chains.
3. Integrate Aave official market data and verify deployments via RPC.
4. Add protocol-specific adapters for Compound/Comet, Spark, Venus, Euler, Silo, Fluid, Radiant, Moonwell and smaller discoveries only after identifying authoritative sources.
5. Build Solana adapter(s) for Kamino, Marginfi, Save and additional candidates; do not assume the initial list is complete.
6. Merge all sources into canonical SQLite while preserving source-specific observations and conflict records.
7. Only then begin oracle graph expansion and risk ranking for newly discovered markets.


## 7. Morpho Blue Read API — integrated

- Official reference: https://docs.morpho.org/api/
- Market listing: https://docs.morpho.org/api/blue/list-markets/
- Market state: https://docs.morpho.org/api/blue/get-market-state/
- Market liquidity: https://docs.morpho.org/api/blue/get-market-liquidity/
- Public base: https://api.morpho.org (GET, no key).
- Collector: `scripts/discover_morpho_blue_markets.py`.
- Integration: cursor-paginated Blue market configuration for each requested EVM chain; bounded sample of 15 markets per chain receives state and liquidity enrichment to respect public rate limits.
- Explicit exclusions: Morpho documentation's supported Blue Read API chain list does not include BNB Chain or Solana. An empty BNB filter result is not proof that no Morpho-like lending deployment exists there.
- Amounts are retained as exact raw integer strings. No USD or decimal conversion is inferred without token metadata.
- GraphQL API shutdown is scheduled for 2027-01-31; new collection uses the Read API.

## 8. Aave V3 AaveKit GraphQL API — integrated, pending first CI validation

- Official quickstart: https://aave.com/docs/aave-v3/getting-started/graphql
- Official market data reference: https://aave.com/docs/aave-v3/markets/data
- Public endpoint: https://api.v3.aave.com/graphql (read queries require no key).
- Collector: `scripts/discover_aave_v3_markets.py`.
- Intended fields: market deployment, chain, market size and available liquidity; reserve token metadata, oracle address, aToken/vToken, supply/borrow totals, borrowable liquidity, utilization, LTV, liquidation threshold/bonus, caps and pause/freeze flags.
- Verification limitation: AaveKit is an official indexed data source. It is not a substitute for direct RPC reads of Pool, reserve configuration, token addresses and oracle configuration at a recorded block.
- The collector uses only the GraphQL read query. It does not call transaction-building operations.

## 9. Solana candidate sources — queued for adapter implementation

### Kamino Lend
- Official API docs: https://api.kamino.finance/documentation/
- Documented market endpoint: `GET /v2/kamino-market`.
- Market detail endpoint: `GET /v2/kamino-market/{pubkey}`.
- Reserve metrics: `GET /kamino-market/{pubkey}/reserves/metrics`.
- These are read-only REST endpoints; response schemas and market account keys must be inspected before treating any row as a verified market.

### Project 0 / marginfi v2
- Official program addresses: https://docs.marginfi.com/protocol-overview/program-addresses
- Official architecture: https://docs.marginfi.com/protocol-overview/architecture
- Program ID documented for marginfi v2: `MFv2hWf31Z9kbCa1snEPYctwafyhdvnV7FZnsebVacA`.
- No hosted public REST API is assumed. Discovery should use official SDK/account layouts and public Solana RPC account reads; each bank's oracle and risk configuration must be decoded from program-owned accounts.

### Save (formerly Solend)
- Official docs: https://docs.save.finance/
- Main pool and reserve addresses: https://docs.save.finance/architecture/addresses/mainnet/main-pools
- Program ID documented in access controls: `So1endDq2YkqhipRh3WViPa8hdiSpxWy6z3Z6tMCpAo`.
- Official documentation identifies Pyth and Switchboard oracle program dependencies in the main pool configuration. This is a lead only; per-reserve oracle account addresses and live values must be confirmed from account state.
- Public API docs: https://dev.solend.fi/docs/api/

## 10. Current integration status and non-coverage

The initial DeFiLlama pass and Morpho Blue Read API collector are implemented and have produced a successful run. Aave V3 AaveKit collection is implemented and awaiting its first workflow result. Solana adapters are not yet implemented. None of the API-indexed records should be called on-chain verified until independent RPC checks are attached.
