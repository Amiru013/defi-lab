# Round 6 — Deep Exploitability & Economic Validation: Initial Results

**Date:** 2026-12-20  
**Branch:** `research/round6-deep-exploitability`  
**Successful workflow run:** [GitHub Actions #50642944972](https://github.com/Amiru013/defi-lab/actions/runs/50642944972)  
**Result:** 4/4 jobs successful; 18/18 Foundry tests successful across the three test suites; Aave SVR rollback regression also successful.

## 1. Execution and safety

All work ran on isolated local Anvil forks pinned to the Round-5 blocks:
- Base 8453: block 72,421,369.
- Ethereum 1: block 26,670,288.

No Mainnet transaction was submitted. No signer or private key was used. Morpho borrower scans used only `eth_call` on the local fork. Compound stale-feed tests used `vm.etch` to replace a feed's runtime code on the local fork; this is a synthetic regression input, not a change to the live feed.

## 2. Morpho — expanded borrower coverage

The public Morpho Blue borrow-position endpoint was paginated to its terminal cursor for each market. Every returned address was re-read through `position()` at the pinned fork block. The aggregate verified borrower shares exactly matched the market's total borrow shares in both markets.

Morpho documents the endpoint as weakly consistent latest-indexed data, not a historical snapshot. The exact share-sum match is strong coverage evidence for these pinned blocks, but the indexer/fork block mismatch and endpoint consistency model remain recorded limitations.

### Base USDe/USDC

- Market: `0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354`
- Indexed addresses: 55.
- Non-zero borrow positions verified at block 72,421,369: 54.
- Read errors: 0.
- Verified borrower-share coverage: **100%** of total market borrow shares.
- Positions below HF 1 at the pinned oracle price: 0.
- Minimum computed HF: 1.000000000000000000; this minimum belongs to a dust position with 1 raw USDC unit of debt. The next position's HF is 1.006743787600471770.
- Total supply assets: 233,749,280.014516 USDC.
- Total borrow assets: 204,911,724.316970 USDC.
- Available cash (supply assets less borrow assets): 28,837,555.697546 USDC.

Synthetic collateral-price sensitivity (not a reachable manipulation):
| Assumed collateral price move | Positions below HF 1 | Debt-capacity deficit |
|---:|---:|---:|
| -1% | 2 | 273,164.034835 USDC |
| -5% | 23 | 5,540,057.282903 USDC |
| -10% | 29 | 13,695,121.706914 USDC |
| -20% | 36 | 30,010,964.935982 USDC |

The debt-capacity deficit is not bad debt or liquidation proceeds.

### Ethereum sUSDS/USDT

- Market: `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
- Indexed addresses: 19.
- Non-zero borrow positions verified at block 26,670,288: 19.
- Read errors: 0.
- Verified borrower-share coverage: **100%** of total market borrow shares.
- Positions below HF 1 at the pinned oracle price: 1.
- Minimum HF: **0.999120136973271188**.
- Total supply assets: 29,398,857.983316 USDT.
- Total borrow assets: 22,934,870.810779 USDT.
- Available cash: 6,463,987.172537 USDT.

Synthetic collateral-price sensitivity:
| Assumed collateral price move | Positions below HF 1 | Debt-capacity deficit |
|---:|---:|---:|
| -1% | 1 | 0.000458 USDT |
| -5% | 7 | 12,162.943572 USDT |
| -10% | 13 | 1,169,828.133013 USDT |
| -20% | 14 | 3,532,591.479324 USDT |

The one position already below HF 1 was previously liquidated successfully in the local fork. Liquidator funding was synthetic; no positive net P&L was established.

## 3. Compound III Ethereum USDC — oracle freshness behavior

The Comet inventory enumerated **13 collateral assets** and recorded the protocol-consumed `getPrice(feed)`, feed address, decimals, round ID, answer, `updatedAt`, `answeredInRound`, and observed age.

Largest observed ages at the pinned block:
- USDe collateral token (`0x4c9edd5852cd905f086c759e8383e09bff1e68b3`): 29,532 seconds.
- cbBTC (`0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf`): 23,736 seconds.
- Collateral token `0x18084fba666a33d37592fa2633fd49a74dd93a88`: 17,880 seconds.

These are observed ages, not automatically stale feeds: a feed-specific heartbeat/deviation policy must be checked before assigning a stale verdict.

### Local-fork regression

Two additional Foundry tests passed:
1. A positive Chainlink-compatible answer with `updatedAt = 1` was accepted by Comet `getPrice()`.
2. Zero and negative answers were rejected.

This reproduces the source-level behavior: the deployed Comet path consumes the answer from `latestRoundData()`, rejects non-positive values, and does not validate `updatedAt`, `roundId`, or `answeredInRound` in `getPrice()`. The test uses a synthetic feed replacement on the local fork; it does not prove an attacker can freeze or alter an upstream Chainlink feed.

The behavior is already publicly tracked in Compound repository issue #1103; this report records an independent local-fork reproduction, not a novel disclosure.

**Assessment:** confirmed oracle-freshness validation gap in the Comet price-consumption path; economic exploitability depends on upstream feed behavior, feed-specific heartbeat, and whether a stale answer can persist while borrower/liquidation state changes. No permissionless exploit or profit was demonstrated.

## 4. Aave SVR

The existing stateful rollback scenario was rerun successfully in this campaign. The earlier conclusion remains unchanged: Guardian rollback was blocked by the Steward's missing Aave ACL role; local ACL restoration enabled the rollback; the local fork state was reverted. This remains a privileged operational-control issue, not a permissionless exploit.

## 5. Test totals and artifacts

- Morpho Base: 7/7 Foundry tests.
- Morpho sUSDS: 9/9 Foundry tests.
- Compound Comet stale-feed regression: 2/2 Foundry tests.
- Total Foundry tests: **18/18 passed**.
- Aave SVR stateful regression: passed.
- GitHub Actions: **4/4 jobs successful**.

Artifacts:
- [Morpho Base evidence](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17372936158)
- [Morpho sUSDS evidence](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17372474572)
- [Compound oracle inventory + regression logs](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17373350101)
- [Aave SVR evidence](https://github.com/Amiru013/defi-lab/actions/runs/50642944972/artifacts/17373335202)

## 6. Remaining work

1. Build execution-cost-aware liquidation P&L using executable DEX quotes on the same pinned forks; include gas, swap price impact, flash-liquidity fees, partial fills and collateral-to-debt conversion. Do not call an oracle-marked gross edge profit.
2. Resolve and test all Aave SVR-configured assets, not only cbBTC; enumerate the Steward's complete configuration from verified source/events if no on-chain list method exists.
3. For Compound, map feed heartbeat/deviation expectations and proxy/aggregator provenance for all 13 collateral feeds; test the stale-positive case against actual feed configuration before assigning severity.
4. Continue with Kamino NOPAL only after refreshing obligations and confirming a reproducible Solana local-validator environment.

**Current verdict:** no confirmed permissionless theft/exploit or positive attacker P&L. Round 6 has upgraded borrower coverage to 100% of pinned market borrow shares for the two Morpho markets and reproduced Compound's stale-positive feed acceptance locally.
