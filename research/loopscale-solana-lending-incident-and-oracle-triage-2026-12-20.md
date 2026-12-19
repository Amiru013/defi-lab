# Loopscale Solana Lending — Incident, Oracle and Vault-Risk Triage
**Research date:** 2026-12-20  
**Status:** high-priority candidate; public-source triage complete and core/BEAM executable program accounts independently confirmed on Solana Mainnet. ProgramData upgrade-authority decoding is queued.  
**Scope:** defensive review of public documentation and incident statements. No live transaction, market manipulation, or state change was performed.

## Executive summary
Loopscale is an order-book-based Solana lending protocol with curated vaults. It deserves immediate priority in this research program for three reasons:
1. It supports non-standard collateral, including LP and staked assets, and uses curator-defined collateral eligibility, LTV/liquidation thresholds, loan sizes and duration.
2. It had a public security incident in November 2026 affecting the SOL and USDC Genesis Vaults. The protocol described one path involving a collateral asset-pricing configuration mismatch and another involving an abnormal-rate loan affecting vault NAV/redemption accounting.
3. Its vault architecture can route idle liquidity into external variable-rate lending protocols (currently described in its documentation as Marginfi), adding a dependency beyond the core order-book program.

The protocol stated that affected vaults were made whole and no user deposits incurred losses. It reported restoration of deposits, withdrawals and loan management on November 7. A December 3 public update separately said the Hylo USDC and hyUSD vaults were paused as a precaution while the Hylo team investigated, while other Loopscale markets and vaults continued operating normally. These are protocol-reported statements and should be independently reconciled against on-chain state.

## Architecture and risk surface
### Core lending model
Loopscale describes itself as a modular order-book lending protocol. Lenders define eligible collateral, fixed rates and loan durations; borrowers match against those offers. This differs from a single shared pool with a utilization-driven rate curve.

### Curated vaults
Official documentation states that:
- Vaults pool depositor funds and allocate them to selected Loopscale markets.
- Curators choose eligible collateral, rates, terms, max loan size and liquidity buffer.
- Curators can enable Optimized Liquidity, which routes idle capital to external variable-rate lending protocols (the documentation names Marginfi).
- A liquidity buffer supports instant withdrawals; if liquidity is low, a withdrawal queue or fee may apply.
- Vault LP positions for Genesis vaults may themselves be used as collateral.

### Defensive control priorities
1. **Asset identity and price binding:** ensure collateral mint, collateral identifier, oracle feed and loan-market configuration are bound to the same asset. Reject mismatched asset identifiers and stale or ambiguous mappings.
2. **Loan valuation and NAV accounting:** test how fixed-rate, unusually high-rate loans are marked in vault NAV; apply independent bounds and conservative treatment of unseasoned or illiquid loans.
3. **Withdrawal accounting:** ensure share pricing, redemption limits and vault liquidity buffers remain robust when a loan is newly originated, repriced, sold or assigned.
4. **External strategy dependencies:** trace Optimized Liquidity positions into external lenders and verify the exit/liquidity path separately.
5. **Oracle governance:** map the BEAM oracle program, underlying price sources, freshness checks, feed configuration and upgrade authority.
6. **Operational/API separation:** the incident statement distinguished public program logic from private transaction-building APIs. API hardening must not be the only defense; on-chain invariants should independently reject inconsistent asset and valuation state.

## Historical incident record
### November 5–7, 2026
Loopscale publicly stated that a sustained campaign targeted the SOL and USDC Genesis Vaults and that it paused protocol activity. Its November 6 update described two contained paths at a high level:
- a collateral-pricing configuration mismatch that caused collateral to be valued as a different asset and enabled an undercollateralized loan from the SOL Genesis Vault;
- a loan with an extreme interest rate that affected USDC Genesis Vault NAV and enabled a disproportionate redemption, which Loopscale said its systems halted.

Loopscale stated that affected vaults were made whole and no user deposits incurred a loss. On November 7 it stated that deposits, withdrawals and full loan management were restored. The protocol also said a technical post-mortem would be published; the full post-mortem was not independently located during this pass.

### December 3, 2026
A public Loopscale update reported a precautionary pause of the Hylo USDC and hyUSD vaults while the Hylo team investigated. The same update stated that other markets and vaults continued operating normally. Treat this as a separate partner/vault-specific status item, not evidence that the November Genesis Vault incident recurred.

## Program candidates and on-chain verification status
Candidate addresses queued for read-only Solana RPC checks:
- Loopscale core lending program: `1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78`
- Loopscale BEAM oracle program: `beamVVkNmKeXcuZ6zLpC9eM5YgVyAn4Z9xdPrz3gCW2`

The addresses were initially drawn from public protocol/security research and program directories, then independently read through Solana Mainnet RPC at slot 483560077 (core) and 483560078 (BEAM). Both accounts were found, marked executable, owned by `BPFLoaderUpgradeab1e11111111111111111111111`, and had 36-byte Program account data. This verifies deployed executable program accounts, not the current lending-market state or the oracle's configured price sources. The next automated run decodes the associated ProgramData accounts to record deployment slot and upgrade authority. Follow-up work must inspect the deployed BEAM configuration and price mappings.

## Current classification
- **Confirmed from public protocol statements:** November 2026 incident, two described classes of accounting/configuration failure, temporary pause, stated restoration on November 7, and December 3 Hylo vault pause.
- **Confirmed from official documentation:** order-book model, curator-set collateral/loan terms, vault allocation, liquidity-buffer behavior, and optional external idle-capital deployment.
- **Confirmed on-chain:** core and BEAM executable program accounts exist and are owned by the upgradeable BPF loader.
- **Pending on-chain verification:** ProgramData upgrade authority, current vault accounts, active market state, current oracle configuration and actual price-source mappings.
- **Not established:** current exploitable weakness, unremediated incident path, current user loss, or a profitable attack path.

## References
- Loopscale docs — Vaults: https://docs.loopscale.com/using-loopscale/earn
- Loopscale docs — Advanced Lending: https://docs.loopscale.com/using-loopscale/advanced-lend
- Loopscale public program repository: https://github.com/LoopscaleLabs/loopscale-program-library
- Loopscale core program candidate: `1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78`
- Loopscale BEAM oracle candidate: `beamVVkNmKeXcuZ6zLpC9eM5YgVyAn4Z9xdPrz3gCW2`
- RPC evidence: `artifacts/solana/solana_program_probes.csv`, run slot 483560077–483560078, workflow https://github.com/Amiru013/defi-lab/actions/runs/50544504746
- Loopscale November 5–7 incident and restoration statements: https://twiscan.com/en/x/LoopScale
- Solana Compass incident coverage: https://solanacompass.com/news/loopscale-pauses-protocol-after-week-long-attack-campaign-on-its-sol-and-usdc-genesis-vaults
- Current Dec 3 Hylo vault status: https://teapaw.org/loopscale

## Limitations
This is a public-source triage note, not a full Loopscale contract audit or complete market inventory. Program addresses and current vault state still require independent RPC confirmation. The protocol's full technical post-mortem was not independently located in this pass.
