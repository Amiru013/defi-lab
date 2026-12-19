# Morpho sUSDS/USDT — Old/New Market, Oracle and Migration Review

**Review date:** 2026-12-19  
**Mode:** public-source review and report-data reconciliation only. No transactions, Safe signatures, deployments, vault writes or live migration actions were performed.

## 1. Finding: the Phase 39 priority market is the NEW capped-USDT market

The Phase 39 database contains two distinct sUSDS/USDT markets. They share USDT as loan token, sUSDS collateral, the AdaptiveCurve IRM and 96.5% LLTV, but use different oracles:

| | Old market | New market |
|---|---|---|
| Market ID | `0x3274643db77a064abd3bc851de77556a4ad2e2f502f4f0c80845fa8f909ecf0b` | `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96` |
| Oracle | `0x0C426d174FC88B7A25d59945Ab2F7274Bf7B4C79` | `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C` |
| Oracle design | DAI/USD, uncapped USDT (as described by migration source); dependency still unresolved in Phase 39 DB | sUSDS redemption × USDS/USD ÷ capped USDT/USD |
| Phase 39 borrow | $3.106M | $22.509M |
| Phase 39 available liquidity | $0.747M | $6.523M |
| Phase 39 utilization | 80.62% | 77.53% |
| Evidence level | Morpho API record only | Direct on-chain params/oracle verification at block 26,662,725 |

The public Soter Labs deployment and allocator repositories explicitly identify these as the old and new markets. The new market is the market ranked #1 in the Phase 39 priority CSV. It is not the old market.

## 2. New market oracle path

The immutable oracle configuration recorded in the Phase 39 evidence is:

`sUSDS convertToAssets(1e18) × Chainlink USDS/USD ÷ CappedOracleFeed(Chainlink USDT/USD, max=$1)`

- Base vault: sUSDS `0xa3931d71877c0e7a3148cb7eb4463524fec27fbd`.
- Base feed: Chainlink USDS/USD `0xff30586cd0f29ed462364c7e81375fc0c71219b1`.
- Quote feed: `0x533244d8b685a9CA031f06130B38D718c489E4c6`, a CappedOracleFeed wrapping Chainlink USDT/USD `0x3E7d1eAB13ad0104d2750B8863b489D65364e32D`.
- Cap: `1e8` ($1.00 at 8 decimals).
- Conversion sample: `1e18` sUSDS.
- Quote vault: zero; no quote-vault conversion.
- Market LLTV: 96.5%.

The cap is one-sided: `min(USDT/USD, $1.00)`. It binds when USDT is above $1.00; below $1.00 the actual lower price passes through. The deployment's stated rationale is to avoid an appreciating USDT making the USDT-denominated sUSDS collateral price fall artificially, while allowing a USDT depeg to be reflected in the quote conversion.

## 3. CappedOracleFeed review

The public source `soterlabs/capped-oracle-feed` shows:
- `source` and `maxPrice` are immutable.
- No owner, admin or upgrade function exists.
- Constructor requires a nonzero source, 8 decimals and a positive cap.
- `latestRoundData()` passes round metadata through and changes only `answer` when it exceeds the cap.
- The wrapper itself explicitly omits staleness and validity checks; its source comment says consumers should apply them.

Morpho's public `ChainlinkDataFeedLib.getPrice` independently states that it rejects negative answers but accepts zero. It reads `latestRoundData()` without checking `updatedAt`, `answeredInRound`, heartbeat or min/max bounds; the library documents that it relies on Chainlink feed guarantees.

### Consequences to test

1. **Stale positive answer:** accepted by both wrappers unless the upstream feed itself stops returning it. No explicit max-age is enforced by this oracle path.
2. **Zero USDS/USD answer:** accepted by the Morpho library and can make the oracle's numerator and collateral price zero.
3. **Zero USDT/USD answer:** the quote feed is in the denominator; a zero value can cause division-by-zero revert rather than a zero price.
4. **Negative answer:** CappedOracleFeed passes it through, but Morpho's library rejects it.
5. **USDT below $1:** no floor is applied; the quote price is not clamped upward. This is intentional per deployment documentation, but must be included in depeg and liquidation simulations.

These are source-level behaviors, not proof that the upstream Chainlink feeds have violated their heartbeat or that an attacker can set their answers.

## 4. Corrected sUSDS donation assessment

The fact that Morpho calls ERC4626 `convertToAssets` confirms a vault-rate dependency, not a generic donation vulnerability.

The public Sky sUSDS implementation source calculates `convertToAssets(shares)` from the savings-rate accumulator (`chi`, `ssr`, `rho`) and elapsed time. `totalAssets()` delegates to this calculation. The conversion does not use the raw USDS balance of the sUSDS contract. Therefore, a direct USDS donation to the sUSDS contract does not, under this implementation, directly change the share conversion rate.

The privileged `file("ssr", ...)` path and UUPS upgrade authorization are controlled by `wards`; these are governance/privileged-control assumptions, not ordinary public-user donation paths. The implementation slot should still be pinned at the exact historical block used by the market snapshot before claiming bytecode equivalence for that time.

## 5. Migration bot architecture and liquidity implications

The public `soterlabs/morpho-allocator-bots/usdt-savings` code describes a migration bot that:
1. Reads the vault's old-market position, old-market supply/borrow and default liquidity route.
2. Computes a withdrawal amount so the old market's post-withdraw utilization does not exceed 93%.
3. If old-market utilization is already at/above 93%, waits for borrowers to repay rather than withdrawing more.
4. In one Safe batch, changes the vault's default liquidity route to the new market (if required), deallocates from old, and allocates the same amount to new.
5. Stops when the old-market position is below its dust threshold.

The code's `liquidityAdapter/liquidityData` explanation is important: the default route is used by ordinary deposits and is also the first source for withdrawals. Repointing it to the new market prevents fresh deposits from refilling the old market, but it also means immediate redemptions are first serviced from the new market. The bot README documents a historical 2026-07-30 snapshot where the new market had about $0.33M immediately available versus about $5.25M in the old market; it notes that redemptions beyond the route market's liquidity could require `forceDeallocate` from another market with a 0.2% penalty. This is an operational liquidity trade-off, not an oracle exploit.

The Phase 39 market-level snapshot on 2026-12-19 is different: new market available liquidity $6.523M, old market $0.747M. These are Morpho market totals, not the vault's exact allocated/withdrawable balances. The Phase 39 package did not include a same-block read of the vault's current `liquidityAdapter`, `liquidityData`, old/new cap state, or vault allocations. The migration repositories describe the intended process and code; they do not, by themselves, prove that every migration step completed or that the bot is currently running.

**No bot was run and no transaction was signed or broadcast in this review.**

## 6. Dead-deposit / inflation guard

The allocator repository documents a 1e9-share dead deposit in both old and new markets. For the new market it identifies a 2026-07-28 seed transaction and a very small asset cost. This is intended to keep share supply from returning to zero when the migration drains the market, reducing the classic Morpho market share-inflation/donation surface. Treat the transaction and amount as source-reported until independently matched to receipts at the target block.

## 7. Priority follow-up checks

All checks below are read-only or local-fork-only:

1. At one pinned block, read the vault's `liquidityAdapter()`, `liquidityData()`, `absoluteCap`, `relativeCap`, `allocation` for both markets, plus old/new Morpho market state. This determines actual migration stage and redemption path.
2. Read `source()` and `maxPrice()` from the capped feed; read `latestRoundData()` from USDS/USD and USDT/USD and calculate exact age at the same block timestamp.
3. Compare feed ages with the upstream feed heartbeat/validity requirements; do not infer stale solely from age without the heartbeat.
4. On a local fork, test zero/stale/negative answers for each feed separately and observe `oracle.price()`, Morpho `borrow`, `isHealthy`, `liquidate` and collateral valuation. No live feed modification.
5. Model USDT depeg below $1 and USDT appreciation above $1; include the one-sided cap and the USDT-denominated debt unit.
6. Reproduce sUSDS `convertToAssets` with `chi/ssr/rho`, including time progression and rounding; prove direct balance donations do not affect it under the deployed implementation.
7. Review the ChainSecurity and Cantina CappedOracleFeed audit PDFs and pin their exact findings/resolutions. The repository lists both reports, but this pass inspected the source and audit references, not the PDF contents.
8. Verify migration-bot operation state only through public read-only logs/state. Do not execute its Safe transaction path.

## 8. Sources

- Morpho oracle implementation: https://github.com/morpho-org/morpho-blue-oracles/blob/main/src/morpho-chainlink/MorphoChainlinkOracleV2.sol
- Morpho Chainlink data-feed library: https://github.com/morpho-org/morpho-blue-oracles/blob/main/src/morpho-chainlink/libraries/ChainlinkDataFeedLib.sol
- Sky sUSDS implementation: https://github.com/sky-ecosystem/sdai/blob/susds/src/SUsds.sol
- Capped feed source: https://github.com/soterlabs/capped-oracle-feed/blob/84ea89464c2ca35dd8b52a6c913734f881a6a720/src/CappedOracleFeed.sol
- Capped feed audit directory: https://github.com/soterlabs/capped-oracle-feed/tree/84ea89464c2ca35dd8b52a6c913734f881a6a720/audits
- sUSDS/USDT migration script: https://github.com/soterlabs/morpho-vault-v2-deployment/blob/main/script/usdt_savings_market_migration/DeployOracleAndMarket.s.sol
- Migration bot README: https://github.com/soterlabs/morpho-allocator-bots/blob/main/usdt-savings/README.md
- Migration bot implementation: https://github.com/soterlabs/morpho-allocator-bots/blob/main/usdt-savings/src/allocator.ts
- Morpho market app: https://app.morpho.org/ethereum/market/0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96
