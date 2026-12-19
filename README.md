# DeFi Lab

Read-only research workspace for DeFi oracle security and economic risk.

## Current research track

**Stellar lending markets: YieldBlox DAO / Blend V2 / Reflector**

The first investigation maps lending pools, collateral and debt assets, configured oracle contracts, price-source dependencies, liquidity, active debt, and publicly documented mitigations. The February 2026 YieldBlox incident is treated as a historical case study, not evidence that the same condition remains exploitable.

## Safety boundary

- Read-only public data collection only.
- No mainnet transactions, wallet signing, order placement, borrowing, liquidation, or state-changing contract calls.
- No live manipulation attempts.
- Any reproduction must be isolated to a local simulation or test environment and must not be presented as a mainnet exploit.
- Label unverified items as candidates, not vulnerabilities.

## Repository map

- `research/`: dated investigation notes and methodology.
- `data/`: source-backed CSV registries.
- `scripts/`: read-only data collection utilities.
- `.github/workflows/`: scheduled/manual CI for reproducible collection.

## Running the public Horizon probe

Requires Python 3.10+ and `requests`:

```bash
python -m pip install requests
python scripts/stellar_horizon_probe.py --asset-code USTRY --issuer CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR --limit 20
```

The probe uses Stellar's public Horizon API and only performs GET requests. It inspects classic Stellar order-book/trade endpoints; it does not read Soroban contract storage or prove what an oracle consumer contract currently uses.