# PT-USDat / USDC: Morpho borrower and collateral-holder map

**Date:** 2026-12-21  
**Network:** Monad (chain ID 143)  
**Market:** `0x093bd94086b08a013c96dc0776ebf663e9300e742a2c14479211cc35da6c3439`  
**PT:** `0xa08a69ab9dd3b04d0992bc7afb2c0b907bbdc147`  
**Oracle:** `0x597921a5b5AD74A0Bf573fD7B58F80c383DCdAB2`  
**Morpho API indexed block:** 132685990  
**RPC balance / oracle snapshot block:** 132685993  
**GitHub Actions:** [Run 50764523996](https://github.com/Amiru013/defi-lab/actions/runs/50764523996)  
**Artifact:** [Download full JSON and Markdown borrower map](https://github.com/Amiru013/defi-lab/actions/runs/50764523996/artifacts/17420979359)

## Executive findings

The public Morpho Read API enumerated **24 active borrowers** for this market without an API key. Their indexed collateral totals **9,429,212.919617 PT**, closely matching the earlier direct onchain Morpho PT balance of 9,429,314.067551 PT at block 132682645. The difference is about 101.15 PT (roughly 0.0011%) and is consistent with the separate indexer/RPC snapshots and changing state; it is not treated as an unexplained token-supply deficit.

The market's collateral is highly concentrated:
- Top 1 borrower: **44.97%** of borrower collateral.
- Top 2: **83.04%**.
- Top 3: **88.10%**.
- Top 5: **95.23%**.
- Top 10: **99.35%**.

The live oracle price read at the RPC snapshot was **0.995689167844132 USDC/PT**. LLTV is 91.5%. Health factor below is calculated as:

`HF = collateral_PT × oracle_price × 0.915 / borrow_USDC`

This is the Morpho liquidation-health ratio; HF 1.0 is the liquidation boundary. Values are based on indexed position assets and the near-simultaneous RPC oracle read, not an atomic block-pinned multi-call snapshot.

## Largest borrowers

| Rank | Borrower | Type | Collateral PT | Debt USDC | Health factor |
|---:|---|---|---:|---:|---:|
| 1 | `0x46e449074b7a2287048e8b770cf866ed6afd1bd1` | EOA | 4,240,320.710513 | 3,814,832.785071 | **1.01267** |
| 2 | `0x0a12127877a785941fc79f0deabe354a79390f0f` | EOA | 3,589,406.371443 | 2,796,325.005380 | 1.16945 |
| 3 | `0x544b4b3328a94ffc8b1e5ca9ba4ec02df8b6ac66` | EOA | 477,000.000000 | 423,104.375848 | **1.02711** |
| 4 | `0x4e89953ea65af3417c2203007929426fa2d8bd52` | EOA | 441,250.578702 | 115,844.505788 | 3.47020 |
| 5 | `0x1b648ade1ef219c87987cd60eba069a7faf1621f` | Contract | 231,666.540703 | 180,077.319299 | 1.17206 |
| 6 | `0x3c60b1a4abb27492e076a7d78604f1880262e10e` | EOA | 107,402.721211 | 92,776.874156 | **1.05468** |
| 7 | `0x35010db54a96f869e80fcb0c71341e2c66110832` | EOA | 78,696.683588 | 57,263.711855 | 1.25205 |
| 8 | `0x50866379f41104f82b3db722db2fc148af0d1fe6` | Contract | 74,659.934911 | 57,648.302635 | 1.17990 |
| 9 | `0x3c6251a760f471f5f1d7f064fe9b92aa277b30fc` | Contract | 71,906.232342 | 61,552.251383 | **1.06431** |
| 10 | `0x819a1d34873ec46e8dd6c7de14429f5a07e47ff9` | EOA | 55,629.287934 | 47,150.012496 | 1.07490 |

## Potentially important non-Morpho PT inventory

One borrower contract, `0x5435b8b0843206fa8fc99453a3112713e6f0fd46`, has:
- Morpho collateral: **12,136.051750 PT**
- Morpho debt: **8,755.093474 USDC**
- Separate wallet-held PT balance: **35,628.910520 PT**
- Runtime code length: 171 bytes

Safe interface calls on Monad returned **five owners**, **threshold 2**, and an empty enabled-modules list. The `getGuard()` probe reverted, so guard status remains unverified. This is a real, non-Morpho PT balance larger than the 10,000 PT used in the earlier fork mechanism test, but it is held by a 2-of-5 smart account, not by an attacker-controlled permissionless pool. An external attacker cannot treat it as available inventory without compromising or obtaining approval from the required owners.

The Safe's five owner addresses are retained in the JSON artifact rather than duplicated here. A cross-chain explorer search also labels the same address as a Safe smart account, but the Monad Safe interface reads above are the primary evidence for its current configuration.

## Near-liquidation sensitivity

- Borrower #1 has HF **1.01267**. Holding debt and collateral constant, an oracle-price decline of about **1.25%** would bring it to the liquidation boundary.
- Borrower #3 has HF **1.02711**, requiring about **2.64%** decline.
- Borrower #6 has HF **1.05468**, requiring about **5.18%** decline.
- Borrower #9 has HF **1.06431**, requiring about **6.04%** decline.

These are threshold calculations, not proof that the required 900-second TWAP move can be produced at a profitable cost. The previous self-funded Pendle buy-then-sell test lost 0.618523 USDC on 1,000 USDC and did not cause liquidation.

## What this does and does not establish

**Established:**
- All 24 active Morpho borrowers were enumerated through the public Morpho Read API.
- Their collateral and debt values were retrieved.
- Borrower address type was checked using `eth_getCode`.
- Wallet-held PT was separately checked with ERC-20 `balanceOf`.
- The 35,628.91 PT Safe wallet was probed for owners, threshold, and enabled modules.
- The script and output are read-only; no mainnet transactions were sent.

**Not established:**
- Complete token-wide holder distribution outside Morpho.
- Whether the 35,628.91 PT Safe would sell or lend to any third party.
- A permissionless way for an external attacker to access the Safe's PT.
- A profitable sustained TWAP manipulation or end-to-end liquidation exploit.

## Remaining blocker for complete token-wide holder map

The Monad public RPC providers tested cap `eth_getLogs` ranges at 500 blocks and then rate-limited the historical scan (HTTP 429). MonadScan documents indexed token-holder data through Etherscan V2, but the token-holder-list endpoint is PRO / Standard plan and requires an API key.

To finish the token-wide holder map, add a Standard-plan Etherscan API key as GitHub Actions secret `ETHERSCAN_API_KEY` in the repository. Do not commit the key or paste it into chat. The independent workflow `PT-USDat holder reconstruction` is already wired to use that secret and upload the verified balance list.

## Current verdict

**Morpho borrower inventory is now mapped. The market is highly concentrated and has at least one large borrower close to liquidation. A 35.63k PT balance exists in a 2-of-5 Safe account, but it is not permissionless attacker inventory. Complete non-Morpho holder attribution and a profitable external-attacker route remain unconfirmed.**
