# PT-reUSD / USDT Morpho fork investigation

**Date:** 2026-12-21  
**Fork block:** 26,679,601 (Ethereum mainnet)  
**Execution:** Foundry via GitHub Actions, free public RPC  
**Run:** https://github.com/Amiru013/defi-lab/actions/runs/50831981722  
**Branch:** `audit/rpc-failover-probe-2026-12-21`  
**Scope:** Permissionless attacker, no owner/admin access, flashloan-funded fork simulations only. No mainnet transactions.

## Executive result

**No profitable flashloan-only exploit was established in the tested paths.** Eight fork tests passed. The direct PT flashloan sale moves Pendle's instantaneous implied rate, but the Morpho oracle's 900-second TWAP price did not move in the same transaction. The tested reUSD -> SY -> PT+YT -> PT/YT sale -> reUSD route repaid less reUSD than it borrowed and left the Pendle spot rate close to its initial value.

## Market and oracle

- Morpho Blue: `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb`
- Market ID: `0xcafdf03ed1f5eeb2cce2107dd0ba55faa56b86757b8b4737dccc3b0734acf7ec`
- Loan token: USDT `0xdAC17F958D2ee523a2206206994597C13D831ec7`
- Collateral: PT-reUSD `0x5fa2b8E778eefC416811cD13322faC6eB36f29E0`
- Morpho market oracle: `0x500c08C14004dc62934be8923db02B47bA07E27f`
- LLTV: 91.5%
- Supply assets at snapshot: 821,443.668934 USDT
- Borrow assets at snapshot: 739,076.305340 USDT
- Oracle price at snapshot: 0.967490450242077379 (18-decimal feed value; Morpho oracle output is scaled for token decimals)

### Ojo feed chain

Ojo PT feed wrapper: `0xCC84c47214fa4e0945B1C467DcB6B0B144F5e329`

- FEED_1: `0x464C184B84adb4310768d983D04b8C6214E638cF`
  - Description: Pendle Chainlink-compatible Oracle
  - Answer: 0.967490450242077379
  - updatedAt: fork timestamp (fresh)
- FEED_2: `0xfaE81a758CdcaB6Ca2F4C61A691f4B124892781C`
  - Answer: 0.987723594939117200
  - updatedAt: 0
- Ojo staleness threshold: 86,400 seconds
- Ojo active feed and wrapper answer: FEED_1, the lower of the two answers.

FEED_2's zero timestamp is consistent with Pendle's deterministic linear-discount oracle design: it computes its answer from block.timestamp and immutable parameters and intentionally returns updatedAt=0. Pendle documents this behavior; it is not evidence by itself of a stale-feed bypass. See https://docs.pendle.finance/pendle-v2-dev/Contracts/Oracle/LinearDiscountOracle/LinearDiscountOracleWrapper and https://github.com/ojo-network/smart-pendle/blob/0965b770fe7b61551087c8a203ad2a43127cf9fb/src/OjoPTFeed.sol.

## Flashloan inventory observed at the fork

| Token | Morpho balance | Probe | Result |
|---|---:|---:|---|
| PT-reUSD | 26,944,054.048720 | 1,000 PT | Repaid |
| SY-reUSD | 0 | 1,000 SY | Not available |
| reUSD input token `0x5086bf358635B81D8C47C66d1C8b9E567Db70c72` | 15,794,764.377480 | 100,000 reUSD | Repaid |
| USDT | 44,759,491.236373 | 100,000 USDT | Repaid |

The SY contract accepts the reUSD input token. A 100,000 reUSD flashloan was deposited into SY, minted into PT+YT, redeemed back to SY, then redeemed back to exactly 100,000 reUSD. The tokenization-only round trip had zero net delta.

## Attack simulations

### 1. PT flashloan -> sell PT into Pendle -> read Morpho oracle

The test borrowed PT from Morpho, sold it into the target Pendle market, read the oracle inside the same callback, then deliberately reverted the diagnostic transaction so all fork state was rolled back.

- 10,000 PT: spot implied rate moved to ~8.09895%; oracle price unchanged.
- 100,000 PT: spot implied rate moved to ~8.29440%; oracle price unchanged.
- 250,000 PT: spot implied rate moved to ~8.59463%; oracle price unchanged.

The 250,000 PT trade corresponds to only about a 0.21% instantaneous PT spot-price change at the remaining maturity. The 900-second TWAP feed did not reflect the same-block spot movement.

### 2. reUSD flashloan -> SY deposit -> mint PT+YT -> sell PT and YT -> redeem reUSD

This is the tested route intended to repay a reUSD flashloan while leaving a changed Pendle market state. Both PT and YT were sold through the target Pendle market/router, and the resulting SY was redeemed to reUSD.

| reUSD flashloan | reUSD returned | Net loss | Loss % | Router |
|---:|---:|---:|---:|---|
| 100,000 | 99,547.866621 | 452.133379 | 0.4521% | Success |
| 500,000 | 496,088.650312 | 3,911.349688 | 0.7823% | Success |
| 1,000,000 | 988,782.803045 | 11,217.196955 | 1.1217% | Success |
| 2,000,000 | 1,965,434.347623 | 34,565.652377 | 1.7283% | Success |
| 3,000,000 | 2,926,846.968375 | 73,153.031625 | 2.4384% | Success |
| 5,000,000 | 0 | Not executable | Not executable | Pendle market rejected trade |

For the successful sizes, the full PT+YT route left the spot implied rate close to its initial value. At 3m reUSD, it moved from 0.0807640132 to 0.0804648120, while the Morpho oracle price remained unchanged in the same transaction. At 5m reUSD, the PT sale reverted with `MarketProportionTooHigh(1.198..., 0.96...)`; the market's 96% proportion limit prevented the trade.

Every successful size returned less reUSD than the flashloan principal. No positive net profit was found, even before accounting for gas or any external conversion fees.

## Test status

Eight tests passed in the successful run:

1. Exact market/oracle parameter verification.
2. Morpho flashloan inventory and atomic repayment for PT, reUSD and USDT; SY inventory absent.
3. USDT flashloan repayment.
4. Ojo feed pair, min-selection, freshness metadata and Pendle rate inputs.
5. PT flashloan spot-sensitivity probe against the 900-second oracle.
6. reUSD -> SY -> PT+YT -> SY -> reUSD round trip.
7. reUSD/PT/YT market-sale route economics at 100k, 500k, 1m, 2m, 3m and 5m.
8. SY supported input token and conversion preview.

All manipulation probes intentionally revert their inner self-call after capturing values. They are read-only fork simulations and do not persist state or send transactions to mainnet.

## Assessment

**Current verdict: NO_CONFIRMED_PROFITABLE_FLASHLOAN_EXPLOIT.**

The tested PT spot manipulation is blocked from same-transaction oracle use by the 900-second TWAP. The most direct route to repay a reUSD flashloan while selling both PT and YT is consistently loss-making and mostly reverses its own spot impact. A larger trade hits Pendle's market-proportion guard.

This does not prove that every multi-transaction, externally capitalized, cross-venue or liquidation strategy is impossible. The next distinct investigation would be position-level liquidation economics under a sustained price deviation, which is not the same as a flashloan-only atomic exploit.
