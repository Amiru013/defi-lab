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
