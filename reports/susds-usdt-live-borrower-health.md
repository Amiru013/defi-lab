# Morpho Blue sUSDS/USDT — live borrower health screening

**Mode:** read-only, latest indexed positions + latest on-chain oracle price. No transactions or liquidations.

- Latest Ethereum block: `26729153`
- Morpho API indexed block(s): `26729153` to `26729153`
- Index lag: `0` blocks
- Oracle price (1e36 scale): `1121788388577291645636111`
- Borrowers with debt: **25**
- Positions verified directly against Morpho Blue at the same block: **25/25**
- Total debt: **25919084.981835 USDT**
- Total collateral: **25591838.232162744679541719 sUSDS**

## Health-factor distribution

| Metric | Count |
|---|---:|
| HF < 1.00 (currently below LLTV by this screen) | 0 |
| HF < 1.01 | 0 |
| HF < 1.02 | 3 |
| HF < 1.05 | 11 |
| HF < 1.10 | 17 |

## Counterfactual oracle-price sensitivity

| Synthetic price drop | Currently healthy positions that would move below HF 1 |
|---|---:|
| 0.5% | 0 |
| 1.0% | 0 |
| 2.0% | 4 |

## Highest-risk positions

| Borrower | Debt (USDT) | Collateral (sUSDS) | HF |
|---|---:|---:|---:|
| `0x86af1601fa794aafb3ff31ae9ca5d9696b24b030` | 500,649.8145 | 468,422.038116 | 1.012842 |
| `0x511b87e4dc0aed8428f558456c4b4a9a1ca6f25d` | 1,903.9645 | 1,784.433526 | 1.014565 |
| `0xc4a38a50e7319bc1d19a9180d1d3903c0f46dd00` | 18,636.3529 | 17,498.467629 | 1.016430 |
| `0xcab6b18d178502d6e18609a5f7228011cbf34f56` | 174,964.2214 | 164,871.985932 | 1.020084 |
| `0xb15a9112143f89cd97e3a80c7fd99e121a3812a8` | 547,096.3503 | 516,882.946346 | 1.022743 |
| `0x85d3ec5300d6c7d83ad014e2795074a533444e92` | 479,061.1741 | 453,698.747138 | 1.025215 |
| `0x794500ea2a613182de0d2d4af92c6ec0ecc6375f` | 79,687.3932 | 75,482.831383 | 1.025408 |
| `0x544b4b3328a94ffc8b1e5ca9ba4ec02df8b6ac66` | 122,956.4586 | 116,866.490557 | 1.028909 |
| `0x694ee447c69f6c85e28d61fb67bdb8c5be70d55e` | 102,882.8181 | 97,959.477520 | 1.030723 |
| `0x4aa63e8115c5b29a3e0e062a77c11592931453dc` | 1,459.1587 | 1,389.683636 | 1.030983 |
| `0xb177c560f8899dcbe62db7400588d6dff08c8077` | 149.5487 | 142.747169 | 1.033292 |
| `0x7e30efdca6938bde86739f1f198511ddb8f85881` | 0.0837 | 0.081326 | 1.051976 |
| `0xfb6cdeedd6a37d10c23b7a0a1758b9d363853fa8` | 1.7139 | 1.666940 | 1.052851 |
| `0x86d647d1eef62df0c6a99adec233540393e6d457` | 513,698.7775 | 499,626.195315 | 1.052870 |
| `0xb907d8ffd28be854a75580adebc2af4063d0dd92` | 21,207,313.9580 | 20,636,176.381023 | 1.053372 |
| `0x2156f29d64f81701b58877129006e8b1964149b6` | 8.3587 | 8.171829 | 1.058320 |
| `0x9af563105aabd0276782403036e76b6976f4132a` | 1,594,104.0293 | 1,578,274.205038 | 1.071776 |
| `0xe29300c00618dd16c9d332f899b71f4362be6b1d` | 31.1077 | 31.711660 | 1.103544 |
| `0x6b673fae290e3ab7ce114d040b51c88a17d054f3` | 70,116.4415 | 72,750.450113 | 1.123192 |
| `0x9668df5f81e1924b6996e558023b17ad54c11d20` | 502,205.5022 | 885,419.424516 | 1.908560 |

## Caveats

- Morpho's public borrow-position API is cursor-paginated and not snapshot-isolated. The block fields above expose its indexing point.
- API borrow amounts and the direct oracle read are not atomic; raw collateral and borrow-share fields are separately checked against Morpho Blue at the exact latest block. Debt assets are still the indexed API amount.
- This screening calculation uses the market's LLTV and Morpho oracle's 1e36 price scale. It does not submit liquidation calls or prove a feed can be manipulated.
- Positions with HF below 1 are candidates for immediate on-chain re-check, not an instruction to liquidate.

RPC used: `https://ethereum-rpc.publicnode.com`
