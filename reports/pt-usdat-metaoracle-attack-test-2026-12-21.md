# PT-USDat Monad fork attack-test report
Date: 2026-12-21

## Scope and execution

All transactions were simulated on a Monad mainnet fork (chain ID 143). No live-chain transaction was sent and no real funds were moved.

- Focused MetaOracle attack/fault-injection workflow: [run 50785370539](https://github.com/Amiru013/defi-lab/actions/runs/50785370539) — 2 tests passed.
- Full PT-USDat economic fork suite: [run 50785370670](https://github.com/Amiru013/defi-lab/actions/runs/50785370670) — 12 tests passed, 0 failed.
- Zero-capital nested flash-loan scenarios: [run 50782653868](https://github.com/Amiru013/defi-lab/actions/runs/50782653868) — 3 harness tests passed, but all 3 attack callbacks reverted; see below.

## Finding: MetaOracle backup is not an independent source

Market MetaOracle: `0x597921a5b5AD74A0Bf573fD7B58F80c383DCdAB2`

- Configured primary: `0x67cD0fc83D3Eb39808BD3e686d18324Dd269ED6C`
- Configured backup: router `0x313C14e7262B59A9366B59692A4e0b140427a723`
- The backup router's live `oracle()` value is the same primary address: `0x67cD0fc83D3Eb39808BD3e686d18324Dd269ED6C`.
- At the test snapshot, primary and backup returned the same price, approximately 0.995704720175338138, and MetaOracle `getDeviation()` returned exactly 0.
- Deviation threshold: 1% (`1e16`); challenge delay: 14,400 seconds (4 hours); healing delay: 43,200 seconds (12 hours).
- An unprivileged challenge attempt reverted with `MODT: Deviation threshold not met`.
- An unprivileged call to the backup router's `setOracle(address)` reverted with `OwnableUnauthorizedAccount`.

### Fault-injection result

The fork test replaced only the primary oracle's code with a reverting mock. MetaOracle `price()` then reverted too: it tried the configured backup, but that router called the same primary address and failed identically.

This confirms a resilience/configuration weakness: the configured backup does not provide independent failure protection. If the primary oracle fails, the backup path fails with it. This is not evidence that an external attacker can change the route or steal funds.

## Zero-capital flash-loan result

The nested flash-loan tests started with zero USDC, PT, and SY. They attempted 25,000, 50,000, and 100,000 PT flash-loan sizes, with an outer USDC flash loan.

For all three:
- The real borrower's Morpho position was healthy at liquidation time; Morpho reverted with `position is healthy`.
- No collateral was seized and no debt was repaid.
- The remaining route proceeds were insufficient to repay the outer USDC flash loan; the callback reverted with `outer flash loan not repayable`.
- The harness caught the revert and verified the lender balances were restored. Therefore the CI test status is green, but `executionCompleted=false`; these were failed attack attempts, not successful attacks and not profitable executions.

## Other economic tests

The 12-test suite also confirmed the configured Pendle primary feed uses the 900-second TWAP and that the isolated fork scenarios execute. Tests that inject PT/USDC or create a synthetic near-limit borrower are mechanism tests only; they are not zero-capital attacker-profit demonstrations.

## Conclusion

No profitable, zero-capital PT-USDat exploit was demonstrated in these tests. The confirmed issue is the non-independent MetaOracle backup route and its correlated failure behavior. The recommended remediation is to configure an independently sourced backup oracle, then add a regression test proving that MetaOracle `price()` remains available when the primary fails. The holder-history reconstruction step remains incomplete because public Monad RPC log-range limits/429 responses prevent a full historical scan without an indexed data source.
