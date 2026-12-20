# Round 5 — Fork Test Tranche 1 Report
Date: 2026-12-20
Repository branch: `research/round5-local-fork-campaign`
GitHub Actions run: [50637988518](https://github.com/Amiru013/defi-lab/actions/runs/50637988518)

## Scope and verdict

The first three candidates in the selected execution order were run as isolated Anvil local-fork smoke tests. All three jobs completed successfully. These are infrastructure/state-integrity checks, not exploitability tests.

| # | Candidate | Chain | Pinned block | Result |
|---:|---|---:|---:|---|
| 1 | Morpho Blue Base USDe/USDC | 8453 | 72,421,369 | FORK_SMOKE_PASS |
| 2 | Morpho sUSDS/USDT | 1 | 26,670,288 | FORK_SMOKE_PASS |
| 3 | Aave V3 SVR deployment anchor | 1 | 26,670,288 | FORK_SMOKE_PASS |

## Evidence

All three jobs verified the local Anvil endpoint, pinned block, chain ID, and non-empty runtime bytecode for their configured contract addresses. Machine-readable evidence was uploaded:

- Morpho Base: artifact `round5-morpho-base-usde-usdc-50637988518`, artifact ID `17370882628`, SHA-256 `7ca1c166118b11de0e2627e3c69baa3afd242ad667131dfa8d398eb1c25d607b`.
  - Morpho Blue runtime bytecode: 15,623 bytes.
  - Base USDC runtime bytecode: 1,852 bytes.
- Morpho sUSDS: artifact `round5-morpho-susds-usdt-50637988518`, artifact ID `17370518912`, SHA-256 `9379640b73b4c438f2814405b789d46316980ce74f2f9a1e99a681ef35d5d2ad`.
  - Morpho Blue: 15,623 bytes.
  - sUSDS oracle: 2,598 bytes.
  - sUSDS vault and USDS contracts: 170 bytes each at the pinned state (proxy/runtime stubs; implementation resolution still required).
- Aave SVR: artifact `round5-aave-v3-svr-50637988518`, artifact ID `17371171127`, SHA-256 `6dd1dbba3a2d3eab8af7a1a3daee61522185e1ed846acbd06efd6636a2fb0ddc`.
  - PoolAddressesProvider runtime bytecode: 9,846 bytes.

The workflow submitted zero transactions and used zero signers. All artifacts are retained by GitHub Actions for 90 days.

## Interpretation and caveats

1. These checks prove only that the pinned fork started and the selected addresses returned bytecode. They do not prove that the correct implementation was resolved behind every proxy.
2. No oracle value was modified, no borrow/repay/liquidation was attempted, no governance or ACL method was invoked, and no attacker profit/loss was calculated.
3. For sUSDS, the 170-byte vault and USDS runtime outputs require proxy/implementation resolution before any conclusion about the live accounting implementation.
4. For Aave SVR, this was only a deployment-anchor smoke test. The actual steward rollback/ACL path remains untested in this tranche.

## Next tranche

Proceed in order with protocol-specific read-only fork assertions:
1. Morpho Base USDe/USDC: resolve market parameters/oracle and test the USDC=$1 denominator assumption under bounded synthetic price shocks; report health-factor and liquidation-boundary deltas only.
2. Morpho sUSDS/USDT: resolve proxy implementations and verify chi/ssr/rho conversion accounting, donation invariance, rounding, and authorized-role boundaries.
3. Aave SVR: inspect current ACL roles and reproduce the disable/rollback authorization path using fork-local calls only.

Kamino NOPAL remains a separate Solana local-validator campaign and is not included in this EVM tranche.

## Final status

**3/3 fork smoke tests passed. 0 exploitability tests completed. No vulnerability verdict is issued.**
