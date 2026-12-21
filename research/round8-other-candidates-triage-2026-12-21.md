# Round 8 — Other Candidate Protocol Triage
**Date:** 2026-12-21  
**Branch:** `research/round6-deep-exploitability`  
**Scope:** Save/Solend, Jupiter Lend, Marginfi v2, Drift, Compound V3 and Aave V3. Loopscale is intentionally excluded from this tranche.  
**Execution boundary:** finalized/read-only Solana RPC and Jupiter read SDK calls only. No signed transactions, no Mainnet state changes, no live borrow/liquidation, and no attacker P&L claims.

## Executive summary

The first additional-candidate pass confirms two strong Solana candidates for deeper fork work:

1. **Jupiter Lend:** all seven documented main-market programs were found on-chain; the read-only SDK returned 3 vaults and 48 listed tokens. The three vaults have 11,625, 124 and 37 positions respectively. The largest is SOL/USDC; two smaller vaults have materially higher collateral factors (85% and 88%). All three use the same Liquidity account and share one upgrade authority across the program family.
2. **Save/Solend:** the program, Main lending-market account and all 19 reserve addresses published in Save's Main Pools documentation were found at finalized commitment. All 19 reserve accounts decoded successfully using the 619-byte Reserve layout from the Solend source. Six have positive LTV; four currently show material borrow utilization.

**No permissionless exploit, unauthorized asset movement, bad-debt creation, or positive attacker P&L was demonstrated.** The current evidence is candidate prioritization and source-level oracle-path review, not a completed exploitability campaign.

## 1. Save / Solend — Main pool

### Live account evidence

- Program: `So1endDq2YkqhipRh3WViPa8hdiSpxWy6z3Z6tMCpAo`
- Main lending market: `4UpD2fh7xH3VP9QQaXtsS1YY3bxzWhtfpks7FatyKvdY`
- Main pool documented reserve list: **19/19 accounts found**.
- Every decoded reserve is 619 bytes and owned by the Save/Solend program.
- The reserve layout was checked against `Reserve::unpack_from_slice` in the public Solend mainnet source.
- Current ProgramData upgrade authority decoded from Mainnet: `RY93CZYe5g6drtG7W9PmHRPzaBLZ1uwihTzayQTmJfh`. This differs from addresses in older Save documentation; use the live on-chain ProgramData value for current control analysis. The deployed executable has not yet been reproducibly rebuilt and hash-matched to this source revision.

### Reserve snapshot

Six reserves have positive LTV. Four show material current borrowing:

| Reserve (Save documentation label) | Available liquidity | Borrowed | Utilization | LTV | Liquidation threshold |
|---|---:|---:|---:|---:|---:|
| SOL | 92,232.50 SOL | 113,746.88 SOL | 55.22% | 65% | 72% |
| USDC | 4,303,084.41 USDC | 13,532,211.74 USDC | 75.87% | 70% | 77% |
| USDT | 906,917.53 USDT | 2,455,683.96 USDT | 73.03% | 70% | 77% |
| ETH | 74.95 ETH | 21.63 ETH | 22.40% | 65% | 72% |
| mSOL | 180,824.13 mSOL | effectively zero | effectively 0% | 69% | 75% |
| stSOL | 2,869.90 stSOL | effectively zero | effectively 0% | 63% | 69% |

These are reserve-native token units, not USD values. Utilization is computed from the decoded reserve accounting fields, not from an external API estimate.

The legacy UST reserve remains in the published Main pool list with LTV and liquidation threshold both zero. Its decoded state shows approximately 773,418.62 UST-equivalent units borrowed against negligible available liquidity. This is a legacy/deprecated-reserve observation, not evidence that new UST borrowing is enabled or that the debt is permissionlessly exploitable.

The configured flash-loan fee in the 19 decoded Main reserves is **0.05% (5 bps)**. The source defines a 20% liquidation close factor. Save's public liquidation documentation describes a 5% liquidator bonus on the repaid portion. The exact deployed fee and liquidation semantics still need bytecode/source parity verification before treating the source-level behavior as definitive.

### Oracle path review

The reserve configuration contains Pyth and Switchboard account keys. Among the currently positive-LTV reserves:
- SOL: Pyth and Switchboard configured.
- USDC: Pyth configured; Switchboard key is the null key.
- USDT: Pyth and Switchboard configured.
- ETH: Pyth key is null; Switchboard configured.
- mSOL and stSOL: Pyth configured; Switchboard key is null.

The reviewed Solend source implements **Pyth-first, Switchboard-fallback**, not a median of both sources:
- Pyth is accepted if it is a valid Price account, in Trading status, younger than 240 slots, non-negative and has confidence no wider than 10% of the reported price.
- Any Pyth error is converted to a default zero result; a non-zero Pyth result is returned immediately.
- If Pyth is invalid/zero, the code tries Switchboard.
- Switchboard paths also enforce a 240-slot freshness limit and reject negative values. The reviewed Switchboard V2 path does not apply the same Pyth confidence-width check.
- No cross-source deviation comparison is visible in this reviewed `get_price` path.

This is a defense-in-depth and oracle-fallback review lead, not a demonstrated exploit. A bad Pyth value that passes Pyth's own checks is preferred over Switchboard and is not cross-checked. Conversely, an invalid Pyth value falls back to Switchboard; if the reserve has a null Switchboard key, refresh fails closed rather than accepting the invalid Pyth value. The next test must determine whether the deployed binary matches this source and whether an external attacker can influence either accepted feed.

**Data freshness caution:** 15/19 reserve accounts had their reserve-account `last_update.stale` flag set in the captured state. That flag means the reserve accounting has not been refreshed for the current slot; it is not proof that the underlying Pyth/Switchboard price itself is stale.

### Save next tests

1. Rebuild and compare the deployed executable against the exact source commit.
2. Fetch and decode the live Pyth/Switchboard accounts for the four materially borrowed reserves; compare feed timestamps/slots and confidence against the 240-slot source guard.
3. On a local Solana fork, test Pyth-valid/Switchboard-divergent, Pyth-stale/Switchboard-valid, both-stale, null-fallback, negative/zero and wide-confidence paths.
4. Enumerate live obligations and compute actual health/liquidation state after refresh, not from stale reserve snapshots.
5. Test flash-borrow/repay fee arithmetic and liquidation close-factor/bonus accounting locally; calculate exit liquidity and net P&L.

## 2. Jupiter Lend — Main market

### Live program and SDK evidence

The following documented main-market programs were found on-chain and owned by the Solana upgradeable loader:

| Component | Program ID |
|---|---|
| Earn / Lending | `jup3YeL8QhtSx1e253b2FDvsMNC87fDrgQZivbrndc9` |
| Liquidity | `jupeiUmn818Jg1ekPURTpr4mFo29p46vygyykFJ3wZC` |
| Vaults / Borrow | `jupr81YtYssSyPt8jbnGuiWon5f6x9TcDEFxYe3Bdzi` |
| Oracle | `jupnw4B6Eqs7ft6rxpzYLJZYSnrpRgPcr589n5Kv4oc` |
| Flashloan | `jupgfSgfuAXv4B6R2Uxu85Z1qdzgju79s6MfZekN6XS` |
| DEX | `jupZ4m2GqUCJ5iueMfzQf8khFfH31d4XAQt3RzCT9Vd` |
| Lending Reward Rate Model | `jup7TthsMgcR9Y3L277b8Eo9uboVSmu1utkuXHNUKar` |

All seven program accounts resolve to ProgramData accounts and currently share the same on-chain upgrade authority:
`4MsgBB5VPoTrUSp5XnfbViV386C1UnsTdifLBw33ZMSJ`.

The pinned read-only SDK `@jup-ag/lend-read@0.0.14` returned **3 vaults** and **48 listed token mints**. This is a direct SDK read of on-chain state, not the older 91-row API inventory.

### Live vaults

| Vault ID | Collateral mint | Debt mint | Positions | Collateral factor | Liquidation threshold | Max limit | Liquidation penalty |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | SOL | USDC | 11,625 | 80% | 85% | 90% | 1% |
| 106 | `27G8MtK7VtTcCHkpASjSDdkWWYfoqT6ggEuKidVJidD4` | `72puLt71H93Z9CzHuBRTwFpL4TG3WZUhnoCC7p8gxigu` | 124 | 85% | 90% | 95% | 3% |
| 112 | sUSDai | `72puLt71H93Z9CzHuBRTwFpL4TG3WZUhnoCC7p8gxigu` | 37 | 88% | 90% | 95% | 2% |

Additional state:
- All three vaults use the same Liquidity account: `7s1da8DduuBFqGra5bJBjpnvL5E9mGzCuMk1Qkh4or2Z`.
- Vault 1's SDK-reported current borrowable amount is zero at the snapshot.
- Vault 106 reports non-zero borrowable capacity; Vault 112 also reports a small non-zero borrowable amount.
- All three report `branchLiquidated=false`, zero absorbed debt and zero absorbed collateral.
- Vault 112 has a configured borrow-rate magnifier of 350; its SDK response reports a 350 reward/fee rate component on borrowing. The units are SDK-specific and must be reconciled with source before converting to an APY.
- Each vault specifies its own oracle account; those oracle accounts and their underlying source dependencies are the next decoding target.

These vaults have high collateral factors and a large position count in the SOL/USDC market, making Jupiter a strong next candidate. High LTV is a risk prioritization signal, not a vulnerability by itself.

### Jupiter next tests

1. Decode each vault oracle account and its underlying Pyth/Chainlink/RedStone or specialized source accounts.
2. Trace how Vaults consumes oracle values and which methods apply strict versus permissive freshness/confidence checks.
3. Resolve the 48 listed tokens to active liquidity reserves, supply/borrow positions, caps and available liquidity.
4. Enumerate live borrow positions and calculate health using the same integer arithmetic as the deployed program.
5. Test oracle-source failure, stale/replay, confidence/deviation, rounding, tick/branch transitions and liquidation accounting on a local fork.
6. Review flashloan CPI constraints and fee/repayment enforcement. No flashloan or state-changing operation was executed in this tranche.
7. Reproducibly build/hash-match the deployed binaries before treating public source as exact deployed implementation.

## 3. Other Solana candidates

| Candidate | What was verified | Priority / limitation |
|---|---|---|
| Marginfi v2 / Project 0 | Main program and known group account found; ProgramData upgrade authority decoded as `J3oBkTkDXU3TcAggJEa3YeBZE5om5yNAdTtLVNXFD47`. | Medium. Prior screening had 32 eligible markets and no profitable candidate; refresh market/oracle state before deeper tests. |
| Drift / Velocity | Program and ProgramData found; current upgrade authority `8jj7zJgdr5bDndc7evM74FMGwzLPmd4u4QxNzFi1BMai`. | Medium. Cross-margin and oracle-market inventory still needs a dedicated live scan. |
| Jet Protocol legacy | Program account found and upgrade authority decoded. | Low until current active markets and borrower activity are established. |

## 4. EVM candidates retained from prior verified work

- **Compound V3:** 20/20 Comet roots across Ethereum, Arbitrum, Base, Optimism and Polygon were on-chain verified in the prior snapshot. Source review found no max-age check in the reviewed Comet `getPrice()` path and timestamp asymmetry in composite feeds. This remains a high-priority EVM oracle review, but no feed was shown to violate its own heartbeat and no profitable stale-price path was demonstrated.
- **Aave V3:** 148 market rows were on-chain verified; 76 oracle dependencies complete and 72 incomplete in the reconciled Phase 39 dataset. Continue with the incomplete oracle paths and reserve-specific source validation.
- **Morpho Blue:** the Phase 39 dataset contains 7,461 market rows, but only 84 have complete oracle dependencies. Continue high-borrow markets with incomplete source/proxy resolution; do not treat API-derived configuration as direct on-chain proof.

## 5. Candidate order for the next deep-test tranche

1. **Jupiter Lend** — 11,625 positions in the SOL/USDC vault, three live vaults, high collateral factors, shared Liquidity core, dedicated Oracle and Flashloan programs.
2. **Save/Solend** — four materially borrowed Main reserves, two stablecoin markets above 73% utilization, Pyth-first/Switchboard-fallback behavior and 5-bps flash-loan fee.
3. **Compound V3** — source-level staleness concern across a large verified deployment set; heartbeat-aware per-feed testing is still needed.
4. **Drift / Marginfi** — maintain as Solana candidates pending market-level oracle/position enumeration.

## 6. Run evidence

- Solana account and reserve decode run: [50741070233](https://github.com/Amiru013/defi-lab/actions/runs/50741070233)
- Reserve evidence artifact: [17412591121](https://github.com/Amiru013/defi-lab/actions/runs/50741070233/artifacts/17412591121)
- Expanded program/account probe: [50740689338](https://github.com/Amiru013/defi-lab/actions/runs/50740689338)
- Jupiter read-only SDK discovery: [50740884182](https://github.com/Amiru013/defi-lab/actions/runs/50740884182)
- Jupiter SDK artifact: [17412099532](https://github.com/Amiru013/defi-lab/actions/runs/50740884182/artifacts/17412099532)

**Final tranche verdict:** Save/Solend and Jupiter Lend are confirmed live candidates with decoded market/reserve state. Their oracle and liquidation surfaces warrant local-fork tests. No confirmed permissionless exploit or positive attacker P&L has been found in this tranche.

## Addendum — local-fork and snapshot corrections (2026-12-21)

### Save / Solend: actual deployed-program fork result

The local-fork workflow cloned the deployed Mainnet Save program binary plus live reserve/oracle accounts, warped the local clock to the finalized Mainnet slot, and simulated the actual RefreshReserve instruction. No transaction was submitted.

- SOL reserve: failed with Custom 42 (InvalidOracleConfig). Logs: Pyth PriceTooOld, then Switchboard price stale.
- USDT reserve: same failure and same Pyth/Switchboard stale logs.
- USDC reserve: same failure; Pyth PriceTooOld, and its configured Switchboard key is the null sentinel, so no fallback feed is available.
- ETH was included in a subsequent run after correcting its Pyth account key; that result is pending and is not included in the 3/3 result.

This is direct evidence that the tested Main-pool reserves could not refresh at the captured snapshot. It is an oracle-availability / market-liveness failure, not a demonstrated permissionless price manipulation or profitable exploit. Solend source also requires reserves to be refreshed in the current slot before obligation refresh and borrow; this implies those paths are blocked while reserve refresh fails. A full obligation/liquidation transaction simulation has not yet been completed.

The Save website still displayed the Main Pool and material balances around the same period, including approximately $13.5m USDC debt and $2.45m USDT debt, so this should not be dismissed as a merely archived market. Exact timestamped feed ages and the corrected ETH result remain follow-up items.

Run: https://github.com/Amiru013/defi-lab/actions/runs/50742349263

### Jupiter Lend: latest SDK snapshot and source review

The latest read-only SDK run 50742021226 returned 3 vaults and 48 listed token mints. A nearby earlier SDK run returned a different vault set, so this enumerator is not yet treated as a complete canonical snapshot; a raw getProgramAccounts cross-check at one fixed slot is still required.

Latest run vaults:

| Vault ID | Collateral mint | Debt mint | Positions | Collateral factor | Liquidation threshold | Max limit | Liquidation penalty |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | SOL | USDC | 11,625 | 80% | 85% | 90% | 1% |
| 73 | BDsEuxFWznAP5cUCannnfjyjDtTwqN57CkGfDbjx2nNZ | SOL | 8 | 87% | 88% | 95% | 1% |
| 113 | sctmB7GPi5L2Q5G9tUSzXvhZ4YiDMEGcRov9KfArQpx | 72puLt71H93Z9CzHuBRTwFpL4TG3WZUhnoCC7p8gxigu | 2 | 75% | 80% | 90% | 5% |

The three Oracle accounts are owned by the Jupiter Oracle program and each is 279 bytes. The shared Liquidity account is owned by the Liquidity program and is 74 bytes. The account hashes and source-vector decoding are being cross-checked before the feed graph is treated as complete.

The public Fluid Solana source currently reviewed has:
- Pyth PriceUpdateV2 Full-verification requirement.
- Operate max age 600 seconds and liquidation max age 7,200 seconds.
- Pyth confidence bounds of 2% for operate and 4% for liquidation.
- Redstone and Chainlink publish-time / slot freshness checks.
- Up to four source hops per Oracle account. These are chained rate transformations, not automatically a median or quorum of four independent sources.
- Vaults operate requests both operate and liquidation rates; the liquidation path separately requests the liquidation rate.

The 2025 Offside Labs audit listed one High, two Medium and one Low finding, with the High sentinel issue and Medium oracle freshness issue marked fixed. The 2025 Certora review lists rounding, flashloan, oracle and accounting findings; its summary marks most issues fixed, with one informational rent issue acknowledged. These historical fixes must be checked against the current deployed binaries before being considered closed for the live deployment.

The source review reveals an availability asymmetry worth testing: the Vaults operate safety check requests both the operate and liquidation rates, while the liquidation path separately requests the liquidation rate. A source outage older than the 10-minute operate limit but younger than the 2-hour liquidation limit may therefore allow liquidation while blocking ordinary position operations; the exact deployed binary and account set must be verified.

Jupiter run: https://github.com/Amiru013/defi-lab/actions/runs/50742021226
Jupiter artifact: https://github.com/Amiru013/defi-lab/actions/runs/50742021226/artifacts/17412343853

### Corrected priority

1. Jupiter Lend: decode the three Oracle accounts, verify the feed graph, and run operate-vs-liquidate freshness simulations on a local fork.
2. Save / Solend: investigate the observed 3/3 reserve-refresh failures, confirm the ETH result, then quantify whether live obligations and liquidations are blocked and for how long.
3. Compound V3: continue heartbeat-aware oracle testing across the 20 verified Comet deployments.

None of these results demonstrates a permissionless attacker profit. Save currently shows a strong liveness risk; Jupiter remains a high-priority oracle / liquidation candidate pending deployed-binary verification.
### Save fork confirmation update

The corrected follow-up run [50742652873](https://github.com/Amiru013/defi-lab/actions/runs/50742652873) added the ETH reserve with the actual Pyth account from the live Reserve data. The result is now **4/4 materially borrowed Main-pool reserves failing RefreshReserve**:

- SOL: Pyth PriceTooOld; Switchboard stale.
- USDT: Pyth PriceTooOld; Switchboard stale.
- USDC: Pyth PriceTooOld; null Switchboard fallback, then InvalidOracleConfig.
- ETH: Pyth PriceTooOld; Switchboard stale.

All four return Custom 42 (InvalidOracleConfig) from the cloned deployed Save program. This materially strengthens the market-liveness concern. The test does not establish that an attacker caused the stale feeds; it establishes that at the tested finalized snapshot the configured oracle paths could not refresh these reserves. The result should be time-bounded and rechecked against a fresh slot before any public incident claim.
### Jupiter Oracle graph decode and baseline local-fork queries

Focused decoding of the live 279-byte Oracle accounts found the following source chains:

| Oracle account | Vaults observed | Source graph |
|---|---|---|
| 6uU9EvKL1rSTyw3ZqKz4hMNEB4NBCo3D3rg3n13fymHm | Vault 1 and Vault 6 | One Chainlink source: CH31Xns5z3M1cTAbKW34jcxPPciazARpijcHj9rxtemt |
| EP5krxdhV5DtNdnKtLkLG94BhQqmvBFGwBhPg9oxsBg8 | Vault 86 (0 positions in that SDK snapshot) | Two InfPool source entries, then the same Chainlink feed |
| GaDTdKQ4ccNvGpJDifQPftrjGwmdnQdSnDifhNdhf9tF | Vault 113 | StakePool source pyZMBjpWsVjKANAYK5mpNbKiws2krjRPZ2N2UYCSnbP, then the same Chainlink feed |

The Chainlink feed account CH31X... exists, is 248 bytes, and is owned by Chainlink program HEvSKofvBgfaexv23kMabbYqxasxU3mQ4ibBMEmJWHny. The StakePool account is owned by the Solana stake-pool program. The InfPool source accounts exist and are owned by their expected protocol/token programs. These source vectors are sequential conversions, not independent price feeds being medianed.

An isolated local-fork simulation cloned the deployed Jupiter Oracle program, the three Oracle config accounts, and their source accounts. At the captured fresh snapshot, get_exchange_rate (operate), get_exchange_rate_liquidate, and get_both_exchange_rate all succeeded for the SOL/USDC Chainlink oracle, the SinglePool conversion oracle from the earlier SDK snapshot, and the StakePool+Chainlink oracle. Operate and liquidation rates were identical at that snapshot. The raw fixed-point results were respectively 59.3545065, 1.460552568032789 and 66.06705592367009 at 1e15 scale.

Run: https://github.com/Amiru013/defi-lab/actions/runs/50743161785
Artifact: https://github.com/Amiru013/defi-lab/actions/runs/50743161785/artifacts/17413690804

The subsequent 1,501-slot freshness-window test is still being repaired after a test-script indentation error; no result is claimed for the stale-window scenario yet.