# PT-USDat shared MetaOracle outage impact test

Date: 2026-12-21
Network: Monad mainnet fork (chain ID 143)
Repository commit: `95b242e6278d56ff2a766775c33082936b0c1dc8`

## Result

The focused MetaOracle workflow passed: [run 50810188383](https://github.com/Amiru013/defi-lab/actions/runs/50810188383).

- 3 tests passed, 0 failed.
- The full PT-USDat economic fork test suite also passed: 13 tests passed, 0 failed in [run 50810188277](https://github.com/Amiru013/defi-lab/actions/runs/50810188277).
- The separate holder-history reconstruction step failed because the public Monad RPC caps historical `eth_getLogs` ranges at 500 blocks and returned HTTP 429. This does not invalidate the 13 passing Foundry tests.

## New operational-impact test

Test: `testSharedOracleOutageBlocksMorphoWithdrawAndThirdPartyLiquidation`

The test reads an existing active Morpho borrower position:

- Borrower: `0x46e449074B7A2287048E8b770cF866Ed6aFD1bd1`
- PT collateral: 4,240,320.710513 PT (raw collateral amount 4,240,320,710,513; PT has 6 decimals)
- Borrow shares: 3,709,728,141,845,629,260 shares

On the local fork only, the test replaces the configured primary oracle bytecode with a reverting mock. The configured backup router remains pointed at that same primary source. It then verifies:

1. MetaOracle `price()` reverts.
2. The real borrower cannot withdraw even 1 unit of collateral through Morpho while the oracle is unavailable.
3. An unprivileged third-party liquidator cannot execute liquidation against that borrower while the oracle is unavailable.

The emitted event records both operations as blocked:
`OracleOutageOperationalImpact(... withdrawalBlocked: true, liquidationBlocked: true)`.

## Interpretation and limits

This confirms a **market liveness / oracle resilience failure mode**: a primary-source outage is not masked by the configured backup, and Morpho actions that need collateral valuation fail closed. During an outage, borrowers can be unable to withdraw collateral and liquidators can be unable to liquidate positions, even if a position would otherwise become liquidatable.

This is not evidence that an external attacker can cause the primary oracle to fail, nor that an attacker can steal funds or profit. The outage is simulated with fork-only bytecode replacement; no live contract or state was changed. The test does not quantify bad debt or prove that a particular outage will create bad debt. Those require a duration/price-path stress model and further protocol-state analysis.

## Recommended remediation

Configure the backup route to an independently operated and independently sourced oracle, not a router that calls the primary oracle. Add a regression test that makes the primary revert and confirms the backup path can still return a valid price and that Morpho risk-management operations remain available.

The holder reconstruction remains incomplete until a historical log source without the public RPC range/rate limits is available.


## Outage-duration and recovery-price stress (additional run)

The additional Foundry test `testOracleOutageDurationInterestAndRecoveryPriceStress` passed on the Monad fork. It:
- replaces the primary oracle with a reverting mock on the fork only;
- confirms MetaOracle price reads fail during the simulated outage;
- advances time to 1h, 4h, 12h and 24h and calls Morpho `accrueInterest`;
- calculates the borrower's debt and collateral mark under hypothetical recovery-price declines.

Focused workflow: [run 50813897503](https://github.com/Amiru013/defi-lab/actions/runs/50813897503), 3/3 tests passed.
Full Foundry suite: [run 50813897461](https://github.com/Amiru013/defi-lab/actions/runs/50813897461), 14/14 tests passed. The overall workflow is marked failed only because its separate holder-history reconstruction step requires `ETHERSCAN_API_KEY`; the Foundry test step succeeded.

### Interest accrual observed

Snapshot values are denominated in USDC (6 decimals), and may change with the chain snapshot.

| Simulated outage duration | Borrower debt | Increase from initial |
|---|---:|---:|
| Initial | 3,814,926.110869 | — |
| 1 hour | 3,814,981.462162 | 55.351293 |
| 4 hours | 3,815,058.636925 | 132.526056 |
| 12 hours | 3,815,264.323944 | 338.213075 |
| 24 hours | 3,815,572.548818 | 646.437949 |

This shows interest continues accruing while oracle-dependent operations fail. It does not show that the oracle outage itself increases the interest rate; the debt increases under the market's existing IRM.

### Recovery-price stress

The live position's calculated LLTV boundary was reached after an approximately **1.23%** decline from the observed oracle price. A 1% shock remained just above the calculated boundary; a 2% shock crossed it.

| Hypothetical price decline at recovery | Collateral mark | Debt after 24h | Gross collateral shortfall |
|---|---:|---:|---:|
| 1% | 4,180,043.584549 | 3,815,572.548818 | 0 |
| 2% | 4,137,820.922079 | 3,815,572.548818 | 0 |
| 5% | 4,011,152.934668 | 3,815,572.548818 | 0 |
| 10% | 3,800,039.622317 | 3,815,572.548818 | 15,532.926501 |
| 15% | 3,588,926.309966 | 3,815,572.548818 | 226,646.238852 |

The gross shortfall is `max(debt - collateralAssets × stressedOraclePrice, 0)`. It is a mark-to-oracle stress metric, **not realized bad debt**. It excludes liquidation incentives, execution slippage, liquidation limits, and actual collateral sale proceeds. It must not be presented as a confirmed loss.

## Attacker opportunity assessment

No permissionless outage trigger or profitable zero-capital attack has been demonstrated. The zero-capital nested flashloan attempts previously reverted, and the flashloan-funded Pendle round trip had negative PnL. The new outage stress demonstrates a conditional risk: if an independent market move occurs during an oracle outage, the market may be unable to liquidate positions until prices become available again; a sufficiently large move can leave collateral mark below debt by the time the feed recovers.

The present evidence supports:
- **Confirmed:** shared-source backup failure; price-dependent withdrawal and liquidation calls fail during primary outage.
- **Confirmed in fork stress:** interest accrues while the outage is active; a 2% recovery-price decline crosses the calculated LLTV boundary for this borrower.
- **Conditional risk, not realized:** a 10% / 15% recovery-price decline produces the gross collateral deficits shown above.
- **Not demonstrated:** attacker ability to cause the oracle outage, steal funds, realize the modeled deficit, or earn positive zero-capital PnL.

## Next validation needed

A separate fork scenario should test a real liquidation of the live borrower after a controlled recovery-price shock, funded only by an actual Morpho flashloan, then measure the actual PT → SY → USDat → USDC exit and final flashloan repayment. Until that transaction completes with positive net proceeds and all flashloans repaid, no attacker-profit claim is justified.
