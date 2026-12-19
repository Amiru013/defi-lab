# Reflector node v0.14.0-rc9 — current public pricing implementation and stablecoin conversion risk

**Research date:** 2026-12-19  
**Public node release reviewed:** `v0.14.0-rc9` (published 2026-12-18)  
**Node source commit:** `1a21274d97d3f4ddf89e607ca5880637067f5a71`  
**Exchange connector:** `@reflector/reflector-exchanges-connector v2.2.1`  
**Blend V2.1 consumer:** Fixed pool adapter -> Reflector Pulse v7.1.0  
**Scope:** public source-code and configuration-semantics review only. No live transactions, oracle updates, price manipulation, exchange orders, or state changes.

## Executive summary

A review of the latest public Reflector node release available on the research date found material differences from the older node implementation summarized in earlier research notes.

The current public node source does **not** use a median of exchange prices as the final exchange-source price. It:
1. collects each exchange's dollar volume and asset volume for the round;
2. computes each exchange's own VWAP;
3. calculates the median of those exchange VWAPs only as an outlier reference;
4. excludes an exchange more than 15% from that median when the guard can identify at least one inlier; and
5. calculates the final price as total retained dollar volume divided by total retained asset volume.

If every exchange is outside the configured guard, the implementation says it cannot tell which is wrong and keeps all sources. With one usable exchange, the guard does not run. Forex is the only source class using the median as the final price. Other sources use volume-weighted pricing with a default 4% guard.

The exchange connector also has a material conditional stablecoin-conversion behavior: USDT/USDC quote amounts are converted to dollars using each exchange's own stablecoin/USD route. If no rate market exists, the connector leaves the quote amounts unchanged and the node treats them as dollars. With the connector's documented default `conversionSteps=1`, the 2026-11-26 route table says Coinbase and OKX have no direct USDC/USD route; the README specifically notes that their EURC markets then treat 1 USDC as 1 USD, representing 78% of EURC volume in that route snapshot. KuCoin has no USDT or USDC dollar-rate route in the same table.

**Risk interpretation:** this is a source-level, conditional stablecoin-parity dependency that can bias USD prices for assets quoted in USDC/USDT. It is not proof that the currently running production nodes use this exact release, provider set, or route mix. It is not a confirmed profitable manipulation. The production node version and `app.config.json` providers configuration are not on-chain and remain unverified.

## 1. Release and dependency provenance

The public release page lists `v0.14.0-rc9`, published 2026-12-18. Its `package.json` pins:
- exchanges connector: `v2.2.1`
- FX connector: `v3.2.1`
- shared library: `v7.3.0`
- Stellar connector: `v4.4.0`
- Stellar SDK: `17.4.0`

The tag resolves to source commit `1a21274d97d3f4ddf89e607ca5880637067f5a71`.

This is the latest public release candidate identified in the source review. It is not evidence that every production node has already upgraded to it.

## 2. Current public price aggregation semantics

In `src/domain/prices/price-manager.js`:
- `medianSources` contains only `forex`.
- `guardLimits` sets `exchanges` to 15%.
- Other source names use a default guard limit of 4%.
- Every non-forex source is priced by `getVolumeWeightedPrice`.

In `src/utils/price-utils.js`, the volume-weighted algorithm:
1. drops exchange samples with zero dollar volume or zero asset volume;
2. calculates each provider's own VWAP;
3. computes the median of provider VWAPs;
4. marks a provider outside when its absolute deviation from the median is strictly greater than the configured whole-percent limit;
5. if **all** providers are outside, returns `cannot tell` and keeps all of them;
6. otherwise removes the outside providers; and
7. computes the final price from the sum of retained dollar volume divided by the sum of retained asset volume.

The final price is therefore volume-weighted, not the median. A provider with more traded asset volume has more influence on the final price, provided it survives the outlier guard.

Special cases:
- One usable provider: its own VWAP is returned and the outlier guard is skipped.
- No usable provider: price is zero.
- All providers outside the guard: all are retained because the implementation cannot identify which one is wrong.
- Two highly divergent providers can both be outside the midpoint median; in that case both are retained and their combined volume-weighted price is returned.

This guard is a cross-provider outlier filter at the node layer. It is different from Blend's on-chain `max_dev`, which compares the latest Pulse price with an older price from the same feed.

## 3. Node-to-node agreement is over raw trade samples

The current public node implementation does not ask peers to vote on a final price. It exchanges each node's per-minute, per-asset, per-source `volume` and `quoteVolume` samples. The node chooses a majority-sized group that shares the most identical samples, with deterministic tie-breaks. Each node that holds the chosen sample set independently calculates the same price and signs the same update transaction.

The current source documentation describes:
- a multisig threshold above 50% of node signers;
- data-sample agreement across a majority-sized group;
- a node that lacks a chosen sample does not substitute another node's sample; and
- if no group shares data, the oracle publishes no new price for that round.

This is a meaningful resilience layer, but it does not make the off-chain exchange inputs economically independent. Correlated venue prices, stablecoin quote assumptions, and provider selection still matter.

## 4. Exchange set and stablecoin conversion behavior

### Default exchange sources in connector v2.2.1

The connector's default list is:
- Binance
- Bybit
- Coinbase
- Kraken
- OKX
- Bitstamp
- Crypto.com
- KuCoin
- Bitget
- WhiteBIT

Gate is implemented but is not in the default list; it is used only when explicitly named.

The connector's defaults are `marketMode=first` and `conversionSteps=1`. The current node calls the connector without overriding these options, so those connector defaults apply **if** this connector version and default provider configuration are used.

The node's `app.config.json` supports a `providers` block per data source. The node README says this configuration should be the same across cluster nodes, apart from temporary exchange removal. Therefore the default list must not be presented as the confirmed production list without the actual cluster configuration.

### Stablecoin quote conversion

For an asset market priced in USDT or USDC, connector v2.2.1 tries to convert the quote amounts to dollars using the same exchange's own stablecoin/USD market. It does not silently use another exchange's conversion rate.

The conversion options are:
- `conversionSteps=0`: no conversion; stablecoin amounts are treated as dollars.
- `conversionSteps=1` (default): use the stablecoin's own direct USD market only.
- `conversionSteps=2`: if no direct rate exists, use the other stablecoin and its USD market.

When the exchange has **no rate market**, `convertCandles` returns the original candle amounts unchanged. The connector README explicitly documents that these amounts are then reported as dollars. This is a parity assumption, not a verified live market conversion.

The connector's route table, explicitly dated 2026-11-26, reports:
- Coinbase: direct USDT/USD; no direct USDC/USD.
- OKX: direct USDT/USD; no direct USDC/USD.
- KuCoin: no USDT/USD or USDC/USD route.
- Several other default providers have direct routes.
- Gate is not a default source.

The same README states that, with the default one-step conversion, Coinbase and OKX report EURC (78% of its volume in that documented route snapshot) with 1 USDC treated as 1 USD. This is a source-documentation claim for that date and route snapshot, not a measurement from the current production cluster.

## 5. Conditional stablecoin-depeg impact and guard interaction

If a material share of EURC or XLM trades is quoted in USDC on venues that lack a USDC/USD conversion route, those quote amounts can be treated as USD at par even when USDC trades below $1.

The connector README's 2026-11-26 route note says Coinbase and OKX have no direct USDC/USD market under the default one-step conversion and reports EURC (78% of its volume in that route snapshot) with 1 USDC treated as 1 USD. That 78% is a dated connector-documentation statement; it has not been independently measured from production node logs or the live cluster configuration.

### Synthetic guard-interaction model

A local, non-network simulation was run against the exact integer logic in `getVolumeWeightedPrice`, using an illustrative ten-provider set:
- eight providers use the USDC-at-par route and collectively account for 78% of asset volume;
- two providers have a valid USDC/USD conversion and collectively account for 22%;
- all eight at-par providers report price P;
- the two correctly converted providers report P × (1 − depeg);
- the current public `exchanges` guard limit is 15%.

| USDC depeg | Synthetic guard result | Providers retained | Model output / P | True USD price / P | Output overstatement vs true |
|---:|---|---:|---:|---:|---:|
| 1% | keep all | 10 | 0.9978 | 0.99 | 0.79% |
| 2% | keep all | 10 | 0.9956 | 0.98 | 1.59% |
| 5% | keep all | 10 | 0.9890 | 0.95 | 4.11% |
| 10% | keep all | 10 | 0.9780 | 0.90 | 8.67% |
| 15% | keep all (strict greater-than test) | 10 | 0.9670 | 0.85 | 13.76% |
| 16% | remove correctly converted minority as outliers | 8 | 1.0000 | 0.84 | 19.05% |
| 20% | remove correctly converted minority as outliers | 8 | 1.0000 | 0.80 | 25.00% |
| 30% | remove correctly converted minority as outliers | 8 | 1.0000 | 0.70 | 42.86% |

This is a synthetic illustration of the documented algorithm, not a reconstruction of current market prices. The exact-integer offline reproducer is `scripts/model_reflector_usdc_parity.py`. It demonstrates a non-obvious failure mode: when most volume uses a parity assumption, the median can represent that assumption. Once correctly converted sources differ by more than 15%, the guard can classify the correctly priced minority as outliers and remove them, leaving only the at-par group.

### Interaction with Blend V2.1

The Blend V2.1 temporal `max_dev` thresholds observed on-chain are 60% for XLM and 20% for USDC and EURC. These are separate from the Reflector node's 15% exchange outlier guard:
- Reflector's 15% guard compares provider prices within one data round.
- Blend's `max_dev` compares a new Pulse price with an older price from the same feed.
- Neither check independently verifies that a USDC or USDT quote has been converted into true USD.

A persistent stablecoin-parity bias can therefore remain in the reported price without producing a large temporal jump. A gradual depeg can also remain below a per-window threshold. This does not establish that the pool is exploitable; it establishes a conditional upstream price-integrity risk that requires production provider configuration and price-trail evidence.

## 6. Risk classification

| Finding | Evidence status | Interpretation |
|---|---|---|
| Current public node v0.14.0-rc9 uses volume-weighted exchange-source pricing | Confirmed in pinned public source | Not proof of deployed production version |
| Exchange outlier guard is 15% | Confirmed in pinned public source | Different from Blend temporal max_dev |
| All-outside condition retains all providers | Confirmed in pinned public source | Guard cannot identify a winner in that case |
| One-provider case skips outlier guard | Confirmed in pinned public source | Single-provider dependence remains |
| Default connector list has 10 exchanges; Gate excluded | Confirmed in connector v2.2.1 source | Production provider list not confirmed |
| Default conversionSteps is 1 | Confirmed in connector v2.2.1 source and node call path | Applies if this connector version/defaults are deployed |
| No rate market leaves stablecoin quote amounts unchanged and treated as dollars | Confirmed in connector source/docs | Conditional parity assumption |
| Coinbase/OKX EURC route uses USDC at par in dated route table | Documented by connector README (2026-11-26) | Conditional and time-sensitive |
| Production Pulse feed uses this exact node release/provider set | Not established | Requires production config/log evidence |
| Profitable manipulation or bad debt caused by this path | Not established | No exploit claim |

## 7. Required next read-only checks

1. Obtain a public or operator-confirmed production node version and cluster `dataSources.exchanges.providers` configuration.
2. Determine the actual provider market chosen for XLM, USDC, and EURC on each active exchange under `marketMode=first`.
3. Reconcile the connector's documented route table against current exchange market availability; do not assume the 2026-11-26 table remains current.
4. If node `Price trail` logs are available through a public or authorized source, recover per-exchange volume, quoteVolume, price, `kept`, and `notAgreed` fields for the Pulse contract. These fields are not exposed by the Pulse contract's on-chain price-history interface.
5. Run local synthetic scenarios for USDC/USDT depegs, missing rate markets, one-provider mode, all-providers-outside guard mode, and volume concentration. Do not send altered prices or transactions to mainnet.
6. Cross-check the resulting USD prices against independent market references and record both the measured bias and the provider-volume share.

## Sources

- Reflector node v0.14.0-rc9 release: https://github.com/reflector-network/reflector-node/releases/tag/v0.14.0-rc9
- Node source `price-manager.js`: https://github.com/reflector-network/reflector-node/blob/v0.14.0-rc9/src/domain/prices/price-manager.js
- Node source `price-utils.js`: https://github.com/reflector-network/reflector-node/blob/v0.14.0-rc9/src/utils/price-utils.js
- Node source `data-sources-manager.js`: https://github.com/reflector-network/reflector-node/blob/v0.14.0-rc9/src/domain/data-sources-manager.js
- Node source `data-source.js`: https://github.com/reflector-network/reflector-node/blob/v0.14.0-rc9/src/models/data-source.js
- Node architecture and price calculation: https://github.com/reflector-network/reflector-node/blob/v0.14.0-rc9/docs/how-it-works.md
- Exchange connector v2.2.1: https://github.com/reflector-network/reflector-exchanges-connector/tree/v2.2.1
- Exchange connector conversion implementation: https://github.com/reflector-network/reflector-exchanges-connector/blob/v2.2.1/src/conversion.js
- Blend oracle aggregator v2.0.0 source: https://github.com/blend-capital/oracle-aggregator/tree/b97e0a83283e585ca92016c9388320f210268cf1
- Deployed Blend adapter official-release hash verification: https://github.com/Amiru013/defi-lab/actions/runs/50531427392

**Evidence boundary:** source behavior is pinned to the named public release/tag. No evidence currently proves the production node cluster uses that release or the default provider list. All depeg impacts above are conditional scenarios, not measured current market mispricing.
