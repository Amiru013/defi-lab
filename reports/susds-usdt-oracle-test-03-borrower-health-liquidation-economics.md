# Morpho Blue sUSDS/USDT — Test 03: borrower health and liquidation economics

**Status:** Borrower state and raw position fields verified onchain; liquidation profitability remains unproven.
**Branch:** `research/susds-oracle-stale-feed-fork`
**Ethereum block:** `26,729,153`
**Market ID:** `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
**Oracle:** `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`
**LLTV:** 96.5%

## 1. Snapshot and verification

- Morpho public API indexed block: `26,729,153`.
- Direct Ethereum RPC latest block: `26,729,153`.
- Borrowing positions returned: **25**.
- Direct Morpho Blue `position(bytes32,address)` reads at the same block matched the indexed `borrowShares` and collateral amounts for **25/25** borrowers.
- No position had HF below 1 at this snapshot.
- Total indexed debt: **25,919,084.981835 USDT**.
- Total collateral: **25,591,838.232162744679541719 sUSDS**.

Borrower debt assets are taken from the Morpho public indexed API. The raw collateral and borrow-share fields are independently matched against Morpho Blue contract state at the same block. This is a read-only screen, not an atomic transaction simulation.

## 2. Current risk distribution

| Health factor | Borrowers |
|---|---:|
| HF < 1.00 | 0 |
| HF < 1.02 | 3 |
| HF < 1.05 | 11 |
| HF < 1.10 | 17 |

The four closest positions are:

| Borrower | Debt (USDT) | HF |
|---|---:|---:|
| `0x86af1601fa794aafb3ff31ae9ca5d9696b24b030` | 500,649.8145 | 1.012842 |
| `0x511b87e4dc0aed8428f558456c4b4a9a1ca6f25d` | 1,903.9645 | 1.014565 |
| `0xc4a38a50e7319bc1d19a9180d1d3903c0f46dd00` | 18,636.3529 | 1.016430 |
| `0xcab6b18d178502d6e18609a5f7228011cbf34f56` | 174,964.2214 | 1.020084 |

## 3. Counterfactual price sensitivity

A uniform synthetic oracle price decline was applied mathematically to the same snapshot. No feed was changed in this stage and no liquidation method was called.

| Synthetic oracle price decline | Positions that move below HF 1 |
|---|---:|
| 0.5% | 0 |
| 1.0% | 0 |
| 2.0% | 4 |

The fourth position is only marginally below the threshold after the 2% scenario (modeled HF approximately 0.99968); a small change in accrued debt or price could change that classification. The first three have more margin below 1 in the same scenario.

## 4. Theoretical liquidation incentive

Morpho Blue's documented health-based liquidation incentive factor is:

`LIF = min(1.15, 1 / (1 - 0.3 × (1 - LLTV)))`

At LLTV 96.5%:

- LIF ≈ **1.01061142**.
- Gross incentive ≈ **1.06114% of debt repaid**.

If all four positions became liquidatable under the hypothetical 2% price decline and were fully repaid, the aggregate debt represented by those four rows is approximately **696,154.35 USDT**. The formula implies a gross incentive of approximately **7,387.19 USDT**, before gas, financing, swap fees, price impact, MEV, and execution risk. At the shocked oracle price, the modeled collateral seized for full repayment is approximately **639,960 sUSDS**.

This is a theoretical upper-bound illustration, not an executable profit estimate. The four positions are not currently liquidatable at the observed snapshot.

## 5. Exit-liquidity constraint

Public market trackers show the direct Ethereum sUSDS/USDT Curve pool `0x00836fe54625be242bcfa286207795405ca4fd10` with roughly **$1.1K** liquidity and low recent volume in the latest retrieved snapshots. That is nowhere near enough depth to unwind hundreds of thousands of dollars of seized sUSDS through that pair alone.

Other sUSDS pools exist, including DOLA/sUSDS and frxUSD/sUSDS, but those introduce additional conversion legs and their displayed depth is also materially below the aggregate hypothetical seized amount. A potential alternative is to redeem sUSDS through its ERC-4626 vault into USDS and then swap USDS to USDT through a deeper USDS/USDT venue. This report does **not** assume that route is available at par or that its quote is profitable: vault withdrawal capacity and a block-specific executable quote still need to be verified.

## 6. Verdict

**Current state:** no borrower in the 25-position snapshot is liquidatable.
**Sensitivity:** four positions would cross the modeled threshold after a 2% synthetic price decline; none cross after 0.5% or 1%.
**Profitability:** not established. The nominal incentive is only about 1.06%, while the direct sUSDS/USDT pool is extremely shallow relative to the potential seized amount. The redeem-to-USDS route needs a real onchain capacity check and exact quote before any net-profit claim is defensible.
**Exploitability:** still not demonstrated. The earlier stale-feed test only showed that a synthetic positive stale answer is consumed by the oracle view in a controlled fork. It does not show that an ordinary attacker can cause the production feed to move by 2%.

## Sources

- Morpho Blue liquidation mechanics and LIF: https://docs.morpho.org/learn/concepts/blue/liquidation/
- Morpho Blue liquidation implementation: https://github.com/morpho-org/morpho-blue/blob/main/src/Morpho.sol
- Morpho public borrower positions API: https://docs.morpho.org/api/blue/get-blue-market-borrow-positions/
- Morpho public API block and position documentation: https://docs.morpho.org/api/blue/user-market-position/
- Direct sUSDS/USDT Curve pool tracker: https://www.geckoterminal.com/eth/pools/0x00836fe54625be242bcfa286207795405ca4fd10
- Additional market/depth reference: https://www.coingecko.com/en/coins/susds
