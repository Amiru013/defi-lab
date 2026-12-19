# Morpho Blue — sUSDS/USDT and USDe/USDC MetaOracle Review
**Research date:** 2026-12-19 UTC  
**Method:** read-only EVM RPC inspection, on-chain storage/view reads, bytecode checks and offline price reconstruction. No transactions were submitted.

## Executive summary
Two high-value Morpho Blue markets were inspected beyond directory-level discovery:

1. Ethereum sUSDS/USDT, market `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`, LLTV 96.5%, supply $29.27m, borrow $22.93m, cash $6.34m, utilization 78.35%.
2. Base USDe/USDC, market `0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354`, LLTV 91.5%, supply $245.07m, borrow $215.77m, cash $29.31m, utilization 88.04%.

Both market parameter sets were read on-chain and matched their expected oracle addresses. Neither review establishes an exploitable vulnerability. The Ethereum market has a high-LTV vault-exchange-rate dependency and a custom Chainlink reader whose source review did not find `updatedAt` or `answeredInRound` validation. The Base market uses a MetaOracle with a fixed-price primary and a Chainlink USDe/USD backup, a 0.5% deviation threshold, and a 16-hour challenge timelock. Current observed deviation was only about 0.00225%.

## 1. Ethereum sUSDS/USDT
- Morpho Blue: `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb`
- Market ID: `0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96`
- Collateral: sUSDS `0xa3931d71877c0e7a3148cb7eb4463524fec27fbd`
- Loan: USDT `0xdac17f958d2ee523a2206206994597c13d831ec7`
- Oracle: `0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C`
- LLTV: 96.5%
- Snapshot block: 26,667,082

### Market state
Supply $29,270,793.41; borrow $22,934,054.07; available cash $6,336,739.34; utilization 78.3513%.

### Price architecture
The deployed oracle is a `MorphoChainlinkOracleV2`. Its immutable configuration references:
- Base vault: sUSDS `0xa393...`
- Base feed: USDS/USD `0xff30586cd0f29ed462364c7e81375fc0c71219b1`
- Quote feed: capped USDT/USD wrapper `0x533244d8b685a9ca031f06130b38d718c489e4c6`
- Quote wrapper underlying: USDT/USD `0x3e7d1eab13ad0104d2750b8863b489d65364e32d`
- Quote wrapper maximum: 1.00 USD

The oracle's on-chain price was reconstructed exactly from the feed answers and the sUSDS `convertToAssets` sample. At the snapshot:
- sUSDS `convertToAssets(1e18)`: 1.120353314116875073 USDS
- USDS/USD: 0.99995777; feed age 22,320 seconds
- USDT/USD: 0.99929757; feed age 22,632 seconds
- Oracle price reconstruction matched the on-chain oracle output exactly.
- Both feed rounds were positive and complete and within the published 86,400-second heartbeat references.

The quote wrapper did not bind at the observed USDT answer because the answer was below its 1.00 maximum.

### Vault accounting and upgradeability
The sUSDS proxy uses an EIP-1967 implementation at `0x4e7991e5c547ce825bdeb665ee14a3274f9f61e0`; proxy and implementation code were present and the implementation getter matched the EIP-1967 slot. The vault is UUPS upgradeable. The pause proxy is a ward.

Source review of the deployed Sourcify full-match oracle source found:
- Negative answers are rejected.
- The Chainlink helper does not check `updatedAt`.
- The Chainlink helper does not check `answeredInRound`.
- sUSDS `convertToAssets` uses `chi/ssr` accounting and not the raw underlying token balance.
- A direct donation does not directly change the share conversion under the reviewed source logic.

At snapshot, sUSDS `chi` was 1.120353282317441704..., `ssr` implied a 3.8% annualized rate, and `rho` was 24 seconds old. These observations do not prove that the vault can be manipulated by donation. The missing feed timestamp/round checks are a defense-in-depth concern; the observed feeds were still within the referenced heartbeat at this snapshot.

### Assessment
**Confirmed:** high LLTV; sUSDS exchange-rate dependency; USDS/USD and capped USDT/USD inputs; exact oracle-price reconstruction; UUPS upgradeability; source-level absence of explicit `updatedAt` and `answeredInRound` checks in the custom reader.

**Not confirmed:** stale-feed exploitation, malicious vault-rate movement, profitable donation manipulation, or realizable bad debt. No such claim should be made from this snapshot.

## 2. Base USDe/USDC MetaOracle
- Morpho Blue market ID: `0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354`
- Collateral: USDe `0x5d3a1ff2b6bab83b63cd9ad0787074081a52ef34`
- Loan: USDC `0x833589fcd6edb6e08f4c7c32d4f71b54bda02913`
- Market oracle: `0xf4b17c79492d68775e22e8dd0a2bb22854a39a47`
- Snapshot block: 72,625,455
- LLTV: 91.5%

### Market state
Supply $245,073,567.59; borrow $215,768,268.62; available cash $29,305,298.97; utilization 88.0422%.

### MetaOracle state and source graph
The market's oracle address matches the expected MetaOracle. The MetaOracle clone points to implementation `0x846e726a1bf5fd5cbe08c179ee491b085b1cac3e`; EIP-1167 implementation resolution matched the expected implementation. Both primary and backup oracle bytecode were present, but Sourcify full/partial matches were unavailable for the inspected primary, backup and implementation addresses.

At the snapshot:
- Primary oracle: `0xf243538bc89634b0abb5686a5b72e21282a54695`, returning fixed $1.00.
- Backup oracle: `0x995aed0fa3dbe02fa1efa50f65ea57dc0b3dcf6a`, reading a Chainlink USDe/USD feed.
- Backup feed: `0x790181e93e9f4eedb5b864860c12e4d2cfffe73b`, answer 1.00002253, age 3,053 seconds, positive and complete.
- Deviation threshold: 0.5%.
- Current deviation: approximately 0.00225295%, below threshold.
- `isPrimary=true`, `isBackup=false`, `isChallenged=false`, `isDeviant=false`, `isHealing=false`.
- Challenge timelock: 57,600 seconds; healing timelock: 86,400 seconds.
- No challenge/healing events were returned, but historical event scanning was materially incomplete because Base RPC `mainnet.base.org` repeatedly returned HTTP 429. Treat event history as **incomplete**, not as proof that no historical events occurred.

The live `getDeviation()` output matched the backup-denominator reconstruction in this snapshot. This differs from the current Steakhouse MetaOracle documentation, which describes an average-price denominator. Source-history notes distinguish a pre-audit formula using the backup denominator from a post-audit formula using the average denominator. The deployed implementation therefore appears to follow the older denominator behavior at this block, but this remains a bytecode/source provenance question because Sourcify did not return verified source for this clone implementation. The current live value is far below the configured threshold either way.

### Assessment
**Confirmed:** high LLTV and high utilization; primary fixed-price oracle; backup USDe/USD Chainlink input; 0.5% deviation threshold; 16-hour challenge timelock; current deviation below threshold; on-chain market oracle matches the expected MetaOracle address.

**Incomplete:** verified source for the deployed implementation and both child oracles; complete event history because of 429 failures; challenge and healing lifecycle under historical price deviations.

**Not confirmed:** stale-primary exploitation, a bypass of challenge/healing, profitable manipulation, or bad debt.

## 3. Cross-market priorities
| Priority | Reason | Next validation |
|---|---|---|
| sUSDS/USDT | 96.5% LLTV; vault conversion rate; custom feed reader lacks explicit freshness/round-completeness checks in reviewed source | Fork-only feed staleness and vault-rate perturbation; verify exact source commit and upgrade authority |
| USDe/USDC Base | $215.77m debt; 88.04% utilization; fixed-price primary with backup challenge mechanism | Obtain independent Base RPC for full event history; verify implementation source and challenge lifecycle |

## 4. References and evidence
- Morpho Blue: https://github.com/morpho-org/morpho-blue
- sUSDS source reviewed: https://github.com/sky-ecosystem/sdai/blob/dfc7f41cb7599afcb0f0eb1ddaadbf9dd4015dce/src/SUsds.sol
- sUSDS oracle: deployed Sourcify full-match source used in the inspection.
- USDe/USDC MetaOracle: https://github.com/Steakhouse-Financial/meta-oracle
- Steakhouse published MetaOracle behavior and deviation formula: https://www.steakhouse.financial/docs/products/infrastructure/metaoracle
- Base RPC used: https://base-rpc.publicnode.com
- Ethereum RPC used: https://ethereum-rpc.publicnode.com
- Workflow evidence: https://github.com/Amiru013/defi-lab/actions/runs/50541437577
- Key files: `artifacts/morpho/susds_usdt_oracle_inspection.json`, `artifacts/morpho/usde_usdc_base_metaoracle_inspection.json`.

## 5. Limitations
These are two selected market inspections, not an exhaustive Morpho market audit. The Morpho discovery API returned 7,463 markets, while only 75 markets were enriched in the bounded sample (15 per selected supported chain). The event history for the Base MetaOracle is incomplete due to public RPC rate limiting. No transaction, state change, or live manipulation was performed.
