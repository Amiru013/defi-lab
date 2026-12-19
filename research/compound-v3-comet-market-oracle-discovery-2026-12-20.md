# Compound III (Comet) Market and Oracle Discovery

**Date:** 2026-12-20  
**Status:** source-level architecture review complete; live RPC enrichment queued in GitHub Actions.  
**Scope:** Ethereum, Arbitrum, Base, Optimism and Polygon. Read-only only.

## Executive summary

The official Compound Comet repository currently exposes 20 deployment roots across the five in-scope EVM networks: Ethereum (6), Arbitrum (4), Base (5), Optimism (3) and Polygon (2). These are deployment-registry candidates, not yet 20 independently confirmed active lending markets. The automated scanner reads each root and its sibling configuration.json, verifies Comet bytecode through public RPC, and then reads the live base token, collateral list, price-feed addresses, collateral factors, caps, supply, borrow and reserves.

The source review found an important oracle-validation property in the Comet implementation CometWithExtendedAssetList: getPrice(address priceFeed) calls latestRoundData(), rejects a non-positive answer, and returns the answer. In that function it does not check updatedAt, maximum age, or answeredInRound. This is a source-level observation, not a claim that every deployed Comet version on every network has the same implementation. Each deployment's bytecode and live feed configuration must be tied to the exact implementation before classifying a market.

## Official deployment roots discovered

| Network | Chain ID | Root paths |
|---|---:|---|
| Ethereum | 1 | mainnet/usdc, mainnet/usds, mainnet/usdt, mainnet/wbtc, mainnet/weth, mainnet/wsteth |
| Arbitrum | 42161 | arbitrum/usdc.e, arbitrum/usdc, arbitrum/usdt, arbitrum/weth |
| Base | 8453 | base/aero, base/usdbc, base/usdc, base/usds, base/weth |
| Optimism | 10 | optimism/usdc, optimism/usdt, optimism/weth |
| Polygon | 137 | polygon/usdc, polygon/usdt |

The repository also contains deployments on other networks, but they are outside the current six-EVM-plus-Solana scope and are not included in this pass.

## Oracle architecture

Comet stores a configured price-feed address for the base asset and each collateral asset. The reviewed implementation calls latestRoundData() through the configured feed and checks that the returned answer is positive. The implementation path reviewed does not independently enforce freshness or round completeness. The same getPrice(feed) path is consumed by both isBorrowCollateralized() and isLiquidatable() for the base-token debt value and each enabled collateral balance (CometWithExtendedAssetList.sol, around lines 375–453). Therefore, if a live deployment uses this implementation, feed freshness semantics affect both borrow eligibility and liquidation eligibility, not just a display or analytics path.

The reviewed wrappers also expose several subtle timestamp semantics. MultiplicativePriceFeed, ReverseMultiplicativePriceFeed and WBTCPriceFeed return the round metadata from one selected leg while calculating the answer from two feeds. PriceFeedWith4626Support combines an ERC-4626 convertToAssets rate with an underlying Chainlink feed and passes through that feed's round metadata. WstETHPriceFeed combines a stETH/ETH feed with tokensPerStEth(). By contrast, RateBasedScalingPriceFeed, EzETHExchangeRatePriceFeed and RsETHScalingPriceFeed synthesize round metadata using block.timestamp and a fixed round ID while sourcing the numeric answer from a rate provider or protocol oracle. Therefore a recent timestamp on the wrapper does not necessarily mean that every underlying economic input has an independent timestamp or freshness guarantee. The Comet getPrice path reviewed still accepts the positive answer without validating these fields.

The official Comet source tree includes custom price-feed wrappers with materially different dependency shapes:

- MultiplicativePriceFeed: combines two upstream feeds.
- ReverseMultiplicativePriceFeed: combines one feed with the reciprocal of another.
- ScalingPriceFeed: rescales an upstream feed.
- RateBasedScalingPriceFeed: combines a feed with an on-chain rate provider.
- PriceFeedWith4626Support: combines an ERC-4626 rate provider with an underlying asset/USD feed.
- WstETHPriceFeed: combines a stETH/ETH feed with the wstETH conversion relationship.
- WBTCPriceFeed: combines WBTC/BTC and BTC/USD feeds.
- EzETHExchangeRatePriceFeed: derives a price component from a Renzo/Balancer rate provider and synthesizes current-block round metadata.
- RsETHScalingPriceFeed: uses a Kelp rsETH price/rate source and synthesizes current-block round metadata.

The new scanner probes the common immutable dependency getters, records ERC-4626 convertToAssets, totalAssets, totalSupply, and generic getRate values when available, and writes the dependency graph to CSV. A successful getter probe is evidence of a dependency pointer; it is not, by itself, an economic exploitability finding.

## Economic fields collected

For each RPC-verified Comet, the scanner collects:
- base token and base price-feed address;
- total supply, total borrow, reserves and utilization;
- collateral token, price-feed address and token decimals;
- borrow collateral factor, liquidation collateral factor, liquidation factor and supply cap;
- feed decimals, description, latest answer, round ID, update time and answered-in-round where exposed;
- Comet's own normalized getPrice(feed) output for comparison;
- block number and timestamp, selected RPC endpoint and failures.

The scanner deliberately labels any unavailable value as unavailable instead of replacing it with zero.

## Reproducibility

- Discovery script: scripts/discover_compound_v3.py
- Workflow: .github/workflows/defi-intelligence-discovery.yml
- Official roots: https://github.com/compound-finance/comet/tree/main/deployments
- Main interface: https://github.com/compound-finance/comet/blob/main/contracts/CometMainInterface.sol
- Comet core data structures: https://github.com/compound-finance/comet/blob/main/contracts/CometCore.sol
- Price validation implementation: https://github.com/compound-finance/comet/blob/main/contracts/CometWithExtendedAssetList.sol
- Custom feed sources: https://github.com/compound-finance/comet/tree/main/contracts/pricefeeds

## Limitations and next validation gates

1. The 20 registry roots are not yet a statement that all deployments are active or borrow-enabled at the current block.
2. On-chain results must be retrieved from the current workflow artifact before reporting verified market counts, live liquidity, debt, or oracle freshness.
3. The scanner's current RPC pass is a bounded latest-state snapshot. It does not reconstruct historical oracle configurations or upgrade timelines.
4. Feed dependency discovery uses known public getter conventions and a maximum recursion depth of three. Unknown/custom wrappers remain Oracle Dependency Incomplete.
5. latestRoundData fields are recorded for analysis, but the protocol's own acceptance logic must be distinguished from fields merely exposed by the feed.
6. No live transaction, price manipulation, borrow, liquidation, or state-changing call is performed.

## Preliminary classification

**Confirmed source-level observation:** the reviewed Comet getPrice implementation checks positive answer only; it does not enforce freshness or answeredInRound completeness in that function.

**Not yet confirmed:** whether each currently deployed market uses this exact implementation; whether any configured feed is stale at the live block; whether any stale feed can create material bad debt; and whether a market is economically manipulable.

**Research priority:** high for markets whose configured price feeds are custom composites or exchange-rate adapters, especially ERC-4626, LST and restaking-derived collateral feeds. This is a prioritization label, not a vulnerability verdict.
