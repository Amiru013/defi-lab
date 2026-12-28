# sUSDS -> USDS -> USDT exit-path probe

- Ethereum block: **26729184**
- RPC: `https://ethereum-rpc.publicnode.com`
- Vault asset(): **0xdc035d45d973e3ec169d2276ddab16f1e407384f** (verified)
- sUSDS totalAssets: **3372127602.343789172552010467 USDS**
- sUSDS totalSupply: **3007210712.928175813305891623 sUSDS**
- USDS held directly by vault: **3372127315.206483622810111664**
- convertToAssets(1 sUSDS): **1.121347296299130013 USDS**

## Redemption previews

| sUSDS input | previewRedeem output (USDS) |
|---:|---:|
| 10000 | 11213.472962991300138103 |
| 100000 | 112134.729629913001381035 |
| 639960 | 717617.415739591243638073 |

## Indicative USDS -> USDT quotes

| sUSDS input | USDS input | USDT output | Effective rate | Gas USD | Status |
|---:|---:|---:|---:|---:|---|
| 10000 | 11213.472962991300138103 | N/A | N/A | N/A | HTTP Error 400: Bad Request |
| 100000 | 112134.729629913001381035 | N/A | N/A | N/A | HTTP Error 400: Bad Request |
| 639960 | 717617.415739591243638073 | N/A | N/A | N/A | HTTP Error 400: Bad Request |

## Limitations

- All chain reads are eth_call at one pinned latest block; no transaction was sent.
- previewRedeem is a contract preview, not proof that the entire amount can be paid at once under all external conditions.
- ParaSwap price routes are indicative and can change before inclusion; gas, MEV, route availability and actual execution are not guaranteed.
- This probe does not test Morpho liquidation, flash-loan funding, or execute a swap.
