# Kamino SOL/BTC — Stablecoin Oracle Floor and Liquidation-Check Asymmetry

Date: 2026-12-19
Status: Conditional economic risk identified; per-obligation validation running.

## Executive summary

A read-only decode of the live Kamino KLend Reserve accounts and Scope OraclePrices/OracleMappings accounts confirms that several stablecoin collateral reserves in the SOL/BTC lending market use a Scope `CappedFloored` price chain with a $0.97 floor and $1.00 cap. Their underlying source is `MostRecentOf` (Chainlink + Pyth Lazer) with a 50 bps source-divergence limit and 7,200-second source-age limit. The reserve also has a Pyth Lazer EMA TWAP chain, a 300 bps price/TWAP divergence limit, and a $0.98-$1.01 price heuristic.

The important design asymmetry is in KLend's price-status policy:
- Borrow operations require all six price checks (`ALL_CHECKS = 63`), including TWAP age, TWAP divergence and price heuristic checks.
- Liquidation requires only `LIQUIDATION_CHECKS = 35`: price loaded, price age checked and price usage allowed. It does not require the TWAP or heuristic checks.

For the three active floor-clamped collateral reserves examined, the live Reserve status byte is 63, `block_price_usage=0`, and the reserve's stale flag is zero. This confirms that all checks currently pass; it does not demonstrate a current incident.

If a supported stablecoin depegs below $0.97 while its Chainlink/Pyth source path continues to update, `CappedFloored` can continue to report $0.97. The $0.98 lower heuristic and/or 3% TWAP divergence check can block new borrowing, while the liquidation eligibility mask can still accept the fresh $0.97 price. Existing collateral may therefore remain overvalued for liquidation calculations. This is a conditional valuation risk, not a confirmed exploit or confirmed bad debt.

## 1. Scope and evidence

Market:
- Name: SOL/BTC
- Lending market account: `7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF`
- Program: Kamino KLend `KLend2g3cP87fffoy8q1mQqGKjrxjC8boSyAYavgmjD`
- Scope program: `HFn8GnPADiny6XqUoWE8uRPPxb29ikn4yTuPa9MF2fWJ`

The latest account-trace snapshot decoded 307 Reserve Scope configurations. 306 corresponding Scope OraclePrices and OracleMappings accounts were found and owned by the expected Scope program. One Reserve price-feed pointer did not resolve as an OraclePrices account and remains incomplete. The API chain IDs matched the on-chain Reserve `price_chain` and `twap_chain` arrays for the decoded records.

The trace decoded 1,953 entry rows and 706 entry trees. It records current price values, timestamps, frozen flags, mapping identifiers, source-age checks, composite parameters and account-owner checks. Chainlink mapping identifiers are 32-byte FeedIDs, not Solana account addresses; they must not be treated as missing Solana accounts.

## 2. Three active floor-clamped collateral reserves

| Asset | Reserve account | Max LTV | Liquidation LTV | Supply USD | Borrow USD | Cap-aware liquidity USD | Active debt backed by this collateral (API aggregate) |
|---|---|---:|---:|---:|---:|---:|---:|
| USDC | `D6q6wuQSrifJKZYpR1M8R4YawnLDtDsMmWM1NbBmgJ59` | 80% | 90% | ~$75.13M | ~$70.76M | ~$4.38M | ~$52.2K |
| USDT | `H3t6qZ1JkguCNTi9uzVKqQ7dvt2cum4XiXWom6Gn5e5S` | 80% | 90% | ~$7.42M | ~$6.36M | ~$1.06M | ~$93.7K |
| USDG | `ESCkPWKHmgNE7Msf77n9yzqJd5kQVWWGy3o5Mgxhvavp` | 80% | 90% | ~$12.75M | ~$11.95M | ~$0.81M | ~$190.5K |

The current debt-backed-by-collateral estimates are derived by joining each debt reserve's `borrowCaps.debtAgainstCollateral[].currentTotal` to the collateral reserve, then converting debt-token units to USD using that debt reserve's live `totalBorrowUsd / totalBorrow` ratio. They are aggregate API evidence, not a substitute for individual obligation decoding.

Current active debt by pair:
- USDT collateral -> USDC debt: approximately $93.7K.
- USDC collateral -> USDT debt: approximately $24.8K.
- USDC collateral -> PYUSD debt: approximately $27.5K.
- USDG collateral -> PYUSD debt: approximately $190.5K.

Combined active debt associated with these three collateral reserves is approximately $336.4K. The pair configuration shows 80% max LTV and 90% liquidation LTV for these active combinations. This is the current aggregate exposure at the captured snapshot, not an estimate of total protocol debt.

## 3. Exact Scope oracle path

### USDC

Reserve: `D6q6wuQSrifJKZYpR1M8R4YawnLDtDsMmWM1NbBmgJ59`

- Scope OraclePrices account: `3t4JZcueEzTbVP6kLxXrL3VpWx45jDer4eqysweBchNH`
- OracleMappings account: `4zh6bmb77qX2CL7t5AJYCqa6YqFafbz3QJNeFvZjLowg`
- Price chain entry: 13; TWAP chain entry: 456.
- API and on-chain chain IDs match.
- Price chain: CappedFloored -> MostRecentOf -> Chainlink + Pyth Lazer.
- MostRecentOf max divergence: 50 bps; sources max age: 7,200 seconds.
- CappedFloored cap: $1.00; floor: $0.97; source max age: 7,200 seconds.
- TWAP chain: PythLazerEMA (Pyth Lazer feed ID 7).
- Reserve max price age: 180 seconds; max TWAP age: 240 seconds; max price/TWAP divergence: 300 bps.
- Price heuristic: lower 0.98, upper 1.01, exponent 2.
- `block_price_usage=0`; current `price_status=63`; `last_update.stale=0`.
- Captured price-chain output approximately $0.99988; TWAP approximately $0.999836.

### USDT

Reserve: `H3t6qZ1JkguCNTi9uzVKqQ7dvt2cum4XiXWom6Gn5e5S`

- Same Scope OraclePrices and OracleMappings accounts as USDC.
- Price chain entry: 16; TWAP chain entry: 457.
- API and on-chain chain IDs match.
- Price chain: CappedFloored -> MostRecentOf -> Chainlink + Pyth Lazer.
- MostRecentOf max divergence: 50 bps; sources max age: 7,200 seconds.
- CappedFloored cap: $1.00; floor: $0.97; source max age: 7,200 seconds.
- TWAP chain: PythLazerEMA (Pyth Lazer feed ID 8).
- Reserve max price age: 300 seconds; max TWAP age: 300 seconds; max price/TWAP divergence: 300 bps.
- Price heuristic: lower 0.98, upper 1.01, exponent 2.
- `block_price_usage=0`; current `price_status=63`; `last_update.stale=0`.
- Captured price-chain output approximately $0.999225; TWAP approximately $0.999215.

### USDG

Reserve: `ESCkPWKHmgNE7Msf77n9yzqJd5kQVWWGy3o5Mgxhvavp`

- Price chain entry: 25; TWAP chain entry: 459.
- Price chain: CappedFloored -> MostRecentOf -> Pyth Lazer + Chainlink.
- MostRecentOf max divergence: 50 bps; sources max age: 7,200 seconds.
- CappedFloored cap: $1.00; floor: $0.97; source max age: 7,200 seconds.
- TWAP chain: PythLazerEMA (Pyth Lazer feed ID 232).
- Reserve max price age: 180 seconds; max TWAP age: 240 seconds; max price/TWAP divergence: 300 bps.
- Price heuristic: lower 0.98, upper 1.01, exponent 2.
- `block_price_usage=0`; current `price_status=63`; `last_update.stale=0`.
- Captured price-chain output $1.00 (the source was slightly above $1.00 and was capped); TWAP approximately $1.000143.

## 4. Why liquidation and borrow react differently

Pinned KLend source:
- `state/last_update.rs`: `ALL_CHECKS = 63`; `LIQUIDATION_CHECKS = 35`.
- `lending_market/lending_operations.rs`: borrow paths check `ALL_CHECKS`; liquidation paths check `LIQUIDATION_CHECKS`.
- `utils/prices/checks.rs`: TWAP divergence, TWAP age and price heuristic determine their corresponding status bits.

Consequently, a fresh price that fails only the TWAP or heuristic checks can be unusable for borrowing but remain usable by liquidation. This is a deliberate availability policy in the current source, not a code defect by itself. When combined with a $0.97 lower price clamp, however, it can leave liquidation calculations using a price above the true market value during a deep depeg.

## 5. Conditional depeg model

For an illustrative borrower who opened at $1.00 and borrowed at the maximum 80% LTV:
- Debt per $1 of collateral: $0.80.
- Liquidation threshold at 90%: $0.90 at a $1.00 collateral price.
- The true collateral price at which this position becomes unhealthy is approximately $0.8889.
- If the oracle is floored at $0.97, the protocol-calculated health factor remains approximately `0.97 * 0.90 / 0.80 = 1.09125`, even when the true collateral price is lower.

| Assumed true price | Economic HF at 80% LTV / 90% liquidation LTV | Protocol HF if oracle remains at $0.97 | Interpretation |
|---:|---:|---:|---|
| $0.95 | 1.0688 | 1.0913 | Still healthy at max LTV |
| $0.90 | 1.0125 | 1.0913 | Near threshold, still healthy |
| $0.85 | 0.9563 | 1.0913 | Economically unhealthy; floor can mask it |
| $0.80 | 0.9000 | 1.0913 | Materially unhealthy; floor can mask it |
| $0.70 | 0.7875 | 1.0913 | Deeply unhealthy; floor can mask it |

Applying the max-LTV assumption to the current $336.4K aggregate stable-collateral debt exposure gives a theoretical unhealthy-threshold deficit of approximately:
- $14.7K at $0.85.
- $33.6K at $0.80.
- $71.5K at $0.70.

These are deliberately conservative conditional illustrations. They assume every dollar of current debt exposure is at max LTV and is backed only by the affected collateral. They are not actual borrower losses, confirmed bad debt, or expected exploit profit.

## 6. Current status and remaining validation

At the captured snapshot, the three reserves had:
- `last_update.stale=0`
- `price_status=63`
- `block_price_usage=0`
- `PRICE_LOADED`, `PRICE_AGE_CHECKED`, `TWAP_CHECKED`, `TWAP_AGE_CHECKED`, `HEURISTIC_CHECKED`, and `PRICE_USAGE_ALLOWED` all set.

A separate read-only obligation enumeration and per-position depeg stress model has been added to the repository workflow. Until its results are committed and reconciled against the on-chain aggregate borrow caps, the per-position exposure and bad-debt conclusions remain pending.

## 7. References

Pinned public source commits used for layout and logic:
- KLend commit: `c325c20b2145bda9ec50cc1192e9f5364eb9c4e7`
  - https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/libs/klend-interface/src/state/reserve.rs
  - https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/libs/klend-interface/src/state/obligation.rs
  - https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/programs/klend/src/state/last_update.rs
  - https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/programs/klend/src/utils/prices/checks.rs
  - https://github.com/Kamino-Finance/klend/blob/c325c20b2145bda9ec50cc1192e9f5364eb9c4e7/programs/klend/src/lending_market/lending_operations.rs
- Scope commit: `c050fb7f807b50bd77d5f40f74f4d15d3f32e519`
  - https://github.com/Kamino-Finance/scope/blob/c050fb7f807b50bd77d5f40f74f4d15d3f32e519/programs/scope/src/states/oracle_mappings.rs
  - https://github.com/Kamino-Finance/scope/blob/c050fb7f807b50bd77d5f40f74f4d15d3f32e519/programs/scope/src/oracles/capped_floored.rs
  - https://github.com/Kamino-Finance/scope/blob/c050fb7f807b50bd77d5f40f74f4d15d3f32e519/programs/scope/src/oracles/most_recent_of.rs

Repository evidence:
- `artifacts/solana/kamino_scope_oracle_trace_run.json`
- `artifacts/solana/kamino_scope_reserve_traces.csv`
- `artifacts/solana/kamino_scope_entry_details.csv`
- `artifacts/solana/kamino_scope_entry_trees.csv`
- `artifacts/solana/kamino_scope_reserve_status.csv`
- `artifacts/solana/kamino_collateral_borrow_pairs_sample.csv`
- `artifacts/solana/kamino_reserves_batch_stats.json`
- `scripts/trace_kamino_scope_oracles.py`
- `scripts/analyze_kamino_obligations.py`

No Mainnet transaction was submitted. All market and oracle data collection was read-only; depeg scenarios are offline calculations only.
