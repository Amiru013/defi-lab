# Loopscale Solana Lending — Incident, Oracle and Vault-Risk Triage
**Research date:** 2026-12-20  
**Status:** high-priority candidate; public-source triage complete, core/BEAM executable program accounts independently confirmed on Solana Mainnet, and Loopscale's public legacy asset/oracle registry extracted for read-only account verification. ProgramData upgrade-authority decoding and current loan-to-market binding remain queued.  
**Scope:** defensive review of public documentation and incident statements. No live transaction, market manipulation, or state change was performed.

## Executive summary
Loopscale is an order-book-based Solana lending protocol with curated vaults. It deserves immediate priority in this research program for three reasons:
1. It supports non-standard collateral, including LP and staked assets, and uses curator-defined collateral eligibility, LTV/liquidation thresholds, loan sizes and duration.
2. It had a public security incident in November 2026 affecting the SOL and USDC Genesis Vaults. The protocol described one path involving a collateral asset-pricing configuration mismatch and another involving an abnormal-rate loan affecting vault NAV/redemption accounting.
3. Its vault architecture can route idle liquidity into external variable-rate lending protocols (currently described in its documentation as Marginfi), adding a dependency beyond the core order-book program.

The protocol stated that affected vaults were made whole and no user deposits incurred losses. It reported restoration of deposits, withdrawals and loan management on November 7. A December 11 public update said the Hylo USDC and hyUSD vaults were paused while Hylo investigated unusual activity; Loopscale said the pause would remain until more information was available and that other markets and vaults continued operating normally. A December 16 Loopscale post announced a new SMB Leverage vault, but that does not establish that the two Hylo vaults had reopened. These are protocol-reported statements and should be independently reconciled against on-chain state.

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

### Published asset/oracle registry

Loopscale's public legacy documentation publishes separate principal and collateral asset tables. The principal table lists USDC, USDT, SOL, EURC, BONK and WEN with oracle account addresses. The collateral table publishes asset-specific LTV, liquidation-ratio and oracle fields for a much wider set, including SOL, stablecoins, WEN, JitoSOL, JTO, mSOL, bSOL, JUP, wrapped BTC/ETH, Pyth, Wormhole W, WIF, RLB, BONK, wstETH, Orca and numerous liquid-staking derivatives and LP tokens. This is a useful candidate registry, not a verified live market inventory: the documentation is from the legacy docs repository and may be stale.

The risk-management documentation states that each loan may have principal and collateral pricing oracles selected in the initial order, while the connected oracle set is determined by the Loopscale team. The docs also explicitly warn that manipulated or incorrect oracle inputs can cause premature liquidations or bad debt. This makes the per-loan binding between asset mint, order terms, oracle account and actual deployed oracle program a critical verification target.

A finalized Solana RPC pass parsed 74 published registry rows (6 principal, 68 collateral), covering 71 unique oracle accounts. It found 70/71 unique oracle accounts; the one missing oracle is the documented WEN? No: it is the wMatic collateral oracle 5JQ3vHYR38aPUu1L1qHRhYXZWYFCCzox2HavyGypwVWP. The RPC returned no account for that address at the finalized commitment used. The probe had no RPC errors. The two asset references with no account at that same snapshot were sTSoN7tYft63PJjHw2NcgJ43saq3NiE3XCdfvXXcTrD and he1iusmfkpAdwvxLNGV8Y1iSbj4rUy6yMhEA3foJYDW (hSol). These may be stale or invalid documentation references; do not treat them as zero-balance assets.

The 70 found unique oracle accounts were owned by:
- Pyth Receiver program: 29
- Pyth legacy program: 6
- Switchboard v2 program: 2
- Sanctum Single Validator program: 14
- Sanctum program: 4
- SPL Stake Pool program: 5
- Meteora Vault program: 4
- Orca Whirlpool program: 6

The six Orca entries (orcaBONKSOL, orcaUSDTUSDC, orcaJLPSOL, orcaJLPUSDC, orcaWIFSOL, orcaSolUSDC) each use an address that is simultaneously the documentation's asset reference and oracle account. The account owner is the Orca Whirlpool program and the account data length is 653 bytes, matching the official Whirlpool account layout. These are Whirlpool pool-state accounts, not ordinary SPL mint accounts. The public docs therefore use a token URL for a pool-state address in these six rows; the field must be treated as an asset reference until the live market's assetIdentifier is reconciled.

The six pool states were decoded read-only at Solana slot 483566890. Token mints, vaults, tick, fee rate, sqrtPriceX64 and vault token balances were extracted. The spot ratios below are derived from sqrtPriceX64 and token decimals; they are current pool-state ratios, not proof that Loopscale/BEAM consumes them as spot prices.

| Published collateral | Pool pair (A/B) | Current B per A | Vault A | Vault B | Fee rate raw |
|---|---|---:|---:|---:|---:|
| orcaBONKSOL | SOL / BONK | 29,399,121.8871 | 342.972955471 SOL | 13,487,506,445.395 BONK | 3000 |
| orcaUSDTUSDC | USDC / USDT | 1.000604780 | 133,419.151592 USDC | 246,900.643215 USDT | 100 |
| orcaJLPSOL | SOL / JLP | 18.137383292 | 176.059052393 SOL | 917.553241 JLP | 1600 |
| orcaJLPUSDC | JLP / USDC | 3.319842632 | 100,927.593556 JLP | 100,207.306873 USDC | 200 |
| orcaWIFSOL | SOL / WIF | 504.173056554 | 320.816006610 SOL | 559,627.975414 WIF | 400 |
| orcaSolUSDC | SOL / USDC | 60.152513820 | 935.834930763 SOL | 47,623.514786 USDC | 200 |

This is a material DEX-state dependency. Whether the BEAM oracle reads the Whirlpool sqrtPrice, derives a TWAP, applies confidence/deviation checks, or uses another valuation method remains unverified until the BEAM account mapping and deployed code path are decoded.

A third-party client repository contains a measured mainnet-state simulation showing Loopscale's health-check remaining-account grouping for oracleType 19 (BEAM price account), including a live market-information account and the BEAM price account E22Z2nKBdA3RpJhM8G2mB35zFA95Qdbs3WGbMNxFhmuH. The test states that simulations used mainnet state with signature verification disabled and nothing was signed or sent. It also documents AssetData fields: assetIdentifier, quoteMint, oracleAccount, oracleType, maxUncertainty, maxAge, decimals, LTV and liquidation threshold. Pyth's official Solana SDK explicitly documents that get_price_no_older_than(maximum_age) fails when publish_time is older than maximum_age, with maximum_age expressed in seconds: https://docs.pyth.network/pro/use-prices-on-blockchain/solana.

The next read-only probe successfully decoded **101 MarketInformation accounts** (account data length 25,785 bytes, including an 8-byte trailer beyond the generated client's decoded 25,777-byte layout). **87 accounts contained populated AssetData entries**, yielding **1,574 populated asset slots** and **16 distinct oracleType values**. This is a market-configuration inventory, not a claim that all 87 markets are currently borrowable or economically active.

| oracleType | Populated asset slots | Unique oracle accounts | Interpretation |
|---:|---:|---:|---|
| 19 | 573 | 4 | BEAM price account (identified by third-party measured client) |
| 1 | 441 | 49 | Quote-asset pricing path (third-party measured client) |
| 5 | 258 | 47 | Unmapped; requires source/behavior decoding |
| 6 | 116 | 28 | Account-only group in measured client; full mapping incomplete |
| 3 | 55 | 4 | Unmapped |
| 9 | 53 | 27 | Account-only group in measured client; full mapping incomplete |
| 18 | 24 | 15 | Unmapped |
| 2 | 16 | 2 | Unmapped |
| 8 | 9 | 4 | Unmapped |
| 17 | 9 | 6 | Unmapped |
| 16 | 9 | 6 | Unmapped |
| 12 | 5 | 4 | Unmapped |
| 11 | 2 | 1 | Unmapped |
| 4 | 2 | 2 | Unmapped |
| 14 | 1 | 1 | Unmapped |
| 10 | 1 | 1 | Unmapped |

The 573 type-19 entries use four oracle accounts: E22Z2nKBdA3RpJhM8G2mB35zFA95Qdbs3WGbMNxFhmuH (450 slots), H84M3es89eLfGRDhUFxo7xgTQmhzAx4h2oBexU7WNiGN (119), 8YbqPry4EkNqGj2tV5RNrUE6Wi7owpCmcZqMxaaYT4Jk (2), and 69oaFtf9MWJjmLWxJg5dhN5fGHLmLzYpvx3CwHSp8agq (2). The raw maxAge field among type-19 entries is 300 for 293 slots, 65535 for 151, 3600 for 40, 900 for 39, 1200 for 31, 14400 for 13, 43200 for 3 and 4320 for 2. Raw maxUncertainty is 50000 for 418, zero for 132, 30000 for 10, 100 for 6 and 20000 for 4. These are stored integer values; their units and exact enforcement semantics have not yet been confirmed from deployed BEAM/core code.

The live account join then resolved **all 185 unique oracle accounts** referenced by the 1,574 populated asset slots and verified **346 unique asset addresses**. The account-owner distribution is:
- Orca Whirlpool: 47 accounts
- Exponent Core: 32
- Pyth Receiver: 28
- Sanctum Single Validator: 29
- Sanctum: 9
- SPL Stake Pool: 11
- Loopscale BEAM: 4
- Meteora Vault: 4
- Raydium CLMM: 6
- Meteora Pools: 2
- Switchboard On-Demand: 2
- Etherfuse Stablebond: 1
- Perena Numeraire: 1
- Stabble Stable Swap: 1
- Two additional owner programs: 2 accounts each, still unclassified.

Joining oracleType to account owner reveals concrete source families:
- type 1 (441 slots): 270 Sanctum Single Validator, 93 SPL Stake Pool, 78 Sanctum. The third-party client describes this as quote-asset pricing; these are stake-pool/LST state accounts.
- type 3 (55 slots): all 55 are Meteora Vault-owned accounts.
- type 5 (258 slots): all 258 are Orca Whirlpool-owned accounts (47 unique pool accounts).
- type 6 (116 slots): all 116 are Pyth Receiver-owned accounts (28 unique PriceUpdateV2 candidates).
- type 19 (573 slots): all 573 are owned by the Loopscale BEAM program (four BEAM price accounts).
- Remaining types 2, 4, 8, 9, 10, 11, 12, 14, 16, 17 and 18 remain unmapped pending further account/IDL analysis.

The market join discovered **47 distinct Orca Whirlpool state accounts** used by type-5 entries, not just the six in the public legacy registry. All 47 were decoded from the official 653-byte Whirlpool layout, including token mints, vaults, sqrtPriceX64, current tick, liquidity and fee-rate fields. The vault token balances were read from SPL token-account bytes in batched getMultipleAccounts calls, avoiding the public RPC's getTokenAccountBalance 429/403 responses. Thus the pool-state and vault-balance evidence is available for all 47 accounts; no assumption is made that BEAM/Loopscale consumes the sqrtPrice as a spot price until its deployed program logic is decoded.

This is a major expansion beyond the legacy documentation list: the live MarketInformation state exposes hundreds of BEAM-typed asset entries and a broad range of other oracle types. The Pyth Receiver accounts were then decoded against the official PriceUpdateV2 layout. **47 unique Pyth Receiver accounts** were decoded and all 47 reported the Full verification variant. Full verification establishes the account's verification state; it does not establish freshness.

Among the 116 MarketInformation asset slots using oracleType 6, 79 have a Pyth publish age greater than the raw maxAge value if maxAge is interpreted as seconds. Restricting to entries with positive LTV, 74 of 93 exceed that raw age bound; among entries with LTV raw at least 500,000, 36 of 55 exceed it. Sixteen of the 28 unique type-6 oracle accounts are over at least one configured maxAge value. The oldest examples include DQ4C1tzv… (about 40.9 million seconds old, 14 market entries, maxAge raw 300 and LTV raw 300,000), GwXYEfmP… (about 40.9 million seconds, 14 entries, LTV raw 500,000), 6nrLmQDX… (about 32.1 million seconds, 14 entries, LTV raw 400,000), and 8EWYFU21… (about 22.8 million seconds, 13 entries, LTV raw 500,000). These ages are computed from Pyth publish_time at the same finalized snapshot.

This is a **conditional freshness/configuration finding**, not a confirmed exploitable oracle failure. The MarketInformation account still contains the asset/oracle configuration, but the live program may reject stale prices using maxAge, the asset may not be enabled for active positions, or the corresponding market may have no open debt. If maxAge is enforced in seconds, stale feeds are more likely to cause health-check/borrow/liquidation availability failures than to provide an attacker with a usable stale price. No stale-price acceptance has been demonstrated.

The live Loan-account scan has now been completed at finalized Solana slot **483571099** (2026-12-19 22:38:04 UTC). The Loopscale program returned **4,744 Loan accounts**, all 1,658 bytes long. The scanner decoded the generated client's first 1,634-byte layout and joined its five ledger slots, five collateral slots and 5×5 weight/LTV/liquidation matrices to MarketInformation. It found **2,899 ledger entries with outstanding debt** across **42 MarketInformation markets**, and **2,891 collateral-to-oracle exposure rows**. Each Loan account is 24 bytes longer than the generated client's layout, but all 24 trailing bytes were zero in all 4,744 accounts in this snapshot.

Most importantly, **eight outstanding loan ledgers** are linked through non-zero collateral weights to four Pyth Receiver accounts whose publish times exceed the corresponding raw maxAge value (900) by a very large margin:
- Pyth account 7zWGncBP…: three loan exposures, collateral Xsue…, total debt 177.300766 USDC.
- Pyth account 9owhtgrd…: one exposure, collateral XsoCS…, total debt 9.505662 USDC.
- Pyth account E8WFH8br…: two exposures, collateral XsDo…, total debt 2,861.657729 USDC.
- Pyth account 2w1Tg1XT…: two exposures, collateral Xsc9…, total debt 46.278992 USDC.

Together these eight loans carry **3,094.743149 USDC** outstanding debt. Their recorded collateral amounts are 2.59369171, 6.23808420 and 0.10667233 units of Xsue…; 0.02634258 XsoCS…; 0.13427633 and 17.19079127 XsDo…; and 0.50000000 and 0.14661414 Xsc9… (the corresponding Token-2022 mints have eight decimals). All eight belong to MarketInformation account EK6Xyzmt…; its principal mint is USDC (EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v). The same market has 17 outstanding ledger entries and **19,266.154552 USDC** total ledger debt, so the stale-Pyth-linked subset is about **16.06%** of that market's recorded debt. The corresponding AssetData entries show raw LTV values of 400,000 or 600,000 and liquidation thresholds of 600,000 or 750,000. The eight collateral weights in the Loan matrix are non-zero (1,000,000), so these are not merely unused asset rows in MarketInformation. The same market's USDC principal asset is also oracleType 6, but its Pyth Receiver account Dpw1EAVr… was only 28 seconds old at the snapshot (maxAge raw 300), so the observed staleness is specific to the four collateral feeds rather than a global Pyth outage. All eight stale-linked ledgers also share endTime 2026-08-27 13:32:29 UTC, about 114 days before the snapshot; the meaning of this endTime field and raw loanStatus/ledgerStatus values is not yet confirmed, so this is recorded as a maturity/status anomaly rather than classified as default.

Pyth's official SDK defines get_price_no_older_than(maximum_age) in seconds and rejects a PriceUpdateV2 whose publish_time is older than that maximum. Therefore, if Loopscale's deployed type-6 path passes AssetData.maxAge (900) into this Pyth freshness function, these eight outstanding collateral positions are far beyond the allowed age. **The missing proof is whether the deployed Loopscale program actually invokes that freshness-checked method for oracleType 6, or uses another path.** If it does enforce freshness, the likely concern is that health checks, withdrawals, refinancing or liquidation of these positions may fail until fresh Pyth updates are posted; this is an availability/liquidation-path risk, not proof that stale prices are accepted or that bad debt has occurred. No mainnet transaction was sent and no borrow/liquidation was simulated on public mainnet.

The next validation target is the closed-source BEAM/type-19 path and the deployed type-6 Pyth consumer path. The current evidence is enough to prioritize the EK6X market for a local/fork-only behavior test, but not enough to label it a confirmed vulnerability.

A new read-only script, scripts/probe_loopscale_oracle_registry.py, parses these published tables, probes each oracle and mint account at Solana finalized commitment, records account owner/data length/executable status, and flags cases where the documented oracle address is identical to the SPL token mint. It does not yet decode Pyth/Switchboard/BEAM payloads or prove that a documented mapping is still active.

### December 11, 2026 Hylo collateral event

A December 13 report says the December 11 Hylo Earn Pool incident burned 9,863,670 hyUSD; the pool balance reportedly fell from about 12.66 million to 2.89 million hyUSD, approximately 78% gross reduction. The affected Loopscale Hylo USDC Vault accepted eHYUSD shares and related Hylo positions as collateral for USDC loans. Loopscale paused its Hylo USDC and hyUSD vaults while Hylo investigated. The available reporting says the other Loopscale markets/vaults continued operating normally at that time and provides no current loan-by-collateral breakdown, collateral valuations or liquidation recoveries.

This is a current collateral/NAV dependency risk, not proof of an oracle code defect. The economic transmission path is conditional: loss in the underlying Hylo pool can reduce the backing value of eHYUSD shares; if those shares collateralize outstanding USDC loans, borrower health and liquidation recovery can deteriorate. Whether this creates bad debt depends on active loan balances, share redemption mechanics, liquidation execution and recoveries, none of which are yet independently quantified.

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
- **Confirmed from public protocol statements:** November 2026 incident, two described classes of accounting/configuration failure, temporary pause, stated restoration on November 7, and December 11 Hylo USDC/hyUSD vault pause.
- **Confirmed from official documentation:** order-book model, curator-set collateral/loan terms, vault allocation, liquidity-buffer behavior, and optional external idle-capital deployment.
- **Confirmed on-chain:** core and BEAM executable program accounts exist and are owned by the upgradeable BPF loader; 70 of 71 unique documented oracle accounts exist at finalized commitment; 101 MarketInformation accounts, 1,574 populated asset slots, 346 asset addresses and 185 unique oracle accounts were decoded; 47 live Orca Whirlpool pool states and vault balances were decoded.
- **Pending on-chain verification:** ProgramData upgrade authority, current vault accounts, BEAM price payload decoding and the deployed type-6/type-19 enforcement paths for maxAge/maxUncertainty. Pyth PriceUpdateV2 accounts, active Loan-to-oracle joins and the stale-Pyth debt subset have been decoded.
- **Not established:** current exploitable weakness, unremediated incident path, current user loss, or a profitable attack path.

## References
- Loopscale docs — Vaults: https://docs.loopscale.com/using-loopscale/earn
- Loopscale docs — Advanced Lending: https://docs.loopscale.com/using-loopscale/advanced-lend
- Legacy asset/oracle registry: https://github.com/LoopscaleLabs/legacy-docs/blob/18e13425320bbf57f00bd76ec341b3ec7f43729f/docs/concepts/loopscale/asset-parameters.md
- Legacy risk management/oracle policy: https://github.com/LoopscaleLabs/legacy-docs/blob/18e13425320bbf57f00bd76ec341b3ec7f43729f/docs/concepts/loopscale/risk-management.md
- Loopscale public IDL repository: https://github.com/LoopscaleLabs/jpeg-idls
- Loopscale client/oracle group analysis and measured mainnet simulation (third-party, not official): https://github.com/sava-software/idl-clients/blob/1d6e5aec1d8c5d11d48e8a26ba5c4e24ef07274c/idl-clients-bundle/src/main/java/software/sava/idl/clients/loopscale/LoopscaleClient.java
- Measured remaining-account simulation test: https://github.com/sava-software/idl-clients/blob/1d6e5aec1d8c5d11d48e8a26ba5c4e24ef07274c/idl-clients-bundle/src/test/java/software/sava/idl/clients/loopscale/LoopscaleRemainingAccountsTests.java
- Orca Whirlpool account layout: https://github.com/orca-so/whirlpools/blob/044d08286c12eff1948b78f8cb692bb9e05ebdcd/programs/whirlpool/src/state/whirlpool.rs
- Latest Loopscale finalized oracle/loan evidence artifact: https://github.com/Amiru013/defi-lab/actions/runs/50548891696
- Loopscale Dec 11 Hylo pause statement: https://www.teapawt.org/loopscale
- Dec 11 Hylo Earn Pool event coverage and collateral context: https://www.cropty.io/wallets/news/loopscale-pauses-two-hylo-vaults-after-earn-pool-attack
- Loopscale public program repository: https://github.com/LoopscaleLabs/loopscale-program-library
- Loopscale core program candidate: `1oopBoJG58DgkUVKkEzKgyG9dvRmpgeEm1AVjoHkF78`
- Loopscale BEAM oracle candidate: `beamVVkNmKeXcuZ6zLpC9eM5YgVyAn4Z9xdPrz3gCW2`
- RPC evidence: `artifacts/solana/solana_program_probes.csv`, run slot 483560077–483560078, workflow https://github.com/Amiru013/defi-lab/actions/runs/50544504746
- Loopscale November 5–7 incident and restoration statements: https://twiscan.com/en/x/LoopScale
- Solana Compass incident coverage: https://solanacompass.com/news/loopscale-pauses-protocol-after-week-long-attack-campaign-on-its-sol-and-usdc-genesis-vaults
- Current Dec 3 Hylo vault status: https://teapaw.org/loopscale

## Limitations
This is a public-source triage note, not a full Loopscale contract audit or complete market inventory. Program addresses and current vault state still require independent RPC confirmation. The protocol's full technical post-mortem was not independently located in this pass.
