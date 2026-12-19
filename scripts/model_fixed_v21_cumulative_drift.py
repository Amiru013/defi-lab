#!/usr/bin/env python3
"""Local-only cumulative price-drift model for Blend V2.1 Fixed.

Reuses the exact integer health-factor accounting from
calculate_fixed_v21_borrower_health.py and models consecutive Reflector rounds.
No RPC calls, signing, or transaction submission are performed here.
"""
import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path

from calculate_fixed_v21_borrower_health import (
    POOL,
    ORACLE,
    FEED,
    RESERVE_CODES,
    load_result,
    position_data,
    round_price_pct,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", default="artifacts/soroban-oracle-config/soroban_oracle_config.json")
    parser.add_argument("--accounts", default="data/fixed_v21_borrower_accounts_2026-12-19.csv")
    parser.add_argument("--out-dir", default="artifacts/soroban-oracle-config/derived")
    parser.add_argument("--step-sizes", default="1,2,5,10,20,40,60")
    parser.add_argument("--max-rounds-after-first-hf1", type=int, default=3)
    args = parser.parse_args()

    snapshot = json.loads(Path(args.snapshot).read_text())
    contracts = {x["contract_address"]: x for x in snapshot["contracts"]}
    pool, oracle, feed = contracts[POOL], contracts[ORACLE], contracts[FEED]

    price_decimals = int(load_result(feed, "decimals"))
    storage = {x["key"]: x["value"] for x in oracle["contract_instance"].get("instance_storage", [])}
    max_age = int(storage["MaxAge"])
    asset_config = storage["Assets"]
    xlm_asset = next(address for address, code in RESERVE_CODES.items() if code == "XLM")
    max_dev = int(asset_config[f"Stellar,{xlm_asset}"]["max_dev"])
    resolution = int(load_result(feed, "resolution"))
    latest = load_result(feed, "lastprice[Other:XLM]")
    current_price = int(latest["price"])
    price_timestamp = int(latest["timestamp"])
    pool_ledger = int(pool["contract_instance"]["latest_ledger"])

    prices = {}
    for asset in ("XLM", "USDC", "EURC"):
        prices[asset] = int(load_result(feed, f"lastprice[Other:{asset}]")["price"])

    reserve_list = load_result(pool, "get_reserve_list")
    reserve_getters = {"XLM": "get_reserve[XLM]", "USDC": "get_reserve[USDC]", "EURC": "get_reserve[EURC]"}
    reserves = []
    for address in reserve_list:
        asset = RESERVE_CODES[address]
        reserves.append((asset, load_result(pool, reserve_getters[asset])))

    with open(args.accounts, newline="") as handle:
        account_rows = list(csv.DictReader(handle))
    positions = []
    for index, row in enumerate(account_rows, 1):
        positions.append((row["account"], load_result(pool, f"get_positions[borrower_{index}]")))

    step_sizes = [Decimal(x.strip()) for x in args.step_sizes.split(",") if x.strip()]
    if any(x <= 0 or x > max_dev for x in step_sizes):
        raise SystemExit(f"Step sizes must be >0 and <= max_dev ({max_dev}%).")

    output_rows = []
    scenario_summaries = []
    scalar = 10 ** price_decimals

    for direction, direction_name in ((-1, "down"), (1, "up")):
        for step_pct in step_sizes:
            price = current_price
            first_hf1_step = None
            first_hf1_accounts = []
            for step in range(1, 1001):
                # For a max_dev-sized step, use the exact integer boundary so the
                # model never accidentally crosses the guard due to rounding.
                if step_pct == Decimal(max_dev):
                    deviation = price * max_dev // 100
                    next_price = price - deviation if direction < 0 else price + deviation
                else:
                    next_price = round_price_pct(price, direction * float(step_pct))

                max_deviation_raw = price * max_dev // 100
                accepted = abs(next_price - price) <= max_deviation_raw
                if not accepted:
                    break

                stressed = [
                    (account, position, position_data(position, reserves, prices, price_decimals, next_price))
                    for account, position in positions
                ]
                unhealthy = [account for account, _, result in stressed if result["hf"] < 1]
                deficits = [
                    max(0, result["liability_raw"] - result["collateral_raw"]) / scalar
                    for _, _, result in stressed
                ]
                cumulative_pct = (next_price / current_price - 1) * 100
                elapsed_seconds = step * resolution
                output_rows.append({
                    "direction": direction_name,
                    "per_round_move_pct": str(step_pct),
                    "round": step,
                    "elapsed_minutes": elapsed_seconds / 60,
                    "price_raw": next_price,
                    "cumulative_move_pct": cumulative_pct,
                    "guard_accepted": accepted,
                    "borrowers_total": len(positions),
                    "borrowers_hf_below_1": len(unhealthy),
                    "gross_deficit_accounts": sum(1 for value in deficits if value > 0),
                    "gross_collateral_deficit_usd": sum(deficits),
                    "first_hf1_breach": bool(unhealthy) and first_hf1_step is None,
                })

                if unhealthy and first_hf1_step is None:
                    first_hf1_step = step
                    first_hf1_accounts = unhealthy
                price = next_price

                # Keep the first breach plus a few subsequent rounds, not an
                # arbitrary long synthetic price path.
                if first_hf1_step is not None and step >= first_hf1_step + args.max_rounds_after_first_hf1:
                    break
                if step == 1000:
                    break

            scenario_summaries.append({
                "direction": direction_name,
                "per_round_move_pct": str(step_pct),
                "round_interval_seconds": resolution,
                "max_dev_pct": max_dev,
                "max_age_seconds": max_age,
                "first_hf1_breach_round": first_hf1_step,
                "first_hf1_breach_elapsed_minutes": first_hf1_step * resolution / 60 if first_hf1_step else None,
                "first_hf1_accounts": first_hf1_accounts,
                "last_modelled_cumulative_move_pct": output_rows[-1]["cumulative_move_pct"] if output_rows else None,
                "interpretation": "Conditional synthetic path only; not evidence that an attacker can induce this feed movement.",
            })

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "fixed_v21_cumulative_drift_scenarios.csv"
    json_path = out_dir / "fixed_v21_cumulative_drift_scenarios.json"
    if output_rows:
        with csv_path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(output_rows[0].keys()))
            writer.writeheader()
            writer.writerows(output_rows)

    result = {
        "mode": "local deterministic simulation; no network calls or transactions",
        "pool": POOL,
        "oracle": ORACLE,
        "feed": FEED,
        "snapshot_ledger": pool_ledger,
        "xlm_price_timestamp_unix": price_timestamp,
        "xlm_price_raw": current_price,
        "price_decimals": price_decimals,
        "round_interval_seconds": resolution,
        "max_age_seconds": max_age,
        "max_dev_pct": max_dev,
        "borrower_count": len(positions),
        "scenario_summaries": scenario_summaries,
        "limitations": [
            "The path assumes the external feed publishes the chosen synthetic move at each consecutive round.",
            "It does not estimate the cost or feasibility of moving any exchange market or Reflector source.",
            "Static borrower positions are held constant; interest accrual, new borrowing, repayments, liquidations, and backstop actions are not simulated.",
            "Gross collateral deficit is not protocol bad debt and excludes liquidation incentives, execution costs, and recoveries.",
            "The adapter max_dev is a per-round guard; max_age constrains stale data, not cumulative drift.",
        ],
        "outputs": [str(csv_path), str(json_path)],
    }
    json_path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
