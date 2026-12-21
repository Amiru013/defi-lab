# PT-USDat / USDC: liquidity and PT acquisition follow-up

**Date:** 2026-12-21  
**Network:** Monad (chain ID 143)  
**Fork snapshot:** block `132682645`, timestamp `1797842307`  
**Repository commit:** `02fb79a1ac7a1027585cb92ba02fdd91adf1e646`  
**GitHub Actions:** [Run 50761825728](https://github.com/Amiru013/defi-lab/actions/runs/50761825728)  
**Result:** 10 passed, 0 failed, 0 skipped.

## Executive conclusion

No profitable external-attacker exploit is confirmed. The fork confirms that a sustained PT sale can lower the Pendle 900-second TWAP enough to make a deliberately near-limit Morpho position unhealthy, and a liquidation can then execute. However, that mechanism test injects PT and USDC only into the local fork. It is not evidence that an attacker can acquire the PT at the required size and profitably exit.

The attacker-funded same-market buy-then-sell route remains unprofitable and does not create a downward oracle move: the prior 1,000 USDC round trip returned 999.381477 USDC (loss 0.618523 USDC before gas), and the 900-second TWAP ended slightly above its starting value.

## Fresh onchain snapshot

The new read-only fork test `testCurrentLiquidityAndPTInventorySnapshot()` read the deployed contracts at block `132682645`.

| Metric | Direct fork read |
|---|---:|
| Curve internal USDat balance | 1,617.097639 USDat |
| Curve internal USDC balance | 1,944.507498 USDC |
| Curve actual USDat ERC-20 balance | 1,617.396171 USDat |
| Curve actual USDC ERC-20 balance | 1,944.743897 USDC |
| Combined actual Curve token balances | 3,562.140068 tokens |
| PT total supply | 20,300,047.867297 PT |
| PT held by Pendle market | 109,167.232456 PT (0.538% of supply) |
| PT held by Morpho Blue | 9,429,314.067551 PT (46.450% of supply) |
| PT held by Pendle router | 0 |
| PT held by Curve pool | 0 |
| PT held by SY token | 0 |

The remaining `10,761,566.567290 PT` is the residual supply outside the four probed contracts. This is **not** assumed to be liquid or borrowable: holder addresses, transfer restrictions, custody, and willingness to sell/loan still need to be established.

## Liquidity-data discrepancy

The direct ERC-20 balances of Curve pool `0xFd945d71D4E9609a1FAb0aE9c30dA8088E7AEE1E` are approximately 1.6k USDat and 1.94k USDC at the tested block. GeckoTerminal's indexed page reports approximately 1.366m USDat and 966.75k USDC for the same pool address, while Curve's pools page reports about $2.31m TVL.

These values are irreconcilable at the same snapshot. The direct fork `balanceOf(pool)` reads are authoritative for block `132682645`; indexed TVL must not be used as a substitute for onchain reserves until the block/indexer discrepancy is explained.

Sources:
- GeckoTerminal pool page: https://www.geckoterminal.com/monad/pools/0xfd945d71d4e9609a1fab0ae9c30da8088e7aee1e
- Curve Monad pools page: https://www.curve.finance/dex/monad/pools

## PT acquisition routes

1. **Pendle market:** The fork snapshot shows 109,167.232456 PT held by the Pendle market. This is the only substantial direct market inventory identified in the contract-balance probes. The market can sell PT to a buyer, but buying PT and then selling it back reverses the price impact and incurred a loss in the measured round trip.
2. **Morpho collateral:** Morpho Blue holds 9,429,314.067551 PT. This collateral is held by the protocol on behalf of borrowers; an external attacker cannot simply transfer or withdraw another account's collateral. The Morpho integration list identifies this PT as collateral in the Monad USDC market.
3. **Other holders:** Approximately 10.76m PT sits outside the probed protocol contracts. The holder set has not yet been exhaustively resolved to addresses or classified as wallets, custodians, LPs, or contracts. No OTC loan or executable source for a 10k PT inventory has been demonstrated.
4. **Other pools / lending venues:** No second same-chain PT-USDat pool or additional lending venue has been confirmed in this pass. Pendle's market documentation describes the Pendle market as the PT/SY trading venue. This is not proof that no private or unindexed venue exists.

References:
- Pendle PT-USDat Monad market: https://app.pendle.finance/trade/markets/0x88c5d8a908834e44b421cb67aec9a931782f9538/swap
- Morpho PT-USDat/USDC market: https://app.morpho.org/monad/variable/0x093bd94086b08a013c96dc0776ebf663e9300e742a2c14479211cc35da6c3439/usdc-pt-usdat-14jan2027
- Pendle market architecture: https://docs.pendle.finance/pendle-v2/Developers/HighLevelArchitecture/
- Pendle's Morpho integration metadata: https://github.com/pendle-finance/external-integration/blob/main/config.json

## What the tests establish

The successful Foundry suite contains 10 tests:
- Live backup route and owner authorization.
- Pendle 900-second TWAP feed identity.
- Morpho market oracle, collateral, loan token, and 91.5% LLTV.
- Spot/TWAP timing behavior.
- Sustained PT price move can flip a deliberately near-limit borrow position's health.
- Fork-only manipulated-price liquidation and collateral sale-proceeds measurement.
- Self-funded buy-then-sell does not create liquidation.
- Full USDC-to-PT-to-USDC acquisition/round-trip measurement.
- SY redemption route validation.
- Fresh Curve reserves and PT inventory snapshot.

The liquidation-mechanism test uses fork-only injected PT and USDC. The self-funded round-trip test is the relevant negative result for a normal attacker who can only buy and sell PT through the same Pendle market. Neither test sends a transaction to Monad mainnet.

## Remaining work before an economic verdict

- Resolve the Curve pool discrepancy with independent direct RPC providers at the same block and compare `balances(i)`, ERC-20 `balanceOf`, and pool events.
- Enumerate PT Transfer logs from token deployment to reconstruct current holder balances; classify the largest holders and identify whether any are publicly accessible lending, custody, LP, or treasury contracts.
- Check every identified large holder for an actual borrow/OTC route. Do not treat a token balance as available inventory.
- Re-run the liquidation economics only after a real PT acquisition source is demonstrated. Include acquisition cost, 900-second holding/price persistence, Morpho repayment, seized-PT sale impact, SY redemption, Curve exit, fees, and residual inventory in one end-to-end model.

**Current verdict: MECHANISM CONFIRMED UNDER FORK-ONLY INVENTORY INJECTION; SELF-FUNDED SAME-MARKET ROUND TRIP NOT PROFITABLE; EXTERNAL-ATTACKER PROFIT NOT CONFIRMED.**
