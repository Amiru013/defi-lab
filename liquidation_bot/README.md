# Multi-Protocol Liquidation Research Bot

**Mode:** read-only discovery and local/offline simulation only. No wallet, signer, transaction submission, liquidation execution, or user-transaction targeting.

## Scope
- Aave V3: reuse the repository's existing `scripts/discover_aave_v3_markets.py` for official indexed market/reserve discovery.
- Morpho Blue: reuse `scripts/discover_morpho_blue_markets.py` and the public Morpho Read API.
- Venus: discover pools and markets through the official public API. The API does **not** expose account positions; candidate-account discovery requires a separately maintained event indexer and on-chain Lens verification.

## Important data distinction
Market discovery is not borrower discovery. TVL, market count, and available liquidity do not reveal liquidatable accounts. A candidate is not considered eligible until the protocol's current on-chain view confirms it at a recorded block:
- Aave V3: Pool account data / health factor and reserve configuration.
- Morpho Blue: market position and liquidation eligibility under the market LLTV and current oracle.
- Venus: indexed borrower candidates followed by VenusLens / Comptroller account liquidity and current liquidation restrictions.

All API values are timestamped and treated as hints. RPC reads at a recorded block are authoritative for current eligibility. Missing data remains null, never zero.

## Run locally
From repository root:
```bash
python -m pip install -r liquidation_bot/requirements.txt
python liquidation_bot/venus_market_discovery.py --out-dir artifacts/liquidation/venus
python -m unittest discover -s liquidation_bot/tests -v
```

Existing discovery scripts:
```bash
python scripts/discover_aave_v3_markets.py --out-dir artifacts/aave
python scripts/discover_morpho_blue_markets.py --out-dir artifacts/morpho
```

## Profit model
The model accepts the **realizable USD value of collateral after swap impact**, not a theoretical oracle valuation. Net profit subtracts repayment, flash-loan fee, gas, swap cost, and an explicit failure-cost allowance. A positive estimate is not an execution guarantee.

## Next engineering milestones
1. Add per-chain RPC configuration and block-pinned contract verification.
2. Build Aave V3 and Morpho Blue borrower/position candidate indexers.
3. Build Venus event indexer for Mint, Redeem, Borrow and RepayBorrow; refresh candidate balances with VenusLens.
4. Backtest historical liquidations and estimate competitive capture rate.
5. Fork-simulate only. No mainnet execution is in scope.
