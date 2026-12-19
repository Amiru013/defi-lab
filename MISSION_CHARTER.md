# DeFi Intelligence Mission Charter

**Status:** Active, evidence-driven research program  
**Owner workspace:** `Amiru013/defi-lab`  
**Operating mode:** Defensive, read-only discovery and local/fork simulation only  
**Initial mission budget per execution:** Up to five hours; never claim continuous background execution unless a runner actually remains active.

## Mission

Discover lending, borrowing, isolated lending, CDP, vault-based and permissionless lending markets across Ethereum, Arbitrum, Base, Optimism, BNB Chain, Polygon and Solana. Trace collateral price dependencies to their terminal sources, measure borrowable liquidity and debt, assess economic oracle risk, validate selected hypotheses in local simulations/forks, and continuously monitor material changes.

## Non-negotiable safety and evidence rules

- No mainnet state-changing transactions, wallet signing, live price manipulation, borrowing, liquidation, asset movement or user targeting.
- Public GET/RPC reads and unsigned simulation calls only. Fork tests must remain local and must not broadcast.
- Never equate a directory listing, TVL, or token price with a verified lending market or borrowable liquidity.
- Never treat missing data as zero. Preserve source failures, conflicting observations, timestamps, block numbers and confidence.
- A vulnerability is not confirmed by static suspicion or a synthetic price path. Separate static review, on-chain verification, simulation, fork validation and confirmed findings.
- No paid APIs, subscriptions or purchases. Use free/public sources with retries and fallbacks.
- Never publish secrets, API keys, wallet credentials or private user data.

## Network scope

| Network | Family | Chain ID / identifier |
|---|---|---|
| Ethereum | EVM | 1 |
| Arbitrum One | EVM | 42161 |
| Base | EVM | 8453 |
| Optimism | EVM | 10 |
| BNB Smart Chain | EVM | 56 |
| Polygon PoS | EVM | 137 |
| Solana Mainnet | Solana | mainnet-beta |

Each deployment and market is a separate record. Cross-chain protocol names must not be deduplicated into one market.

## Workstreams

1. **Protocol discovery:** directories, ecosystem lists, repositories, deployments and small/permissionless protocols.
2. **Official API and registry discovery:** official REST/GraphQL APIs, subgraphs, factories, registries and deployment manifests.
3. **EVM on-chain discovery:** factory events, registries, proxy/implementation resolution, bounded log ranges and verified source.
4. **Solana discovery:** program IDs, reserve/market accounts, oracle accounts and public ecosystem APIs.
5. **Oracle dependency analysis:** consumer -> adapter -> aggregator -> feed/pool/vault/token/bridge source, recording every unresolved edge as incomplete.
6. **Verification and economic analysis:** deduplication, market existence, available borrow liquidity, debt, parameters, historical changes, audits, local simulation and quality control.
7. **Coordinator:** reconcile source conflicts, persist cursors, prevent duplicate work, rank candidates and produce auditable reports.

Parallel agents are used only when an actual execution environment provides them. Otherwise workstreams run sequentially; no fictional agent activity is reported.

## Required market record

At minimum: network, chain ID, protocol, deployment/market address, market type, collateral, debt asset, oracle consumer, underlying sources, supply, borrow, available borrow liquidity, utilization, LTV/LLTV/liquidation threshold, caps, status, block/time, source URLs, verification status and confidence.

## Oracle evidence record

Record consumer and oracle addresses, source type, full dependency edges, aggregation method, number of independent sources, update cadence, TWAP window, staleness and round checks, fallback, circuit breaker, deviation/bounds checks, failure behavior, upgrade/admin controls, DEX liquidity, vault exchange-rate and donation/rebase/slashing dependencies. Incomplete paths remain explicitly `Oracle Dependency Incomplete`.

## Economic analysis

Assess spot/TWAP, LP valuation, vault/ERC4626 exchange rates, LST/LRT/restaking, multi-source correlation, bridged assets and custom oracles. Quantify only where evidence permits: capital/cost bounds, executable liquidity, debt at risk and conditional bad-debt envelopes. All synthetic paths must be labelled conditional and must not imply attacker capability.

## Priority score (research triage only)

- Oracle complexity/dependencies: 25
- Available borrow liquidity: 20
- Outstanding debt: 15
- Source-market and collateral liquidity: 15
- Price validation weaknesses: 15
- Economic/historical evidence: 10

The score is not an exploit probability and must not be used to claim exploitability.

## Persistence and monitoring

SQLite is the canonical store. Keep source snapshots, per-network cursors, source failures, timestamps, block heights, evidence references, changed-market diffs and append-only run metadata. Generated artifacts must be retained and periodically exported to the repository. Do not overwrite historical evidence without keeping the prior snapshot.

## Five-hour execution discipline

Record start/end timestamps and a real execution ID. Reserve the final 15 minutes for QA, report generation, checksums and packaging. Stop discovery at the budget boundary. If the chat runtime cannot remain active, use a real GitHub Actions runner or state clearly that the work is paused; never pretend the chat continued working.

## Completion report

Report source counts (identified/queried/failed), protocols, candidate markets, on-chain verified markets, oracle-classified markets, liquidity/debt verified markets, risk candidates, incomplete investigations, networks and latest block per network. State what is not covered. Final reports are technical English with a Persian executive summary; every important claim has a source reference.

## Current baseline

The repository initially contains a substantial Stellar / YieldBlox / Blend / Reflector investigation and Phase 39 Buff-derived cross-protocol datasets. These are retained as evidence, not treated as proof of full seven-network coverage. The first new cross-network discovery pass uses the free DeFiLlama protocol directory only as a candidate source; protocol directory entries are not market-level on-chain confirmations.
