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
