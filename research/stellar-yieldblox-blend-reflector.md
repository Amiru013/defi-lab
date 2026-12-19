# Stellar Oracle Risk Triage: YieldBlox DAO, Blend V2, Reflector

**Snapshot date:** 2026-12-19  
**Status:** Preliminary, source-backed, with read-only on-chain configuration and price verification; current exploitability not established  
**Scope:** Read-only research. No live transaction or manipulation testing.

## Executive summary

YieldBlox is a Stellar lending/borrowing deployment built using Blend. Blend V2 is a permissionless isolated-pool primitive: pool creators select assets, risk parameters, and an oracle. Consequently, protocol-level statements such as "Blend uses oracle X" are too broad; the relevant unit of analysis is each individual pool and its configured oracle adapter.

A publicly documented February 2026 incident provides a concrete historical oracle-risk case. Public incident analyses attribute the YieldBlox DAO pool loss to the valuation of the thinly traded USTRY collateral asset through a Reflector feed derived from Stellar DEX activity, combined with a pool-level oracle wrapper whose consecutive-window deviation check did not catch a sustained step change. This supports a **historical confirmed incident** classification. It does not establish that the same pool is currently active, that the same configuration remains deployed, or that other pools are vulnerable.

## What is established from sources

1. **YieldBlox architecture.** YieldBlox is a Stellar lending and borrowing protocol built on Stellar smart-contract infrastructure. Its documentation describes pool tokens representing claims on pool balances and permits governance-approved Stellar assets.
2. **Blend architecture.** Blend pools are isolated and independently configured. The pool creator selects supported assets, collateral/liability parameters, and the oracle. Bad debt or bad pricing in one isolated pool is not automatically shared across other pools.
3. **Reflector architecture.** Reflector describes a decentralized oracle network with peer operators and SEP-40-compatible interfaces. Its public docs describe price feeds and historical retrieval utilities. A separate public incident analysis says the USTRY feed in the incident was sensitive to sparse Stellar DEX activity.
4. **Incident evidence.** Blockaid's retrospective reports that USTRY had almost no prior trading activity and that a single transaction dominated a 300-second aggregation window. It also reports that the affected pool wrapper compared the new observation with the immediately preceding window, allowing two consecutive similarly manipulated windows to pass a 10% deviation check. These are third-party retrospective claims and must be independently checked against ledger data and deployed contract code before being treated as verified implementation facts.
5. **Immediate response.** Public Script3 statements reported that the affected pool was put on ice and that no additional funds were at risk. Those statements are historical; they do not prove the pool's current state.

## Historical incident identifiers reported publicly

| Item | Reported value |
|---|---|
| Network | Stellar mainnet |
| Lending primitive | Blend V2 |
| Deployment | YieldBlox DAO community pool |
| Pool contract | `CCCCIQSDILITHMM7PBSLVDT5MISSY7R26MNZXCX4H7J5JQ5FPIYOGYFS` |
| Oracle adapter | `CD74A3C54EKUVEGUC6WNTUPOTHB624WFKXN3IYTFJGX3EHXDXHCYMXXR` |
| Reflector contract | `CALI2BYU2JE6WVRUFYTS6MSBNEHGJ35P4AVCZYF3B6QOE3QKOB2PLE6M` |
| Collateral asset | USTRY, issuer `CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR` |
| Reported debt assets | XLM and USDC |

Addresses above are copied from public incident research and remain **unverified against current on-chain state** in this repository.

## Threat model and questions to verify

### Pool inventory
- Enumerate active Blend V2 pools and YieldBlox deployments.
- For each pool, obtain the pool contract, reserves, collateral/debt assets, configuration, and current lifecycle/status.
- Distinguish active pools from deprecated, frozen, or historical deployments.

### Oracle dependency graph
- Identify the oracle address configured by each pool.
- Resolve adapter/wrapper contracts and their underlying feed contract(s).
- Determine whether each asset price is derived from Stellar DEX trades, order books, external sources, cross rates, or a combination.
- Record observation window, update cadence, timestamp/ledger freshness, confidence/deviation checks, and behavior on missing/stale data.
- Verify whether historical observations are independent or can be correlated across adjacent windows.

### Economic exposure
- Measure current supply, available liquidity, outstanding debt, collateral composition, utilization, and concentration.
- Compare on-chain price with independent reference markets where available.
- Estimate bad-debt sensitivity under clearly labeled hypothetical price deviations. Do not describe a hypothetical scenario as an exploit.

### Remediation
- Verify whether the affected pool remains frozen or was replaced.
- Inspect deployed adapter/oracle code and any configuration changes.
- Search for feed-level liquidity filters, minimum-volume requirements, robust aggregation, cross-market checks, longer lookbacks, and circuit breakers.
- Do not infer a fix from a public assurance alone.

## Initial risk assessment

| Area | Preliminary assessment | Evidence status |
|---|---|---|
| Blend V2 per-pool oracle configuration | High importance for pool-by-pool review | Official documentation |
| Thin-market DEX-derived collateral price | Material oracle design risk | Incident retrospective; ledger verification pending |
| Consecutive-window deviation guard | Potentially weak against persistent step changes if only adjacent windows are compared | Third-party incident analysis; code verification pending |
| Current YieldBlox pool exposure | Unknown | Current on-chain inventory required |
| Other Blend pools | No blanket conclusion | Must inspect each pool's oracle and asset markets |
| Current Reflector implementation | Unknown for this specific feed/configuration | Current contract/feed verification required |

**Disposition:** Historical incident confirmed by multiple public reports; present-day exploitability is **not established**. Continue with read-only pool and contract inventory.

## Data collection constraints

Stellar Horizon's public mainnet endpoint is suitable for classic account, asset, offer, and trade history. It is not a substitute for Soroban RPC when reading contract storage or invoking read-only contract methods. Stellar ecosystem documentation lists third-party RPC providers; a provider key may be required. The collector must report unavailable Soroban reads explicitly and continue with Horizon evidence rather than inventing contract state.

## Sources

- YieldBlox general documentation: https://docs.ybx.script3.io/user-docs/general
- YieldBlox lending documentation: https://docs.ybx.script3.io/user-docs/lending-borrowing/lending
- Blend FAQ: https://docs.blend.capital/users/general-faq
- Blend whitepaper: https://docs.blend.capital/blend-whitepaper
- Blend borrowing documentation: https://docs.blend.capital/users/lending-borrowing/borrowing
- Reflector interface documentation: https://reflector.network/docs/interface
- Reflector oracle overview: https://reflector.network/oracles
- Reflector contract source: https://github.com/reflector-network/reflector-contract
- Blockaid incident retrospective: https://blockaid.io/blog/73-quarantined-how-blockaid-and-stellar-validators-contained-a-10m-price-manipulation-attack
- BlockSec incident analysis: https://blocksec.com/blog/yieldblox-dao-incident-on-stellar-oracle-misconfiguration-enabled-a-10m-drain
- Public incident PoC repository (untrusted third-party research; use only as a lead, not as ground truth): https://github.com/DK27ss/YieldBlox-10M-PoC
- Stellar ecosystem infrastructure resources: https://github.com/stellar/ecosystem-resources/blob/main/infrastructure/README.md

## Next work items

1. Enumerate Blend pools and YieldBlox pool deployments from official registries and on-chain discovery sources.
2. Verify the reported incident addresses and retrieve the relevant contract WASM/source and configuration.
3. Build an asset-to-oracle-to-market dependency table.
4. Collect current reserves/debt and order-book/trade depth for the relevant assets.
5. Check remediation and classify each pool as verified safe, unresolved, or candidate for further review.

## Deployment-version note (added 2026-12-19)

Blend's current deployment documentation distinguishes the original V2 factory from the V2.1 factory. The published V2 factory is `CDSYOAVXFY7SM5S64IZPPPYB4GVGGLMQVFREPSQQEZVIWXX5R23G4QSU`; the V2.1 factory is `CACUXRNBUFV7BFPKUDLVJFQI6H7EHHNSJPOFJSCWJCYUUYMORM6C63AL`. The V2.1 backstop is `CCS4AZ5ORM6VLLPJTJUFRNXWBMHOO3L5WHHRPL2ZMILE35ZDMQFHOQMJ`. Do not merge pool inventories across these factories or assume the historical YieldBlox incident pool migrated to V2.1. Enumerate each factory independently and label the Blend version for every pool.

The official deployment documentation is the source of the deployment addresses: https://docs.blend.capital/mainnet-deployments . A Blend community discussion reports V2.1 deployment on 2026-09-30; treat the discussion as corroboration, not a substitute for the official deployment manifest: https://github.com/blend-capital/blend-contracts-v2/discussions/64 .

## Next on-chain discovery lead

Blend's own technical documentation says the emitter points to the backstop, the backstop stores the pool-factory address, and the factory tracks deployed pools. This gives a defensible read-only discovery path: resolve the correct emitter/backstop/factory for each version, then enumerate factory deployment events and verify each resulting pool contract. Source: https://docs.blend.capital/tech-docs/core-contracts .


## Free-data and historical-coverage constraints

- The public Horizon mainnet endpoint (`https://horizon.stellar.org`) is suitable for classic Stellar asset, offer, trade, account, and payment reads.
- StellarExpert API documentation marks contract-event history as a **paid** endpoint. Do not build the primary workflow around anonymous calls to `/contract/{address}/events`; unauthenticated calls can return HTTP 402. Some StellarExpert endpoints remain free, but access is endpoint-specific.
- Public Stellar RPC nodes commonly retain only a bounded recent window for `getEvents`; this is not sufficient by itself to reconstruct the complete historical deployment-event list for an older pool factory.
- There is no SDF-operated public Soroban RPC endpoint for Stellar mainnet in the ecosystem infrastructure listing. Mainnet contract-state reads therefore need a user-supplied/free-tier third-party RPC, a self-hosted node, or a separately documented indexed data source.
- The collector must record provider, endpoint, query time, ledger range, HTTP/RPC status, and whether a result is complete or retention-limited. If one provider fails, continue with another configured provider and preserve the error in the output.

Sources: https://stellar.expert/api-docs (API access and endpoint pricing); https://stellar.expert/api-docs/contract-api/queryContractEvents (contract events endpoint marked Paid); https://github.com/stellar/ecosystem-resources/blob/main/infrastructure/README.md (public RPC/Horizon endpoint guidance); https://www.alchemy.com/docs/chains/stellar/stellar-api-endpoints/get-events (bounded recent event history behavior).


## Legacy Blend V2 pool inventory lead (third-party, 2026-04-30 snapshot)

A public StellarIndex audit note reports nine lifetime `deploy` events from the legacy V2 factory as of 2026-04-30 and lists the resulting pool addresses and deployment timestamps. The incident pool `CCCCIQ...` is among them. This is a valuable starting index, **not a current inventory** and not an independent verification by this project. The complete reported list is stored in `data/blend_v2_legacy_pools.csv`.

The same note explains that the factory's `deploy()` event carries the deployed pool address and that historical event enumeration is needed because the factory has no pool-list view function. It also notes public Soroban RPC event retention is too short for the factory's full history, while StellarExpert historical contract-event API is paid. Source: https://github.com/Stellar-Index/StellarIndex/blob/main/docs/operations/wasm-audits/blend.md .

**Important version boundary:** this nine-pool list is for legacy V2 factory `CDSYO...` only. It must not be used as the V2.1 pool list. V2.1 factory `CACUX...` needs its own independent event inventory.


## Comet backstop incident and V2.1 deployment (added 2026-12-19)

A second, distinct incident affects the Blend risk picture. Stellar Index's 2026-08-25 reconstruction attributes a loss in the legacy Comet BLND:USDC backstop pool to same-token swaps that caused the recorded USDC reserve to diverge from the actual token balance. The report records 783,743 USDC net leaving the pool and 73.88M BLND net leaving the pool over the UTC day. It separately estimates 907,532 USDC taken by six looping callers; that figure differs from net pool change because arbitrage traders added USDC during the day. The report also explicitly leaves some attribution questions unresolved. https://stellarindex.io/incidents/2026-08-25-comet-pool-exploit/

A source review of the current Comet repository confirms explicit `token_in != token_out` guards in both exact-in and exact-out swap functions. Regression tests assert that same-token calls fail without changing the pool's recorded balance, the contract's token balance, or the user's balance; tests also cover the spot-price getters. This verifies the specific patch in source, not the deployed WASM identity or the absence of other bugs. Sources: https://github.com/CometDEX/comet-contracts-v1/blob/main/contracts/src/c_pool/call_logic/pool.rs and https://github.com/CometDEX/comet-contracts-v1/blob/main/contracts/src/tests/c_pool_swap.rs .

Blend V2.1 is a separate deployment. Its factory is `CACUXRNBUF7BFPKUDLVJFQI6H7EHHNSJPOFJSCWJCYUUYMORM6C63AL`, backstop is `CCS4AZ5ORM6VLLPJTJUFRNXWBMHOO3L5WHHRPL2ZMILE35ZDMQFHOQMJ`, and its Comet V1.1 BLND:USDC LP is `CASYAKK3SHDN6S2E6IUOBVRXT3KKPVQCVQO4GNBDTVE6XZQQMW4UMIHE`. A community deployment discussion additionally identifies the fixed V2.1 lending pool as `CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO` and reports it activated on 2026-10-06. These are tracked separately in `data/blend_v2_1_components.csv`; the pool's current status, reserves, oracle and positions still require on-chain/API verification. Sources: https://docs.blend.capital/mainnet-deployments and https://github.com/blend-capital/blend-contracts-v2/discussions/64 .

### Public API discovery and completeness warning

The public Stellar Index site advertises anonymous API reads and a Blend lending-pools example. Its source code documents `GET /v1/lending/pools` as a list of Blend pools seen in the trailing seven-day auction stream. The UI also says pools are listed after an indexed auction or position. This is a useful free discovery source, but it is not a complete factory inventory. The endpoint `GET /v1/lending/pools/{pool}/reserves` reads current reserve state; `GET /v1/lending/protocols` returns protocol aggregates, but Blend V1 and V2 are combined and totals may be lower bounds when rows are excluded. Sources: https://stellarindex.io/lending/blend/ and https://github.com/Stellar-Index/StellarIndex/blob/main/internal/api/v1/lending.go .

A read-only collector has been added at `scripts/blend_pool_snapshot.py`. It queries the public API, queries the known legacy V2 pools and reported V2.1 fixed pool individually, saves JSON and CSV, and preserves API errors and coverage limitations. It has not yet been executed successfully in this environment because outbound DNS resolution for `api.stellarindex.io` failed. Do not treat the absence of a generated snapshot as zero balances or no pools.


## Live snapshot update — 2026-12-19

The latest read-only snapshot and residual attacker-offer investigation are documented in [USTRY live oracle and market forensics](ustry-live-oracle-market-2026-12-19.md). The collector now records pool/reserve/asset data, oracle WASM hashes and code history, latest indexed oracle observations, and Horizon order-book offers/trades. Key result: attacker offer `1824788980` remains open at `106.7372828` USDC/USTRY with `1.1684309` USTRY remaining; its single historical fill maps to BlockSec Tx 2. The affected YieldBlox pool is currently `on_ice` and its USTRY collateral factor is zero. Current pool inventory remains incomplete, but the affected adapter's on-chain oracles, asset_configs, max_age, and per-asset max_dev have now been read directly. The residual offer is still not evidence of a profitable current attack.


## On-chain oracle configuration verified — 2026-12-19

The Soroban read-only simulation now reads the affected YieldBlox adapter's storage directly. Adapter `CD74...` has exactly one underlying source, Reflector DEX `CALI2...`, resolution 300s, `max_age=900s`, base USDC SAC, and USTRY `max_dev=10` with `oracle_index=0`. The deployed YieldBlox fork source shows that for `0 < max_dev < 100`, it requests four prices but compares only the newest two and returns the newest price if the strict deviation bound passes; it does not average the records. With `max_dev=0` or `>=100`, the deviation check is bypassed. This is consistent with the historical two-window manipulation explanation, but the affected pool is now `on_ice` and USTRY collateral factor is zero.

The V2.1 Fixed adapter `CCVTV...` has one Reflector CEX source `CAFJZQ...`, `max_age=900s`, XLM `max_dev=60`, USDC/EURC `max_dev=20`. Etherfuse's `CAVRP...` adapter instance was directly readable at ledger 66,075,168, contradicting an earlier Stellar Index archived label. Its live storage lists two sources: USTRY routes to Etherfuse `CBWUSO...` (index 0), while XLM/USDC Other variants route to `CAFJZQ...` (index 1); MaxAge=600s and USTRY max_dev=5. The adapter WASM source metadata is missing, so its internal combination semantics remain source-unverified. The CDMAV pool itself is Admin Frozen. The newer YieldBlox oracle CBWL56... is a distinct circuit-breaker-style build. Direct contract-instance storage confirms DEFOrcl=CALI2... (Reflector DEX) and USDCOrcl=CAFJZQ... (Reflector external CEX/DEX), with USDC SAC as base and 14 decimals. Its lastprice returns None for XLM and EURC even though those exact assets are listed by assets() and CALI2 returns current prices for them; USTRY and AQUA work. Only Blocked(USDC_SAC)=false was found, with no per-asset breaker entries for XLM/EURC. Its price, prices, and resolution views return NotImplemented. The newer YieldBlox pool has nonzero XLM/EURC debt, so this is a confirmed price-availability mismatch. The deployed pool WASM exactly matches Blend V1.0.0, whose `Pool::load_price` unwraps `lastprice`; its health-factor and liquidation-auction paths call that loader for every nonzero collateral/liability reserve. Read-only `get_positions` calls at ledger 66,075,037 confirm 9 user accounts with XLM/EURC liabilities. Since CBWL returns None for those assets, this is a high-confidence health-check/liquidation liveness risk. The pool is status 5 (Frozen): official Blend documentation says borrowing and deposits are disabled, while liquidation fills remain permitted. No state-changing call was submitted, so an actual failed liquidation has not been demonstrated.

Detailed results, current market depth, the residual attacker offer, pool reserve configs, WASM hashes, and reproducibility links are in [USTRY live oracle and market forensics](ustry-live-oracle-market-2026-12-19.md). Source code references: [YieldBlox oracle aggregator](https://github.com/yieldblox/oracle-aggregator/blob/main/src/price_data.rs), [Blend oracle aggregator](https://github.com/blend-capital/oracle-aggregator/blob/main/src/price_data.rs), and [StellarIndex WASM/source mapping](https://github.com/Stellar-Index/StellarIndex/blob/main/docs/operations/wasm-audits/oracle-aggregator.md).

## Newer YieldBlox custom-oracle availability mismatch — 2026-12-19

The newer YieldBlox pool CBP7... uses custom oracle CBWL56.... The contract instance storage was decoded through read-only getLedgerEntries:

- DEFOrcl=CALI2... (Reflector DEX, base USDC SAC).
- USDCOrcl=CAFJZQ... (Reflector external CEX/DEX).
- Base = USDC SAC; decimals = 14; initialized = true.
- The oracle assets() list includes the exact pool reserve keys for XLM, EURC, USDC, and AQUA.
- At 07:30 UTC, direct CALI2 lastprice returned XLM = 0.12116620477555 USDC and EURC = 1.06598085043631 USDC. The custom CBWL lastprice returned None for both XLM and EURC, while USTRY and the correctly keyed AQUA returned prices matching CALI2. USDC is the base asset, so None is expected there.
- The pool snapshot reports nonzero XLM and EURC debt (approximately $0.62 and $0.36) and collateral/liability factors of 0.75/0.75 and 0.90/0.90. The indexer still reports reserve prices; these may be cached and do not prove the oracle view is currently returning them.
- Only Blocked(USDC_SAC)=false was found among the queried storage keys. No per-asset AssetConfig, CircuitBreakerStatus, CircuitBreakerTimeout, or Blocked entries were found for XLM/EURC in persistent or temporary storage. This does not reveal why the custom oracle returns None.
- The custom oracle price, prices, and resolution exports return NotImplemented (contract error 100), so historical price views are unavailable. The exact breaker/asset-routing logic remains source-unverified because WASM verification failed for missing source_repo and source_rev metadata.

This is a **confirmed oracle price-availability mismatch** and a **potential pool liveness issue**. It is not proof of an exploitable price manipulation or of a failed liquidation. Next step is a read-only pool-context simulation for the XLM/EURC reserve paths, plus a source-level or bytecode-level explanation of the custom oracle's None behavior. Detailed per-asset evidence is in data/cbwl_price_availability_2026-12-19.csv and data/ustry_oracle_prices_2026-12-19.csv.


## Deployed pool WASM and price-dependent health checks

The newer YieldBlox pool CBP7... has deployed WASM hash baf978f10efdbcd85747868bef8832845ea6809f7643b67a4ac0cd669327fc2c. This exactly matches the official Blend Contract SDK v1.0.0 pool checksum, so this is a Blend V1.0.0 pool implementation, not a V2/V2.1 pool. Its contract instance config points to CBWL56... as oracle and records max_positions=4, backstop CAO3..., and BLND token CD25....

The matching Blend V1 source path is material: Pool::load_price calls PriceFeedClient.lastprice(Asset::Stellar(asset)).unwrap_optimized(); PositionData::calculate_from_positions calls load_price for each reserve with nonzero collateral or liability; execute_submit performs this calculation on health-checking request paths when liabilities exist; and create_user_liq_auction_data uses the same calculation before creating a user liquidation auction. Therefore CBWL returning None for XLM/EURC can abort those price-dependent paths. Since the pool has nonzero XLM/EURC debt, this is a high-confidence liveness/liquidation-risk candidate. It is not proof of price manipulation or profit. The exact account positions are being retrieved before determining whether current borrowers are affected.

The pool checksum and decoded instance configuration are recorded in data/yieldblox_new_pool_wasm_2026-12-19.csv. The custom oracle code itself remains unverified at source level; the deployed pool checksum, however, matches the official SDK v1.0.0 checksum.


### Direct position confirmation

The pool's on-chain ResList maps reserve indexes as 0=XLM, 1=USDC, 2=EURC, 3=AQUA. Read-only Soroban simulateTransaction calls to get_positions succeeded for all 9 user accounts identified by the top-account endpoint (latest ledger 66075037). Examples: the largest XLM borrower has XLM collateral and XLM liabilities; the largest EURC borrower has XLM collateral and EURC liabilities; another EURC borrower has USDC collateral and EURC liabilities. This confirms actual positions depend on the two assets for which CBWL currently returns None. Raw bToken/dToken arrays are recorded in data/yieldblox_xlm_eurc_onchain_positions_2026-12-19.csv; the top-account amounts and concentration are in data/yieldblox_xlm_eurc_borrowers_2026-12-19.csv. These were view simulations only; no transaction was submitted.


### New YieldBlox pool status and liquidation implication

The new pool's stored status is 5, which the official Blend pool-management documentation defines as **Frozen**. Frozen blocks borrowing and deposits, but the fund-management documentation does not disable liquidation fills. The pool's public `new_liquidation_auction` path calls `create_liquidation`, which calculates position health and uses `load_price`; the exact deployed V1.0.0 pool hash matches the official SDK checksum. Therefore a missing CBWL price for XLM/EURC can prevent liquidation-auction calculation for existing positions even though the pool is frozen. Existing users can still repay/withdraw under Blend's documented status rules. Sources: https://docs.blend.capital/tech-docs/core-contracts/lending-pool/pool-management and https://docs.blend.capital/tech-docs/core-contracts/lending-pool/fund-management.