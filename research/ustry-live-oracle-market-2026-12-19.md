# USTRY live oracle and market forensics

**Snapshot window:** 2026-12-19 07:00–07:05 UTC  
**Network:** Stellar Mainnet  
**Mode:** read-only Horizon, public index API, and contract-WASM metadata. No transaction was signed or submitted.

## Executive conclusion

The historical USTRY/USDC manipulation is still visible in the live order book: one of the attacker's abnormal offers remains open, with 1.1684309 USTRY offered at 106.7372828 USDC per USTRY. Its single recorded fill maps to BlockSec's second price-manipulation transaction. This is a confirmed residual market artifact, not proof that the current lending pool can still be exploited.

Current risk is materially different from the February incident:
- The affected YieldBlox pool is now `on_ice`; its current USTRY collateral factor is zero.
- The newer YieldBlox pool found by the activity index does not list USTRY among its reserves.
- The other two observed USTRY collateral-enabled reserves are in `admin_frozen` pools; one of their oracle instances is archived.
- The USTRY/USDC order book has a narrow displayed spread and substantial displayed depth, but that depth is highly concentrated in one market maker. Actual executed turnover in the recent sample is tiny.

**Classification:** historical oracle exploit confirmed; residual attacker offer confirmed; current active USTRY-collateral exploitability not established. Market concentration and frozen-pool oracle liveness remain economic risks.

## 1. Confirmed residual attacker offer

The current Horizon `/offers` response contains:

| Field | Current value |
|---|---|
| Offer ID | `1824788980` |
| Seller | `GCNF5GNRIT6VWYZ7LXUZ33Q3SR2NUGO32F5X65VVKAEWWIQCKGYN75HB` |
| Price | 106.7372828 USDC / USTRY |
| Remaining amount | 1.1684309 USTRY |
| Last modified | 2026-02-22 00:10:21 UTC |

BlockSec lists GCNF5 as an attacker account in the YieldBlox incident. Horizon's offer-trade endpoint returns one fill for this offer, at the same timestamp:
- 0.0501003 USTRY for 5.3475699 USDC;
- realized price 106.7372828 USDC/USTRY;
- operation ID `263454423513071617`;
- transaction hash `60fe039e96e88402d175c8de68e80651874ab125880dd384a1636914ba95bef1`.

That hash is BlockSec's Tx 2. The operation is a `manage_buy_offer` from the counterparty account GDHRCQ, which BlockSec also lists among the attacker accounts. The residual offer amount plus the historical fill equals the original 1.2185312 USTRY offer size.

The offer is a resting order, not an executed trade today. Reflector's market-price calculation is based on trade observations, so the unfilled residual does not itself set the current oracle price. If executed, however, it would create another extreme trade observation in a market with low recent turnover. The order should be treated as a persistent incident artifact and monitored, not as a current confirmed exploit.

Sources:
- BlockSec incident analysis: https://blocksec.com/blog/yieldblox-dao-incident-on-stellar-oracle-misconfiguration-enabled-a-10m-drain
- Current offer: https://horizon.stellar.org/offers/1824788980
- Offer fills: https://horizon.stellar.org/offers/1824788980/trades
- Matched transaction: https://horizon.stellar.org/transactions/60fe039e96e88402d175c8de68e80651874ab125880dd384a1636914ba95bef1

## 2. USTRY/USDC current market structure

Snapshot at 2026-12-19 07:04:48 UTC:

- Best bid: 1.0837841 USDC.
- Best ask: 1.0843259 USDC.
- Displayed spread: about 5.0 basis points.
- Displayed order book: 18 bid levels and 12 ask levels.
- Displayed depth: approximately 263,877.95 USTRY on bids and 254,532.82 USTRY on asks.
- The ask side consists of 14 offers from 8 sellers. One seller, `GABFRFPYM2BXM4OM2ZA4YDBWY4CMPVESHQMKXSM47MWWJD4TW2KQDWWN`, supplies 253,591.96 USTRY, about 99.63% of displayed ask depth.
- The same account represents approximately 243,547.47 USTRY-equivalent of the displayed bid depth, around 92.3% of the 18-level book.

The displayed book is therefore not broadly distributed liquidity. It is overwhelmingly dependent on one market maker on both sides. A narrow spread and large quoted depth should not be mistaken for resilient, diversified liquidity.

Recent execution sample:
- 50 latest USTRY/USDC trades covered roughly 29 minutes and totaled about 0.2198 USTRY / 0.2382 USDC.
- 37 of the 50 records were associated with one base account.
- In the latest five-minute slice, 8 trades totaled 0.0560301 USTRY / 0.0607243 USDC across 3 base accounts.
- No trade in the 50-record sample was above 2 USDC/USTRY. The 106.7372828 order is a resting offer, not a recent fill.

**Interpretation:** recent trade turnover is extremely small relative to displayed offers, and the visible depth is concentrated. This recreates a market-structure dependency relevant to the historical incident, but does not prove that the current book can be moved profitably. The large displayed quotes could be withdrawn; they are not committed liquidity.

## 3. USTRY/XLM is a separate, thinner market

The current USTRY/XLM book has a displayed spread of about 31.1%, with 12.6695 USTRY on the ask side and 1,198.9006 USTRY on the bid side. The recent 50-trade sample is classified as `liquidity_pool` trades, not order-book trades, and 46 of 50 records are associated with one base account.

This is a secondary market observation. BlockSec identifies USTRY/USDC on SDEX as the historical manipulation market. Do not treat USTRY/XLM pool trades as the proven input to the affected oracle.

## 4. Current USTRY oracle observation

The public Stellar Index `/v1/oracle/latest` endpoint returned:
- source: `reflector-dex`;
- oracle contract: `CALI2BYU2JE6WVRUFYTS6MSBNEHGJ35P4AVCZYF3B6QOE3QKOB2PLE6M`;
- asset: USTRY SAC `CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR`;
- quote: USDC SAC `CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75`;
- price: 1.08170642401638 USDC/USTRY;
- update time: 2026-12-19 07:00:00 UTC;
- API flags: `stale=false`, `reduced_redundancy=false`, `triangulated=false`, `divergence_warning=false`.

A separate `fiat:USD` USTRY quote in the response is dated 2026-09-29 and is stale; it must not be used as the current USD quote. The current pool-side adapter address and the underlying Reflector feed are separate contracts: the affected pool points to adapter `CD74...`, while the latest indexed USTRY Reflector DEX observation is published by `CALI2...`. The adapter's on-chain `oracles` and `asset_configs` storage has not yet been decoded, so the exact configured dependency list remains unverified.

## 5. Current lending exposure to USTRY

The public Blend API activity directory listed 17 pools and 56 reserves. The collector queried 21 pools total after adding known historical seeds. This is not a complete factory census.

Only three observed pools contained a USTRY reserve:

| Pool | Status | TVL | Borrowed | USTRY collateral factor | Oracle TTL |
|---|---|---:|---:|---:|---|
| YieldBlox incident pool `CCCC...` | `on_ice` | $115,655.80 | $35,138.38 | 0 | live |
| Etherfuse `CDMAV...` | `admin_frozen` | $6,457.46 | $1,226.59 | 0.9 | archived |
| Orbit `CAE7...` | `admin_frozen` | $28.03 | $0 | 0.9 | live; reserve archived |

The incident pool's current USTRY reserve has collateral factor 0 and liability factor 0.9 (7 config decimals). That means USTRY is not currently eligible as collateral in that pool, although the pool remains on_ice and still has outstanding debt.

Etherfuse's frozen pool still has an enabled USTRY reserve with collateral and liability factors of 0.9, but its configured oracle contract `CAVRP...` is archived. This is a potential liveness/liquidation problem for existing positions, not proof of a manipulable active market. Orbit's USTRY reserve is itself archived and the pool is admin_frozen with negligible value.

The newer YieldBlox pool `CBP7...` does not contain USTRY; its observed reserves are USDC, EURC, XLM, and AQUA. No `admin_active` USTRY-collateral pool was found in the 21 observed records. Because the pool inventory is incomplete, this is not a global absence claim.

## 6. Pool oracle WASM and TTL status

The public contract-WASM API returned 17 unique oracle contracts across the 21 queried pools:
- 7 had live contract-instance TTL;
- 10 were archived at the snapshot ledger watermark.

Key contracts:
| Role | Address | WASM hash | TTL | Versions |
|---|---|---|---|---:|
| Reflector DEX feed | `CALI2...` | `25fc3060...1a81439` | live | 5 |
| Incident YieldBlox pool adapter | `CD74...` | `8cf43882...501cf76` | live | 1 |
| V2.1 Fixed pool adapter | `CCVTV...` | `41df0489...42680bfd` | live | 1 |
| Etherfuse USTRY pool adapter | `CAVRP...` | `65300c00...966ff2` | archived | 1 |
| Orbit USTRY pool adapter | `CAD2...` | `a71a844e...7ae48cab` | live | 2 |

The pool adapters expose methods such as `oracles`, `asset_configs`, and `max_age`; the Reflector contract exposes `lastprice`, `prices`, `resolution`, and history-management methods. WASM exports and hashes are verified, but the per-asset adapter storage has not yet been read. The separate Soroban configuration probe is being adapted to the current RPC/XDR version; no configuration values are claimed from that probe.

## 7. Blend-wide aggregate snapshot

At 2026-12-19 07:04:53 UTC, Stellar Index reported for Blend:
- 17 activity-indexed pools;
- 56 reserves;
- supplied value: $110,684,659.83;
- borrowed value: $12,039,734.58;
- available value: $98,644,925.25;
- `lower_bound=true`;
- backstop USD value unavailable.

The API excluded 30 rows from its aggregate: 15 withheld, 9 unsupported Blend V1, 3 stale prices, 2 without USD values, and 1 unavailable backstop balance. These figures are therefore lower bounds, not a complete accounting of exposure.

## 8. Verdict and next checks

1. **Confirmed:** a residual USTRY/USDC offer from a BlockSec-listed attacker remains open and its historical fill matches BlockSec Tx 2.
2. **Confirmed:** the current USTRY/USDC book is highly concentrated in one market maker, despite apparently deep quoted liquidity.
3. **Confirmed:** the affected YieldBlox pool is on_ice and its current USTRY collateral factor is zero.
4. **Confirmed:** two other USTRY collateral-enabled reserves are in admin_frozen pools; one uses an archived oracle instance.
5. **Not confirmed:** a currently active USTRY-collateral lending pool or a profitable present-day oracle manipulation.
6. **Pending:** read the actual `oracles`, `asset_configs`, and `max_age` storage from the relevant pool adapters through a compatible Soroban RPC simulation, then compare the configured feed and freshness/deviation rules with the current Reflector DEX feed.

## Sources and reproducibility

- BlockSec incident: https://blocksec.com/blog/yieldblox-dao-incident-on-stellar-oracle-misconfiguration-enabled-a-10m-drain
- Horizon USTRY/USDC order book: https://horizon.stellar.org/order_book?selling_asset_type=credit_alphanum12&selling_asset_code=USTRY&selling_asset_issuer=GCRYUGD5NVARGXT56XEZI5CIFCQETYHAPQQTHO2O3IQZTHDH4LATMYWC&buying_asset_type=credit_alphanum4&buying_asset_code=USDC&buying_asset_issuer=GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN
- Residual attacker offer: https://horizon.stellar.org/offers/1824788980
- Offer trade history: https://horizon.stellar.org/offers/1824788980/trades
- Matched BlockSec Tx 2: https://horizon.stellar.org/transactions/60fe039e96e88402d175c8de68e80651874ab125880dd384a1636914ba95bef1
- Current indexed USTRY oracle observation: https://api.stellarindex.io/v1/oracle/latest?asset=CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR
- Blend pool list semantics and reserve API: https://github.com/Stellar-Index/StellarIndex/blob/main/internal/api/v1/lending.go
- Oracle latest API implementation: https://github.com/Stellar-Index/StellarIndex/blob/main/internal/api/v1/oracle.go
- Oracle WASM metadata: https://github.com/Stellar-Index/StellarIndex/blob/main/internal/api/v1/explorer/wasm_view.go
- Current GitHub Actions snapshot: https://github.com/Amiru013/defi-lab/actions

All current artifacts are stored in the repository's GitHub Actions artifacts (30-day retention) and the reproducible collectors are in `scripts/`.
