# USTRY live oracle and market forensics

**Snapshot window:** Horizon 07:20:16 UTC; Blend 07:19:58 UTC; Soroban 07:32:31 UTC  
**Network:** Stellar Mainnet  
**Mode:** read-only Horizon, public index API, and contract-WASM metadata. No transaction was signed or submitted.

## Executive conclusion

The historical USTRY/USDC manipulation is still visible in the live order book: one of the attacker's abnormal offers remains open, with 1.1684309 USTRY offered at 106.7372828 USDC per USTRY. Its single recorded fill maps to BlockSec's second price-manipulation transaction. This is a confirmed residual market artifact, not proof that the current lending pool can still be exploited.

Current risk is materially different from the February incident:
- The affected YieldBlox pool is now `on_ice`; its current USTRY collateral factor is zero.
- The newer YieldBlox pool found by the activity index does not list USTRY among its reserves.
- The other two observed USTRY collateral-enabled reserves are in `admin_frozen` pools. The Etherfuse adapter is directly readable and routes USTRY to a non-DEX source; the Orbit pool's USTRY reserve is archived and its top suppliers have no liabilities.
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

Snapshot at 2026-12-19 07:54:04 UTC:

- Best bid: 1.0837841 USDC.
- Best ask: 1.0843259 USDC.
- Displayed spread: about 5.0 basis points.
- Displayed order book: 18 bid levels and 12 ask levels.
- Displayed depth within 10 bps of mid: approximately 59,024.08 USTRY on bids and 56,491.22 USTRY on asks.
- Within 10 bps of mid, one seller `GABFRFPYM2BXM4OM2ZA4YDBWY4CMPVESHQMKXSM47MWWJD4TW2KQDWWN` supplies effectively 100% of ask depth and 99.999% of bid depth.

The displayed book is therefore not broadly distributed liquidity. It is overwhelmingly dependent on one market maker on both sides. A narrow spread and large quoted depth should not be mistaken for resilient, diversified liquidity.

Recent execution sample:
- In the latest five-minute slice, 17 trades totaled 0.2679363 USTRY / 0.2905100 USDC across 6 participant accounts.
- The largest trade was 0.0859789 USTRY, about 32.1% of five-minute volume.
- Executed prices remained between 1.08378398625 and 1.0843260 USDC/USTRY. No recent trade was above 2 USDC/USTRY. The 106.7372828 order is still a resting offer, not a recent fill.

**Interpretation:** executed turnover is higher than in the earlier sample and more distributed, but the quoted book remains highly concentrated. Large displayed quotes can be withdrawn; they are not committed liquidity.

## 3. USTRY/XLM is a separate, thinner market

The USTRY/XLM order book is extremely thin: displayed spread is about 31.1%, with 12.6695 USTRY on the ask side and 1,198.9006 USTRY on the bid side, and no meaningful depth within 5%. The recent five-minute sample contains 20 liquidity-pool trades totaling 0.0505382 USTRY / 0.448972 XLM. All 20 records have the same base account and the same liquidity-pool counterparty.

Horizon identifies the LP as `54111f0a14be039184cb23f5d01c1409d3ca5b1044604a2f24647c5be193c261`. At 07:55:57 UTC it held 98.2836499 USTRY and 875.3294651 XLM, total shares 250.4802976, 30-bp fee, and only 5 trustlines. Using the CALI2 XLM/USD observation at 07:55, the pool spot implies about 1.08260887 USDC/USTRY, within 0.083% of CALI2's 1.08171341 USTRY price. This close alignment is strong evidence that the LP price is a material reference, but it does not prove the exact feed weighting or venue selection.

A constant-product calculation on those reserves estimates that a 10% spot-price move requires roughly $5.19 of input notional, 25% about $12.56, 50% about $23.91, and 100% about $44.07, before the 30-bp fee and ignoring arbitrage and other markets. These are **spot-impact estimates**, not confirmed oracle-manipulation costs. The full calculations are in `data/ustry_lp_spot_impact_estimates_2026-12-19.csv`.

This is a high-risk market/oracle surface if the upstream Reflector DEX methodology includes this LP's trades. BlockSec identifies USTRY/USDC SDEX as the historical manipulation market; the LP observation is an additional current source candidate, not proof that this exact LP was used in the historical incident.

## 4. Current USTRY oracle observation

The public Stellar Index `/v1/oracle/latest` endpoint returned an indexed observation at 07:00 UTC in the earlier snapshot; direct Soroban reads now show the 07:55 on-chain value:
- source: `reflector-dex`;
- oracle contract: `CALI2BYU2JE6WVRUFYTS6MSBNEHGJ35P4AVCZYF3B6QOE3QKOB2PLE6M`;
- asset: USTRY SAC `CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR`;
- quote: USDC SAC `CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75`;
- price: 1.08170642401638 USDC/USTRY;
- update time: 2026-12-19 07:00:00 UTC;
- API flags: `stale=false`, `reduced_redundancy=false`, `triangulated=false`, `divergence_warning=false`.

A separate `fiat:USD` USTRY quote in the response is dated 2026-09-29 and is stale; it must not be used as the current USD quote. The current pool-side adapter address and the underlying Reflector feed are separate contracts: the affected pool points to adapter `CD74...`, while the feed is published by `CALI2...`. Direct Soroban storage reads confirm that `CD74...` has exactly one source, `CALI2...`, with `max_age=900` seconds and USTRY `max_dev=10`.

## 5. Current lending exposure to USTRY

The public Blend API activity directory listed 17 pools and 56 reserves. The collector queried 21 pools total after adding known historical seeds. This is not a complete factory census.

Only three observed pools contained a USTRY reserve:

| Pool | Status | TVL | Borrowed | USTRY collateral factor | Oracle TTL |
|---|---|---:|---:|---:|---|
| YieldBlox incident pool `CCCC...` | `on_ice` | $117,678.67 | $35,170.00 | 0 | live |
| Etherfuse `CDMAV...` | `admin_frozen` | $13,023.15 | $1,228.83 | 0.9 | CAVRP directly readable; earlier API label archived |
| Orbit `CAE7...` | `admin_frozen` | $65.55 | $0 | 0.9 | live; reserve archived |

The incident pool's current USTRY reserve has collateral factor 0 and liability factor 0.9 (7 config decimals). That means USTRY is not currently eligible as collateral in that pool, although the pool remains on_ice and still has outstanding debt.

Etherfuse's `CDMAV...` pool is `admin_frozen`, but existing positions remain. Its USTRY reserve has collateral and liability factors of 0.9. Direct Soroban `getLedgerEntries` at ledger 66,075,168 returned the `CAVRP...` adapter instance, contradicting the earlier Stellar Index archived label. The adapter routes USTRY to Etherfuse source `CBWUSO...`, with MaxAge=600 seconds and USTRY max_dev=5%; XLM/USDC Other variants route to `CAFJZQ...`. This is not a DEX-derived USTRY collateral path. Orbit's USTRY reserve is itself archived and the pool is admin_frozen with negligible value.

The newer YieldBlox pool `CBP7...` does not contain USTRY; its observed reserves are USDC, EURC, XLM, and AQUA. Its latest snapshot shows about $668.38 TVL and $58.76 borrowed. No `admin_active` USTRY-collateral pool was found in the 21 observed records. Because the pool inventory is incomplete, this is not a global absence claim.

## 6. On-chain oracle adapter configuration and code semantics

The Soroban probe used unsigned contract-call envelopes and the raw `simulateTransaction` RPC method only. No transaction was signed, restored, or submitted. The following values were read from live contract storage:

### Affected YieldBlox adapter `CD74...`

- Its `oracles` list contains exactly one source: Reflector DEX `CALI2...`, cached resolution 300 seconds and 14 decimals.
- Its base asset is the USDC SAC `CCW67...`; adapter output decimals are 7.
- `max_age = 900` seconds.
- USTRY's `asset_configs` entry has `oracle_index = 0` and `max_dev = 10`.
- Other assets in the same adapter include XLM and USDC; XLM is configured with `max_dev = 0`, which disables the deviation check in the YieldBlox fork's implementation.

### What `max_dev` actually does in the deployed YieldBlox fork

The deployed WASM hash `8cf43882...501cf76` is mapped by the StellarIndex source-level WASM analysis to the YieldBlox fork v2.0.0 of `yieldblox/oracle-aggregator`. The source implementation in `src/price_data.rs` is explicit:

1. When `0 < max_dev < 100`, it requests `prices(asset, 4)`.
2. It uses only the newest two returned records, `p0` and `p1`.
3. It accepts and returns `p0` only if `abs(p0 - p1) < p1 * max_dev / 100`.
4. It does **not** average the four records. The remaining two are not used in the deviation calculation.
5. When `max_dev = 0` or `max_dev >= 100`, the deviation check is bypassed; it reads the feed's latest timestamp and price.
6. The selected record must still be no older than `max_age`.

So USTRY's 10% setting is a comparison between the two latest available feed records, not a TWAP or median. Two consecutive manipulated records with similar values can pass the check. This directly explains the historical incident mechanism described by Blockaid and BlockSec. The current pool state (`on_ice`, USTRY collateral factor 0) is the mitigating change; the adapter configuration itself remains single-source and is not a robust multi-round average.

Source code:
- YieldBlox fork: https://github.com/yieldblox/oracle-aggregator/blob/main/src/price_data.rs
- YieldBlox fork contract: https://github.com/yieldblox/oracle-aggregator/blob/main/src/contract.rs
- Upstream Blend aggregator: https://github.com/blend-capital/oracle-aggregator/blob/main/src/price_data.rs
- StellarIndex WASM-to-source mapping and algorithm comparison: https://github.com/Stellar-Index/StellarIndex/blob/main/docs/operations/wasm-audits/oracle-aggregator.md

### Blend V2.1 Fixed adapter `CCVTV...`

- Exactly one configured source: `CAFJZQ...` (Reflector external CEX/DEX), cached resolution 300 seconds and 14 decimals.
- Base asset: USD; output decimals: 7.
- `max_age = 900` seconds.
- XLM uses `max_dev = 60`; USDC and EURC use `max_dev = 20`.
- The source contract is indexed as Reflector CEX, not the Reflector DEX contract used by the historical USTRY pool.
- The Fixed V2.1 pool has no USTRY reserve.

The upstream Blend v2.0.0 aggregator also returns the latest accepted price rather than averaging a time window. Its source implementation has a different missing-round fallback from the YieldBlox fork, so the two adapters must not be treated as byte-identical or behavior-identical.

### Etherfuse USTRY adapter `CAVRP...`

The latest direct Soroban read at ledger 66,075,168 returned the CAVRP contract instance and its stored configuration. This conflicts with an earlier Stellar Index snapshot (watermark 66,074,685) that labelled it archived since ledger 64,970,335. The newer direct read is evidence that the instance is currently present; no restore transaction was attempted. The adapter WASM source metadata is still missing, so its internal combination semantics remain unverified.

- The live instance storage lists two sources: `CBWUSO...` (Etherfuse Oracle) at index 0 and `CAFJZQ...` (Reflector external feed) at index 1; both cached at 300 seconds and 14 decimals. USTRY is explicitly routed to index 0; XLM and USDC Other variants route to index 1.
- Base asset: USD; output decimals: 14.
- `MaxAge = 600` seconds.
- USTRY used source index 0 with `max_dev = 5`.
- XLM used source index 1 with `max_dev = 10`.
- USDC used source index 1 with `max_dev = 5`.

The exact implementation semantics of this distinct WASM hash have not yet been source-matched. The contract-verification registry reports that build verification failed because its WASM metadata lacks `source_repo` and `source_rev`; do not assume its `max_dev` check is identical to the YieldBlox fork merely because the storage field has the same name. The adapter is directly readable now; it should not be labelled archived based only on the older index snapshot. Registry record: https://github.com/stellar-experimental/contract-verifications/blob/main/verifications-failed/65300c006c7b0151043be891f1f99872a25b20529d929db38fdfed96af966ff2.json

### Newer YieldBlox oracle `CBWL56...`

This is a distinct custom oracle build, not the standard Blend aggregator:
- Base asset: USDC SAC; decimals: 14.
- Its asset list includes USTRY, XLM, EURC, USDC, and AQUA SAC contract IDs, but the newer YieldBlox pool currently does not use USTRY as a reserve.
- Its WAT contract specification contains `CircuitBreakerStatus`, `CircuitBreakerTimeout`, and `Blocked` storage keys, plus `block`/`unblock` admin methods.
- The contract instance storage was read directly with `getLedgerEntries`. It confirms:
  - `DEFOrcl = CALI2...` (Reflector DEX feed) for the default/non-USDC price path.
  - `USDCOrcl = CAFJZQ...` (Reflector external CEX/DEX feed) for the USDC path.
  - `Base = CCW67...` (USDC SAC), `Decimals = 14`, and `IsInit = true`.
- One persistent `Blocked(USDC_SAC)` key was found and is `false`. No `AssetConfig`, `CircuitBreakerStatus`, `CircuitBreakerTimeout`, or additional `Blocked` entries were found for the tested XLM, EURC, USTRY, and AQUA keys in either persistent or temporary storage. Absence of a key is not proof of an unblocked state if the contract uses a default or another key encoding.
- `lastprice(USTRY)` returns the same price as CALI2 at the same timestamp.
- `lastprice` returns `None` for the tested XLM and EURC keys; USDC is the base asset and also returns `None`. This remains a liveness/configuration candidate until direct CALI2 prices for XLM/EURC and the latest expanded probe are compared.
- The exported `price`, `prices`, and `resolution` methods return `NotImplemented` (contract error 100) in simulation. Therefore this oracle exposes only `lastprice` as a working price view; its historical price and resolution views cannot be used for a TWAP reconstruction.
- Its `initialize` interface accepts an admin, USDC token, USDC oracle, and default oracle, consistent with the instance-storage values above.

This is a dual-source circuit-breaker-style architecture, but the exact breaker threshold and transition logic have not been source-matched. The contract instance is live; do not infer that XLM/EURC are blocked solely from `lastprice=None`.

### Reflector DEX feed `CALI2...`

- Base asset: USDC SAC.
- Decimals: 14.
- Resolution: 300 seconds.
- Last feed timestamp read from contract: 2026-12-19 07:55:00 UTC.
- History retention: 86,400 seconds (24 hours).
- Contract version: 7.

The direct CALI2 `lastprice(USTRY)` at 07:55 returned 1.08171341183701 USDC/USTRY. Its on-chain storage reports resolution=300 seconds and period=86,400 seconds. The Reflector contract stores submitted feed values; its `lastprice` method reads the latest retained record, while the DEX aggregation is upstream/off-chain.

### Direct price-view cross-check (Soroban simulation at 07:20:22 UTC)

The read-only `lastprice` calls returned the following values:

| Contract / adapter | Asset | Price | Feed timestamp | Interpretation |
|---|---|---:|---|---|
| Reflector DEX `CALI2...` | USTRY / USDC | 1.08170996980898 | 07:30 | Live source feed |
| YieldBlox incident adapter `CD74...` | USTRY / USDC | 1.0817099 | 07:30 | Matches CALI2, rounded to 7 decimals |
| Etherfuse source `CBWUSO...` | USTRY / USD | 1.08406424281411 | 08:00 | Live source feed; FX oracle CBKGPW |
| Etherfuse adapter `CAVRP...` | USTRY / USD | 1.08406387166584 | 07:55 | Direct instance read; USTRY routes to CBWUSO |
| Blend V2.1 Fixed adapter `CCVTV...` | XLM / USD | 0.1212014 | 07:30 | Live adapter |
| Blend V2.1 Fixed adapter `CCVTV...` | USDC / USD | 1.0006180 | 07:30 | Live adapter |
| Blend V2.1 Fixed adapter `CCVTV...` | EURC / USD | 1.0675285 | 07:30 | Live adapter |
| Orbit adapter `CAD2...` | USTRY | 1.08171341183701 | 07:55 | Live adapter; pool admin_frozen and USTRY reserve archived |
| ReflectorFusion adapter `CCG7...` | USTRY / USDC | 1.08171341183701 | 07:55 | Archived adapter; treat as last-known read only |
| New YieldBlox oracle `CBWL56...` | USTRY / USDC | 1.08171341183701 | 07:55 | Live custom oracle; this pool has no USTRY reserve |

The five latest on-chain Reflector DEX USTRY records around the latest snapshot were updated at five-minute intervals. The newest direct value at 07:55 was 1.08171341183701; the adjacent records are nearly identical and remain far below the incident adapter's 10% deviation threshold. This confirms a calm current feed, not a robust manipulation defense. This confirms that the current feed is calm; it does not validate the threshold as a manipulation defense.

At the 07:54:04 market snapshot, the USTRY/USDC mid-quote was about 1.084055. CALI2 at 07:55 returned 1.08171341 USDC, about 0.216% below that mid. The Etherfuse source CBWUSO at 08:00 returned 1.08406424 USD, closely aligned with the USTRY/USDC mid. The USTRY/XLM LP spot, converted with the 07:55 CALI2 XLM price, implied 1.08260887 USDC, about 0.083% above the CALI2 USTRY feed. The Etherfuse pool adapter `CAVRP...` is directly readable at the newer ledger snapshot; the earlier API archived label is stale or inconsistent.

The Reflector Indexer's `/v1/oracle/latest` response still showed the 07:00 observation while the contract's own `last_timestamp` was 07:30. In this snapshot the indexer lagged the contract by 30 minutes despite its `stale=false` flag. Use direct contract reads for the freshest observation and treat the indexer's quality flag as relative to its indexed data, not proof it is the newest on-chain round.

The newer custom oracle `CBWL56...` returned `None` for XLM and EURC even though its `assets()` list contains the exact reserve SAC keys and its default source `CALI2...` returns fresh prices for both at 07:55. The same custom oracle returns USTRY and the correctly keyed AQUA price, both matching CALI2. USDC is the base asset and `None` is expected. Its instance storage identifies `CALI2...` as `DEFOrcl` and `CAFJZQ...` as `USDCOrcl`; only a `Blocked(USDC_SAC)=false` entry was found, with no per-asset breaker entries for the tested XLM/EURC keys. Its `price`, `prices`, and `resolution` exports return `NotImplemented` (contract error 100), so historical price views are unavailable. This is a **confirmed price-availability mismatch / potential liveness issue**, not a confirmed exploit. The newer pool has XLM and EURC reserves with nonzero debt (about $0.62 and $0.36 respectively) and collateral/liability factors of 0.75/0.75 and 0.90/0.90; the indexer still reports prices, which may be cached. The deployed pool WASM exactly matches Blend V1.0.0, whose `load_price` unwraps `lastprice`; direct `get_positions` reads confirm 9 user accounts with XLM/EURC liabilities. This makes the health-check/liquidation liveness risk high-confidence, although no failing state-changing call was submitted. The new YieldBlox pool has only about $668 TVL and $59 debt in this snapshot and does not list USTRY as a reserve.

### Oracle WASM and TTL inventory

The public contract-WASM API returned 17 unique oracle contracts across the 21 queried pools: 7 were marked live and 10 archived at the earlier API snapshot. The Soroban simulation successfully read the `CAVRP` instance despite that earlier archived label, so the TTL column must be treated as an API snapshot, not a final current-state verdict.

Key WASM hashes:
| Role | Address | WASM hash | API TTL label | Versions |
|---|---|---|---|---:|
| Reflector DEX feed | `CALI2...` | `25fc3060...1a81439` | live | 5 |
| Incident YieldBlox adapter | `CD74...` | `8cf43882...501cf76` | live | 1 |
| V2.1 Fixed adapter | `CCVTV...` | `41df0489...42680bfd` | live | 1 |
| Etherfuse adapter | `CAVRP...` | `65300c00...966ff2` | direct instance read at ledger 66,075,168; earlier API label archived | 1 |
| Orbit adapter | `CAD2...` | `a71a844e...7ae48cab` | live | 2 |

## 7. Blend-wide aggregate snapshot

At 2026-12-19 07:19:58 UTC, Stellar Index reported for Blend:
- 17 activity-indexed pools;
- 56 reserves;
- supplied value: $110,867,592.79;
- borrowed value: $12,044,724.07;
- available value: $98,822,868.72;
- `lower_bound=true`;
- backstop USD value unavailable.

The API excluded 27 rows from its aggregate: 15 withheld, 9 unsupported Blend V1, 2 without USD values, and 1 unavailable backstop balance. These figures are therefore lower bounds, not a complete accounting of exposure.

## 8. Verdict and next checks

1. **Confirmed:** a residual USTRY/USDC offer from a BlockSec-listed attacker remains open and its historical fill matches BlockSec Tx 2.
2. **Confirmed:** the current USTRY/USDC book is highly concentrated in one market maker, despite apparently deep quoted liquidity.
3. **Confirmed:** the affected YieldBlox pool is on_ice and its current USTRY collateral factor is zero.
4. **Confirmed:** two other USTRY collateral-enabled reserves are in admin_frozen pools; CAVRP is directly readable and the Orbit reserve is archived.
5. **Not confirmed:** a currently active USTRY-collateral lending pool or a profitable present-day oracle manipulation.
6. **Confirmed:** the affected YieldBlox adapter is a single-source Reflector DEX wrapper with a 10% two-latest-record deviation check, not a TWAP. Direct `lastprice` reads now cross-check the adapter and feed. The separate newer YieldBlox circuit-breaker oracle still needs a `price(asset,timestamp)` and storage-key check.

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


## Deployed YieldBlox pool code path and liveness implication

The new YieldBlox pool `CBP7...` contract instance was read directly at ledger 66074937. Its deployed pool WASM hash is `baf978f10efdbcd85747868bef8832845ea6809f7643b67a4ac0cd669327fc2c`, an **exact match** to the pool checksum published in the official Blend Contract SDK v1.0.0 README. This identifies the deployed pool code as the Blend V1.0.0 pool, not the V2/V2.1 pool implementation. The contract instance config points to oracle `CBWL56...`, max_positions=4, bstop_rate=2,000,000 raw units, backstop `CAO3...`, and BLND token `CD25...`; status is recorded as raw value 5 and not interpreted here.

The matching Blend V1 source code has a direct price dependency:
- `Pool::load_price` calls `PriceFeedClient.lastprice(Asset::Stellar(asset)).unwrap_optimized()` and rejects data older than 24 hours.
- `PositionData::calculate_from_positions` calls `load_price` for every reserve where the user has nonzero collateral or liability.
- `execute_submit` invokes that health-factor calculation when its request path sets `check_health=true` and the user has liabilities.
- `create_user_liq_auction_data` also calculates position data before constructing a user liquidation auction.

Because the deployed pool hash matches the official V1.0.0 pool checksum, these source paths are applicable to this pool. A `None` from CBWL for XLM or EURC will reach the `unwrap_optimized` call in those price-dependent paths and can abort health-factor/auction calculations. The pool snapshot has nonzero XLM and EURC debt, and the complete top-account position query is now available as of ledger 66074959: XLM has 4 borrowers totaling 5.0907674 XLM (about $0.62), with the top two accounts holding 98.82%; EURC has 6 borrow positions totaling 0.3366123 EURC (about $0.36), with the top two accounts holding 76.55% and the third position belonging to the pool backstop contract. Both asset queries report lower_bound=false, no excluded positions, and no unattributed reserve amount. The exact accounts and per-position amounts are in data/yieldblox_xlm_eurc_borrowers_2026-12-19.csv. A separate read-only Soroban simulateTransaction at ledger 66075037 called get_positions for all 9 user accounts successfully; the on-chain ResList confirms index 0=XLM, 1=USDC, 2=EURC, 3=AQUA. For example, the largest XLM borrower has XLM collateral and XLM liabilities; the largest EURC borrower has XLM collateral and EURC liabilities; another EURC borrower has USDC collateral and EURC liabilities. The raw bToken/dToken position arrays are in data/yieldblox_xlm_eurc_onchain_positions_2026-12-19.csv. This is a **high-confidence liveness/liquidation-risk candidate**, not evidence of an attacker-controlled price or a profitable exploit. Do not send a transaction to test it; the next verification is a read-only account-position check and, if needed, a non-submitted simulation in a fork.

Pool hash and instance details: `data/yieldblox_new_pool_wasm_2026-12-19.csv`. The source files are `blend-capital/blend-contracts/pool/src/pool/pool.rs`, `pool/src/pool/health_factor.rs`, `pool/src/pool/submit.rs`, and `pool/src/auctions/user_liquidation_auction.rs`.


## Decoded adapter freshness and deviation configuration

The adapter instance storage was decoded directly; do not treat all wrappers as having the same freshness or deviation settings:

- **Incident adapter CD74...**: upstream CALI2...; MaxAge=900 seconds; base USDC SAC; decimals=7; USTRY per-asset max_dev=10 (10%), while XLM and AQUA are configured with max_dev=0. The adapter exposes a single oracle source, CALI2.
- **Etherfuse adapter CAVRP...**: upstream sources CBWUSO... (Etherfuse) and CAFJZQ... (Reflector external feed); MaxAge=600 seconds; base USD; decimals=14; USTRY max_dev=5 (5%), XLM=10, USDC=5. This is the adapter used by the CDMAV pool's existing USTRY reserve; the pool itself is admin_frozen.
- **Orbit adapter CAD2...**: instance storage points to StellarOracle=CALI2... and OtherOracle=CBKGPW.... No explicit MaxAge or per-asset max_dev field was found in the decoded instance storage; these settings remain unknown.
- **Blend V2.1 fixed adapter CCVTV...**: upstream CAFJZQ...; MaxAge=900 seconds; base USD; decimals=7; XLM max_dev=60 and USDC/EURC max_dev=20.
- **New YieldBlox custom oracle CBWL...**: DEFOrcl=CALI2... and USDCOrcl=CAFJZQ..., base USDC SAC, decimals=14. No explicit MaxAge or per-asset max_dev fields were found in instance storage; do not assume the 900-second or 600-second settings from other adapters apply.

The underlying CALI2 and CAFJZQ contracts share Reflector v7.1.0 WASM hash 25fc306065cbb9b05461db78ec259802cb916053ba5b3ab911b0a72dd1a81439. CALI2 stores base USDC, resolution=300 seconds, and period=86,400 seconds. The verified Reflector source shows lastprice only resolves the asset index and reads the most recent stored price record; it returns None only when the asset is unsupported or has no retained record. Thus the DEX VWAP/aggregation is upstream/off-chain, not computed by the on-chain price-feed contract itself. Source: https://github.com/reflector-network/reflector-contract/blob/b006d297ac1a11dbf97de5f74b9e45dac1acb14a/oracle/src/price_oracle.rs. Adapter config details are in the decoded Soroban artifact and the cross-pool CSV.


## 9. Current USTRY DEX manipulation surface and lending exposure verdict

The 07:54–07:56 Horizon/Soroban snapshots show a materially thin and concentrated USTRY/XLM LP. Its reserves are about 98.28 USTRY and 875.33 XLM, with only 5 trustlines and a 30-bp fee. The spot price implied by the reserves, converted using the contemporaneous XLM/USD feed, is within about 0.083% of the CALI2 USTRY price. The 5-minute LP trade sample is only 0.0505382 USTRY and all trades come from one participant account. A constant-product spot-impact calculation estimates a 10% move at about $5.19 notional, before fees and arbitrage. This is a **high-risk upstream oracle-market surface** if the Reflector DEX aggregation includes this LP; the exact feed venue weighting is not visible in the on-chain feed contract, so this is not proof of a currently exploitable lending attack.

The current lending exposure limits the practical impact in the observed pool set:
- **CCCC incident pool:** on_ice; USTRY collateral factor 0; residual USTRY debt about 0.2770633; oracle CD74 uses CALI2 with MaxAge=900s and USTRY max_dev=10%. No USTRY collateral leverage remains.
- **CDMAV Etherfuse pool:** admin_frozen; USTRY collateral/liability factors 0.9; USTRY supply about 506.56 and debt about 3.1023. A supplier has about 463.159 USTRY collateral while borrowing USDC, but the pool is frozen and its CAVRP adapter routes USTRY to CBWUSO (Etherfuse), MaxAge=600s, USTRY max_dev=5%, not to CALI2.
- **CAE7 Orbit pool:** admin_frozen; USTRY collateral factor 0.9, liability factor 0; USTRY reserve archived; no USTRY borrowers. The two largest suppliers have no liabilities in direct get_positions reads. Its adapter CAD2 routes Stellar assets to CALI2, but no current USTRY-backed borrowing was found.

Therefore, within the 21 pools observed, the DEX-derived USTRY oracle market is economically fragile, but no currently active, borrow-enabled USTRY-collateral pool with outstanding debt was found. The only current USTRY collateral borrowing position is in an admin_frozen pool using the Etherfuse source. This is not a global absence claim because the pool census is incomplete.

Supporting datasets: `data/ustry_cross_pool_exposure_2026-12-19.csv`, `data/ustry_market_liquidity_2026-12-19.csv`, and `data/ustry_lp_spot_impact_estimates_2026-12-19.csv`.