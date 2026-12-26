# Morpho PT-USDai atomic liquidation fork results

**Verdict: NOT PROFITABLE AFTER GAS**

- GitHub Actions run: https://github.com/Amiru013/defi-lab/actions/runs/51943649226
- Fork: Arbitrum One, L2 block `536793155`
- Test contract: `test/MorphoPTLiquidationFork.t.sol`
- Execution mode: local fork only; no private key, signature, or broadcast.

## Candidate

- Morpho Blue: `0x6c247b1F6182318877311737BaC0844bAa518F5e`
- Market ID: `0x090ff0cd57a258b342c870691a180bb79691e97b31ddda2b7cdd4b5a362c3cca`
- Borrower: `0x47a4a2A1382CfA2C45749372bc3C1F2FA870398A`
- Loan token: USDt0, `0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9`
- Collateral: PT-USDai-19FEB2026, `0x5B2C615E22272234AACF187632a0531cA1243279`

## Atomic execution trace

The zero-seed test completed the entire sequence in one EVM transaction on the fork:

1. Morpho flash-loaned **0.309267 USDt0**.
2. Morpho liquidated the position and transferred **0.214740051819812413 PT-USDai** to the executor.
3. PT was transferred to its YT contract; `redeemPY` returned SY.
4. SY redemption returned **0.214740051819812413 USDai**.
5. Curve USDai/USDC returned **0.214731 USDC**.
6. Uniswap V3 USDC/USDt0 returned **0.214824 USDt0**.
7. Morpho liquidation repayment: **0.209267 USDt0**.
8. Morpho flash-loan principal repayment: **0.309267 USDt0**.
9. Executor final balance: **0.005557 USDt0**.

The atomic test passed with no pre-funded loan-token balance. The seeded test independently measured the same route proceeds.

## Profitability

| Metric | Result |
|---|---:|
| Swap proceeds | 0.214824 USDt0 |
| Liquidation repayment | 0.209267 USDt0 |
| Gross surplus before gas | **+0.005557 USDt0** |
| Measured atomic execution gas | 937,856 gas |
| Fork block base fee used | 20,000,000 wei (0.02 gwei) |
| Chainlink ETH/USD at fork block | $1,558.38041955 |
| Estimated L2 execution gas cost | **$0.029230** |
| Estimated result after L2 gas | **-$0.023673** |

The gas estimate excludes Arbitrum L1 data fees and any additional priority fee. It is therefore not an optimistic net-profit claim. USDt0 is treated as $1 for this screening calculation.

## Protocol-side bad debt

The Morpho `Liquidate` event recorded:

- `badDebtAssets`: **589,972 raw = 0.589972 USDt0**
- `badDebtShares`: **127,818,528,992**

This is the residual debt written off when the borrower's collateral was fully seized. It is a property of the already-underwater position, not a loss created by the liquidation executor.

## Conclusion

The full zero-capital flash-loan route is technically executable on this historical fork, including expired-PT redemption and both swaps. It is **not economically viable at this size**: the gross surplus is about 0.56 cents, while measured L2 gas alone is about 2.92 cents. L1 data fees would worsen the result.

Do not promote this candidate to live execution. A larger liquidation or a materially cheaper route would need a fresh candidate scan, refreshed quotes, and a new pinned-block simulation. This result is specific to the tested block and route; it is not a claim about every Morpho market.
