# Round 5 — Tranche 2: Three-Candidate Read-Only Scenario Report

**Date:** 2026-12-20  
**Branch:** `research/round5-local-fork-campaign`  
**GitHub Actions run:** [50639664357](https://github.com/Amiru013/defi-lab/actions/runs/50639664357)  
**Commit:** `66f0309377548238cdd3e1809e363948f42b0c2f`  
**Execution:** isolated Anvil forks; `eth_call` / `eth_getStorageAt` only for scenario checks; zero signed or submitted transactions.

## 1. Executive result

The three selected candidates completed their first protocol-specific local-fork scenario checks. The workflow completed successfully and uploaded four artifacts (three selected candidates plus the previously included Compound smoke-only job).

| Candidate | Fork | Result | Main observation |
|---|---|---|---|
| Morpho Blue Base USDe/USDC | Base 8453, block 72,421,369 | `READ_ONLY_CHECKS_PASS` | Market/oracle graph confirmed; primary fixed-$1 oracle active; current deviation well below the configured threshold; synthetic sensitivity only |
| Morpho Blue sUSDS/USDT | Ethereum 1, block 26,670,288 | `READ_ONLY_CHECKS_PASS` | EIP-1967 implementation resolved; chi/ssr/rho and feeds read; donation path remains source-derived, not mutation-tested |
| Aave V3 Ethereum SVR | Ethereum 1, block 26,670,288 | `READ_ONLY_CHECKS_PASS` | Steward lacks AssetListingAdmin and PoolAdmin; guardian rollback simulation reverted for the tested asset |
| Compound V3 USDC | Ethereum 1, block 26,670,288 | Smoke only | No Round-5 protocol scenario test was run for Compound in this tranche |

**Interpretation:** these are successful read-only scenario/inspection checks, not successful exploits and not exhaustive exploitability tests. No attacker profit, bad debt, unauthorized asset movement, or confirmed permissionless exploit was demonstrated.

## 2. Morpho Blue Base USDe/USDC

### Verified at the pinned fork
- Market ID: `0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354`
- Loan token: Base USDC `0x833589fcd6edb6e08f4c7c32d4f71b54bda02913`
- Collateral: USDe `0x5d3a1ff2b6bab83b63cd9ad0787074081a52ef34`
- Oracle: `0xf4b17c79492d68775e22e8dd0a2bb22854a39a47`
- LLTV: **91.5%**
- Oracle price output: `1000000000000000000000000`
- Primary oracle: `0xf243538bc89634b0abb5686a5b72e21282a54695`
- Backup oracle: `0x995aed0fa3dbe02fa1efa50f65ea57dc0b3dcf6a`
- Current oracle: primary fixed-price oracle
- Deviation threshold: `5000000000000000`
- Challenge timelock: **57,600 seconds (16 hours)**
- Healing timelock: **86,400 seconds (24 hours)**
- State flags: primary=true, backup=false, challenged=false, healing=false, deviant=false.

### Scenario results
The script read the on-chain market parameters, market accounting, oracle price, MetaOracle source addresses and lifecycle flags. It calculated bounded hypothetical collateral-value sensitivities from -1% to +5%.

For a position already at its maximum LLTV boundary, any collateral-value decline reduces permitted debt capacity proportionally. This is arithmetic sensitivity only: the harness did not alter the oracle, did not create or select a borrower position, and did not calculate a real account health factor or liquidation.

### Assessment
- **Confirmed:** the market is configured at 91.5% LLTV; fixed-$1 primary is active; a Chainlink USDe/USD backup exists; the challenge/healing timelocks are configured.
- **Not confirmed:** a permissionless way for an external attacker to move the primary price, force a backup transition, bypass the challenge process, or create bad debt.
- **Not tested yet:** challenge lifecycle under a controlled synthetic feed divergence, borrower-specific HF transitions, liquidation accounting, flash liquidity, and net P&L.

Verdict: **economic/structural sensitivity; no confirmed exploit.**

## 3. Morpho Blue sUSDS/USDT

### Verified at the pinned fork
- Market ID: `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
- Oracle: `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`
- sUSDS proxy: `0xa3931d71877c0e7a3148cb7eb4463524fec27fbd`
- EIP-1967 implementation slot and `getImplementation()` both resolve to `0x4e7991e5c547ce825bdeb665ee14a3274f9f61e0`.
- `chi`: `1120403240340369613137211387`
- `ssr`: `1000000001182641576793209935`
- `rho`: `1797753131`; fork timestamp was 888 seconds later.
- `convertToAssets(1e18)`: `1120404416972470621` (about 1.12040441697 USDS per sUSDS).
- Pause proxy is a ward.
- USDS/USD feed answer: `99995777`, 8 decimals, positive and complete, age **60,888 seconds**.
- Capped USDT/USD wrapper answer: `99929757`, 8 decimals, positive and complete, age **61,200 seconds**.
- Both observed feed ages are below the 86,400-second heartbeat reference used in the existing research record.

### Donation and accounting assessment
The implementation was resolved successfully. The source-reviewed `convertToAssets` path derives the share conversion from `chi/ssr/rho`, not directly from the raw USDS balance. The test deliberately did **not** make a donation transaction or mutate token balances. Therefore the no-donation-manipulation conclusion remains source-derived, not an empirically executed mutation test.

At this fork, raw USDS balance was slightly below computed `totalAssets()`; that difference must not be labelled a donation surplus. It is consistent with the distinction between accrued chi-based accounting and the underlying balance before a drip/update.

### Assessment
- **Confirmed:** implementation resolution; savings-rate accounting variables; current share conversion; configured feed addresses; positive/complete feed rounds and observed ages.
- **Not confirmed:** an external attacker can change chi/ssr/rho, upgrade the vault, or profit from donation/rounding manipulation.
- **Not tested yet:** fork-local token donation mutation with before/after conversion invariant, rounding fuzzing, privileged role boundaries, stale-feed acceptance/rejection, and end-to-end Morpho borrow/liquidation effects.

Verdict: **no donation exploit demonstrated; upgrade/role and oracle freshness remain areas for deeper tests.**

## 4. Aave V3 Ethereum SVR

### Verified at the pinned fork
- PoolAddressesProvider: `0x2f39d218133AFaB8F2B819B1066c7E434Ad94E9e`
- ACLManager resolved on-chain: `0xc2aacf6553d20d1e9d78e365aaba8032af9c85b0`
- Steward: `0x8b493f416f5f7933cc146b1899c069f2361cad60`
- Configured guardian: `0x2cfe3ec4d5a6811f4b8067f0de7e47dfa938aa30`
- Tested asset: cbBTC `0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf`
- Steward `isAssetListingAdmin`: **false**
- Steward `isPoolAdmin`: **false**

### Rollback simulation
Two `eth_call` simulations were executed against the steward's `disableSvrOracle(asset)` path:
- Configured guardian caller: reverted with reason `5`.
- Unprivileged zero-address caller: reverted with custom error `0x108c5551`.

These were non-persistent `eth_call` simulations. No rollback transaction was submitted and no oracle source was changed.

### Assessment
This confirms a concrete operational-control limitation for the tested steward/asset/state: the steward does not hold either of the Aave ACL roles checked, and the guardian rollback call did not succeed. The prior source-path analysis records that the rollback ultimately needs the Aave Oracle source-setting permission (AssetListingAdmin or PoolAdmin). This is a **privileged operational/incident-response risk**, not evidence that an ordinary external attacker can manipulate the feed or steal assets.

Verdict: **PRIVILEGED_OPERATIONAL_RISK for the tested rollback path; no permissionless exploit demonstrated.**

## 5. Cross-candidate attack-surface coverage

| Attack surface | Status in this tranche |
|---|---|
| Deployment, pinned fork, chain ID, bytecode | Passed for all three |
| Market/oracle address and key parameter resolution | Passed for Morpho Base and sUSDS |
| Base MetaOracle source selection and lifecycle flags | Read and recorded |
| sUSDS proxy implementation and savings-rate state | Resolved and recorded |
| sUSDS donation behavior | Source-reviewed only; no fork mutation |
| Aave ACL roles and one guardian rollback path | Read and simulated; rollback reverted |
| Synthetic price sensitivity | Arithmetic only; no oracle state mutation |
| Stale/invalid feed mutation | Not run |
| Real borrower HF and liquidation | Not run |
| Flash-loan composition / atomic arbitrage | Not run |
| Borrow/repay/withdraw/transfer scenario | Not run |
| Attacker P&L, gas, slippage and exit liquidity | Not run |
| Upgrade/timelock/privileged state changes | Not run |

## 6. Run evidence

GitHub Actions run: [50639664357](https://github.com/Amiru013/defi-lab/actions/runs/50639664357)  
Conclusion: **success**. Four jobs completed successfully. Zero signers and zero submitted transactions.

Artifacts:
- Morpho Base: [artifact 17371906229](https://github.com/Amiru013/defi-lab/actions/runs/50639664357/artifacts/17371906229)
- Morpho sUSDS: [artifact 17371960220](https://github.com/Amiru013/defi-lab/actions/runs/50639664357/artifacts/17371960220)
- Aave SVR: [artifact 17371223308](https://github.com/Amiru013/defi-lab/actions/runs/50639664357/artifacts/17371223308)
- Compound V3 smoke-only: [artifact 17371985779](https://github.com/Amiru013/defi-lab/actions/runs/50639664357/artifacts/17371985779)

Machine-readable scenario outputs are stored inside the corresponding candidate artifacts as `scenario-checks.json`.

## 7. Next tranche: stateful but fork-local tests

The next stage should use isolated per-scenario Anvil forks and controlled local-only state changes:
1. Morpho Base: controlled child-feed divergence and challenge/healing state-machine tests; identify real borrower positions before computing HF/liquidation.
2. sUSDS: donation and rounding invariants using fork-local token balance changes, with baseline restoration; test feed freshness/round validity and vault/market boundary behavior.
3. Aave SVR: compare guardian, steward owner, and authorized ACL-role simulations; inspect every affected reserve and test rollback recovery on a disposable fork.
4. Only after those pass: add borrow/repay/liquidation and flash-liquidity economic simulations with full fees, slippage, liquidity caps and net P&L.

Every synthetic mutation must be labelled as such. A fork test that injects a price or role change proves only conditional protocol behavior, not that an external attacker can cause that change in production.

## Final verdict

**3/3 protocol-specific read-only scenario checks passed. 0 confirmed exploits. 0 permissionless attacker-profit demonstrations. 1 privileged operational-control issue reproduced for the tested Aave SVR rollback path. Stateful manipulation, liquidation and P&L tests remain pending.**
