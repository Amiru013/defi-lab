# Blend V2.1 and Comet Backstop Incident Review

**Snapshot:** 2026-12-19  
**Mode:** Public-source research and read-only collection only  
**Status:** Source-verified patch behavior; live balances and current pool state still require execution of the collector against a reachable public API/RPC.

## Executive findings

Blend now has two separate V2-generation deployments. The original V2 factory and backstop must not be conflated with the V2.1 factory and backstop. A community deployment discussion reports V2.1 mainnet deployment on 2026-09-30 and activation of its fixed pool on 2026-10-06. It identifies the fixed lending pool, the new backstop, the new factory, and the Comet V1.1 BLND:USDC LP.

A separate 2026-08-25 incident affected the legacy Comet BLND:USDC backstop pool. The incident analysis describes a same-token swap accounting flaw: using the same token as both input and output caused the contract's recorded reserve to diverge from its actual token balance. Subsequent single-sided liquidity operations and exits transferred value from existing LP holders. This was an AMM accounting failure, not a Reflector oracle manipulation.

The Comet source repository now contains explicit same-token rejection checks in both exact-in and exact-out swap functions. Its regression tests assert that same-token swaps fail and that the recorded reserve, contract token balance, and user token balance remain unchanged. The spot-price getters are also tested to reject same-token inputs. This verifies the patch in the current source tree; it does not, by itself, prove the exact WASM hash deployed at every mainnet Comet instance or rule out unrelated accounting flaws.

## Deployment map

| Version / role | Mainnet contract | Evidence status |
|---|---|---|
| Blend V2 pool factory | `CDSYOAVXFY7SM5S64IZPPPYB4GVGGLMQVFREPSQQEZVIWXX5R23G4QSU` | Official deployment docs |
| Blend V2 backstop | `CAQQR5SWBXKIGZKPBZDH3KM5GQ5GUTPKB7JAFCINLZBC5WXPJKRG3IM7` | Official deployment docs |
| Blend V2.1 pool factory | `CACUXRNBUF7BFPKUDLVJFQI6H7EHHNSJPOFJSCWJCYUUYMORM6C63AL` | Official deployment docs |
| Blend V2.1 backstop | `CCS4AZ5ORM6VLLPJTJUFRNXWBMHOO3L5WHHRPL2ZMILE35ZDMQFHOQMJ` | Official deployment docs |
| Blend V2.1 fixed lending pool | `CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO` | Community deployment discussion; verify current state |
| Legacy Comet BLND:USDC LP | `CAS3FL6TLZKDGGSISDBWGGPXT3NRR4DYTZD7YOD3HMYO6LTJUVGRVEAM` | Official V2 deployment docs |
| V2.1 Comet V1.1 BLND:USDC LP | `CASYAKK3SHDN6S2E6IUOBVRXT3KKPVQCVQO4GNBDTVE6XZQQMW4UMIHE` | Official V2.1 deployment docs and community discussion |

Do not treat the V2.1 Comet LP address as a lending pool. It is the AMM/backstop asset. The fixed pool address is a Blend lending pool.

## Comet incident: what the sources establish

Stellar Index's incident reconstruction reports:
- 783,743 USDC net left the legacy Comet pool over the UTC day.
- 73.88 million BLND net left the pool.
- Six looping callers were reported to have taken 907,532 USDC in aggregate; this exceeds the pool's net USDC change because arbitrage traders added USDC during the day.
- The report says the pool was left with approximately 529 BLND and 0.66 USDC.
- The incident page explicitly marks several aspects as unresolved: the exact loss borne by backstop depositors, attacker identity, and the external BLND price during the incident window.

A separate Olympix retrospective estimates 717,518.92 USDC as the attacker's net profit after accounting for the attacker's starting funds. This is a distinct metric from the indexer's net pool change and should not be substituted for it.

## Patch verification in source

Current Comet source `contracts/src/c_pool/call_logic/pool.rs` contains:
- `token_in != token_out` assertion in `execute_swap_exact_amount_in`.
- The same assertion in `execute_swap_exact_amount_out`.

Current regression tests in `contracts/src/tests/c_pool_swap.rs` cover:
- same-token exact-in swap rejection;
- same-token exact-out swap rejection;
- same-token spot-price getter rejection;
- unchanged pool-record balance, contract token balance, and user token balance after rejected swaps.

This is strong source-level evidence for the specific same-token bug fix. It is not a full security audit of Comet V1.1.

## Live data coverage warning

The public Stellar Index Blend page states that its pool table is limited to pools with an indexed auction or position. Its API source code further documents that `GET /v1/lending/pools` lists pools seen in the trailing seven-day auction stream. Therefore:
- an empty or short list is not proof that no other pools exist;
- the endpoint is a recent-activity discovery feed, not a complete factory census;
- current reserve data is exposed separately through `GET /v1/lending/pools/{pool}/reserves`;
- `GET /v1/lending/protocols` provides protocol-level aggregates, but Blend V1/V2 are combined in the Blend row and the totals can be lower bounds when pools/reserves are excluded.

The collector added in this repository records these limitations and also queries the known legacy V2 pools and the reported V2.1 fixed pool individually. Its live execution is not claimed here because this execution environment could not resolve the public API hostname.

## Next verification tasks

1. Run `scripts/blend_pool_snapshot.py` from GitHub Actions or a local machine with internet access.
2. Check API response flags and excluded pools; do not treat an API list as exhaustive.
3. Obtain a free Soroban RPC endpoint with sufficient event retention, then enumerate V2 and V2.1 factory events independently.
4. Read each pool's reserve configuration and resolve the oracle address plus adapter/feed dependencies.
5. Read the Comet V1.1 contract WASM hash for the V2.1 LP and compare it with the source release/build hash.
6. Verify current balances, LP supply, backstop holdings, and whether the legacy V2 backstop remains frozen or otherwise restricted.
7. For YieldBlox USTRY, continue with the oracle wrapper and Reflector feed verification separately from the Comet incident.

## Sources

- Official Blend deployment addresses: https://docs.blend.capital/mainnet-deployments
- Blend V2.1 deployment discussion and full V2.1 addresses: https://github.com/blend-capital/blend-contracts-v2/discussions/64
- Stellar Index Blend page and pool-list limitation: https://stellarindex.io/lending/blend/
- Stellar Index Blend API source: https://github.com/Stellar-Index/StellarIndex/blob/main/internal/api/v1/lending.go
- Stellar Index Blend protocol verification notes: https://github.com/Stellar-Index/StellarIndex/blob/main/docs/protocols/blend.md
- Stellar Index Comet incident reconstruction: https://stellarindex.io/incidents/2026-08-25-comet-pool-exploit/
- Comet source with same-token guards: https://github.com/CometDEX/comet-contracts-v1/blob/main/contracts/src/c_pool/call_logic/pool.rs
- Comet regression tests: https://github.com/CometDEX/comet-contracts-v1/blob/main/contracts/src/tests/c_pool_swap.rs
- Olympix retrospective: https://olympix.security/blog/cometdexs-718k-loss-and-how-olympix-would-have-prevented-it

## Classification

- YieldBlox USTRY / Reflector: historical oracle incident; current exploitability unproven.
- Legacy Comet BLND:USDC: historical AMM accounting incident; source-level same-token fix exists.
- Blend V2.1: separate deployment with Comet V1.1 backstop asset; current state and complete pool inventory remain unverified.
