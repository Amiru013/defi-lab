# Stage 2 — Borrower candidate discovery

## Completed
- Retrieved and inspected the successful Stage 1 GitHub Actions artifact.
- Aave: 9 markets and 174 reserve rows across 6 chains.
- Morpho Blue: 7,492 market configurations across 6 chains; dynamic state/liquidity was enriched for 75 sampled markets.
- Venus: pool and market inventory was collected for BNB Chain, Ethereum, and Arbitrum.
- Added a Morpho Blue borrower-position collector using the official public Read API endpoint /v0/blue/markets/{chain}:{market_id}/borrow-positions. It paginates a bounded deterministic market sample and emits candidate borrowers plus API indexed-block metadata.

## Important boundaries
A borrower address with non-zero debt is not necessarily liquidatable. Morpho API pagination is not snapshot-isolated. Do not compare its indexed tip with a different block's oracle or market state and call that an eligibility result.

## Remaining Stage 2 work
- Aave: obtain candidate borrowers from Pool event logs or an indexed activity source, then query userMarketState and confirm healthFactor below 1 at a pinned RPC block.
- Venus: index Mint, Redeem, Borrow, and RepayBorrow events as recommended by Venus docs, then refresh balances through PoolLens/VenusLens and confirm account liquidity and pool-specific restrictions.
- Morpho: expand borrower positions from the initial sample to highest-borrow markets, then validate candidates using the official market-position-health API and direct RPC reads at one block.

## Safety and execution
Read-only discovery only. No private keys, signed transactions, liquidation calls, mempool monitoring, or user-transaction targeting. No claim of profit or eligibility until on-chain verification and a complete cost model support it.
