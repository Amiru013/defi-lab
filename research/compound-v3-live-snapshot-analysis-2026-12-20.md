# Compound V3 — Live Market and Oracle Snapshot Analysis

**Research date:** 2026-12-20  
**Evidence snapshot:** GitHub Actions run 50550784909, completed 2026-12-19 23:00 UTC  
**Method:** read-only RPC calls against five EVM networks. No transaction, borrow, liquidation, or state-changing call was submitted.

## Executive summary

The official Compound Comet deployment registry yielded 20 roots across Ethereum, Arbitrum, Base, Optimism and Polygon. All 20 had deployed code and were read successfully at the snapshot block. All 20 had nonzero supply, nonzero borrow and positive reserves. The scan recorded 145 collateral-asset rows, 165 configured oracle-source rows, 109 unique configured feed addresses, 102 dependency-getter rows and 66 first-level underlying-feed rows.

Across the 20 markets, the snapshot reports approximately **$494.67M supply**, **$332.87M borrow** and **$17.66M reserves**. Using Comet's reserve identity, estimated base-token cash is **$179.47M** (supply minus borrow plus reserves). This is a derived estimate, not a separately fetched ERC-20 balance. The largest debt concentrations are Ethereum USDC (~$210.08M) and Ethereum USDT (~$101.89M).

The central oracle observation remains source-level: Comet's `getPrice(address)` reads `latestRoundData()`, rejects non-positive answers, but does not validate `updatedAt`, `answeredInRound`, or a maximum age. The same price path is used in collateralization and liquidation checks. A public issue, #1103, independently describes this behavior and remains open; its only retrieved comment asks how a feed-specific `maxStaleness` threshold should be chosen. This is not a protocol-confirmed vulnerability or proof of exploitability.

## Verified market snapshot

| Network | Markets verified | Supply USD | Borrow USD | Reserves USD |
|---|---:|---:|---:|---:|
| Ethereum | 6 | $461.43M | $312.61M | $14.29M |
| Arbitrum | 4 | $24.95M | $14.39M | $1.72M |
| Base | 5 | $4.85M | $3.72M | $1.18M |
| Optimism | 3 | $1.80M | $1.19M | $0.26M |
| Polygon | 2 | $1.65M | $0.95M | $0.21M |
| **Total** | **20** | **$494.67M** | **$332.87M** | **$17.66M** |

All 20 Comet roots shared one observed runtime code hash in this snapshot. That supports common implementation identity at the scanned block, but does not replace checking proxy/configuration dependencies or future upgrades.

### Largest debt markets

| Network / market | Borrow USD | Supply USD | Utilization |
|---|---:|---:|---:|
| Ethereum USDC | $210.08M | $311.12M | 67.52% |
| Ethereum USDT | $101.89M | $148.86M | 68.45% |
| Arbitrum USDC | $7.92M | $14.51M | 54.60% |
| Arbitrum USDT | $6.34M | $9.93M | 63.81% |
| Base USDC | $3.64M | $4.56M | 79.95% |
| Polygon USDC | $0.80M | $1.20M | 67.03% |

The highest reported utilization was Optimism WETH (92.64%) and Base WETH (91.66%), but both are small markets by dollar debt in this snapshot. The more material oracle/economic review targets remain Ethereum USDC and USDT because they dominate debt and have the broadest collateral sets.

## Oracle coverage and timestamp observations

- 165 configured oracle rows; all returned `latestRoundData()`.
- 0 non-positive answers and 0 incomplete rounds in the sampled rows.
- 37 rows had an exposed round age greater than one hour; maximum observed age was 84,587 seconds.
- No configured top-level feed row exceeded 24 hours in this snapshot.
- 66 first-level underlying-feed rows were recorded; 34 exceeded one hour, none exceeded 24 hours.

**Important:** one hour is only a screening threshold, not a universal stale-price threshold. Feed heartbeat and deviation settings differ by feed and network. These age counts must not be reported as 37 stale feeds. The next validation must compare every input against its actual configured heartbeat, deviation policy, and any adapter-specific rules.

## Composite-feed timestamp semantics

The official Compound `MultiplicativePriceFeed` source calculates its output from both `priceFeedA` and `priceFeedB`, but returns round metadata (including `updatedAt`) from feed B only. Therefore, a recent wrapper timestamp does not independently prove that both inputs are recent. The snapshot contains several live composite-feed relationships where the wrapper's exposed timestamp is under one hour while an underlying input's exposed timestamp is older than one hour. Examples include:

- Ethereum WETH market collateral cbBTC/ETH: wrapper age about 48 minutes; cbBTC/USD input age about 21.5 hours.
- Ethereum WETH market collateral tBTC/ETH: wrapper age about 48 minutes; TBTC/USD input age about 15.1 hours.
- Optimism WETH market collateral USDT/USD × USD/ETH: wrapper age about 15 minutes; USDT/USD input age about 22.8 hours.
- Base USDBC market cbETH/USD: wrapper age about 14.6 minutes; cbETH/ETH input age about 23.4 hours.
- Arbitrum WETH market USDT/USD × USD/ETH: wrapper age under one minute; USDT/USD input age about 23.5 hours.

These are **metadata asymmetry observations**, not automatically stale-price findings. The underlying inputs observed here remained below 24 hours, and the correct threshold is feed-specific. A separate Compound `WBTCPriceFeed` explicitly documents why it returns BTC/USD round metadata: its source comment says BTC/USD has a shorter one-hour heartbeat than WBTC/BTC's 24-hour heartbeat. That adapter's behavior is intentional and should not be misclassified as a bug.

The generic `MultiplicativePriceFeed` source also returns only feed B's metadata, but the reviewed source does not itself enforce or compare both inputs' heartbeat ages. For each deployed instance, the research must verify that feed B is actually the shortest-heartbeat leg and that feed A's heartbeat/deviation configuration is compatible. This is a review requirement, not an assertion that the sampled markets violated it.

## Public issue and source evidence

- Compound issue #1103, `getPrice()` accepts stale oracle answers, was opened 2026-03-26 and remained open at the time of retrieval (updated 2026-11-09). The retrieved comment asks what `maxStaleness` should apply and where it should be configured. No accepted fix or maintainer resolution was present in the retrieved issue record.
- `CometWithExtendedAssetList.getPrice()` reads only the answer from `latestRoundData()`, checks `price > 0`, and returns it.
- `MultiplicativePriceFeed.latestRoundData()` computes using both legs and forwards metadata from leg B.
- `WBTCPriceFeed.latestRoundData()` computes using WBTC/BTC and BTC/USD, and explicitly forwards the BTC/USD timestamp because its heartbeat is shorter.

Sources:
- https://github.com/compound-finance/comet/blob/main/contracts/CometWithExtendedAssetList.sol
- https://github.com/compound-finance/comet/blob/main/contracts/pricefeeds/MultiplicativePriceFeed.sol
- https://github.com/compound-finance/comet/blob/main/contracts/pricefeeds/WBTCPriceFeed.sol
- https://github.com/compound-finance/comet/issues/1103
- https://github.com/compound-finance/comet/tree/main/deployments

## Data-quality corrections made after the snapshot

The first artifact contained a reporting defect: its `chain_name` column showed Polygon for every network, even though `network` and `chain_id` were correct. The scanner code was corrected to set the display name inside each network's scan loop.

The first artifact's recursive dependency-getter pass also queried `latest` rather than the market's captured block. The scanner was corrected to pin recursive dependency reads to the same block and include block number in its dependency deduplication key. This avoids mixing dependency pointers from different blocks and networks.

- Fix commit: https://github.com/Amiru013/defi-lab/commit/17876b332448745f33a981697fc49bffe8061ff3
- Re-run: https://github.com/Amiru013/defi-lab/actions/runs/50593430032

The corrected workflow must complete and its artifact must be reviewed before replacing the initial snapshot figures in downstream summaries.

## Verdict and next validation gates

**Confirmed:** 20/20 deployment roots were on-chain verified; all had nonzero supply, borrow and positive reserves. The reviewed Comet source does not enforce feed freshness in `getPrice()`. Composite feed metadata can represent one selected leg rather than all inputs.

**Not confirmed:** any input exceeded its own heartbeat; any stale answer was actually accepted beyond the source's intended update policy; any exploitable price discrepancy, profitable borrow/withdraw path, bad debt or liquidation loss.

**Next steps:**
1. Review the corrected run artifact and validate its block-pinned dependency graph.
2. Retrieve heartbeat/deviation settings for every unique underlying Chainlink feed; classify ages against feed-specific limits rather than a blanket one-hour rule.
3. Reconcile composite wrapper legs, returned metadata, and the actual market collateral factors/caps.
4. Prioritize Ethereum USDC and USDT, then Base USDC and Arbitrum USDC/USDT.
5. On a local fork only, model stale-high and stale-low price scenarios against real account collateral balances and liquidation factors. No public-network state changes.

**Safety boundary:** this report is read-only research. It does not claim an exploit, and it does not recommend attempting manipulation against live markets.
