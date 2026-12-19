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
