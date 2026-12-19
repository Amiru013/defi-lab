#!/usr/bin/env python3
"""Exact fixed-point health-factor and debt reconciliation for a Soroban snapshot."""
import argparse
import csv
import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

POOL = "CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO"
ORACLE = "CCVTVW2CVA7JLH4ROQGP3CU4T3EXVCK66AZGSM4MUQPXAI4QHCZPOATS"
FEED = "CAFJZQWSED6YAWZU3GWRTOCNPPCGBN32L7QV43XX5LZLFTK6JLN34DLN"
RESERVE_CODES = {
    "CAS3J7GYLGXMF6TDJBBYYSE3HQ6BBSMLNUQ34T6TZMYMW2EVH34XOWMA": "XLM",
    "CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75": "USDC",
    "CDTKPWPLOURQA2SGTKTUQOWRCBZEORB4BWBOMJ3D3ZTQQSGE5F6JBQLV": "EURC",
}


def floor_mul(a, b, scalar):
    return int(a) * int(b) // int(scalar)


def ceil_mul(a, b, scalar):
    a, b, scalar = int(a), int(b), int(scalar)
    return (a * b + scalar - 1) // scalar


def ceil_div(a, b, scalar):
    a, b, scalar = int(a), int(b), int(scalar)
    return (a * scalar + b - 1) // b


def round_price_pct(price_raw, shock_pct):
    value = Decimal(price_raw) * (Decimal(100) + Decimal(str(shock_pct))) / Decimal(100)
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def load_result(contract, key):
    item = contract.get("view_results", {}).get(key)
    if not item or item.get("result") is None:
        raise RuntimeError(f"Missing Soroban view result: {contract.get('contract_address')} {key}")
    return item["result"]


def position_data(position, reserves, prices, price_decimals, xlm_price_override=None):
    collateral_base = liability_base = collateral_raw = liability_raw = 0
    for index, raw in position.get("collateral", {}).items():
        index = int(index)
        asset, reserve = reserves[index]
        price = xlm_price_override if asset == "XLM" and xlm_price_override is not None else prices[asset]
        asset_amount = floor_mul(raw, reserve["data"]["b_rate"], 10**12)
        effective_asset = floor_mul(asset_amount, reserve["config"]["c_factor"], 10**7)
        asset_scalar = 10 ** int(reserve["config"]["decimals"])
        collateral_base += floor_mul(price, effective_asset, asset_scalar)
        collateral_raw += floor_mul(price, asset_amount, asset_scalar)

    for index, raw in position.get("liabilities", {}).items():
        index = int(index)
        asset, reserve = reserves[index]
        price = xlm_price_override if asset == "XLM" and xlm_price_override is not None else prices[asset]
        asset_amount = ceil_mul(raw, reserve["data"]["d_rate"], 10**12)
        effective_asset = ceil_div(asset_amount, reserve["config"]["l_factor"], 10**7)
        asset_scalar = 10 ** int(reserve["config"]["decimals"])
        liability_base += ceil_mul(price, effective_asset, asset_scalar)
        liability_raw += ceil_mul(price, asset_amount, asset_scalar)

    hf_raw = collateral_base * (10**price_decimals) // liability_base if liability_base else None
    return {
        "collateral_base": collateral_base,
        "liability_base": liability_base,
        "collateral_raw": collateral_raw,
        "liability_raw": liability_raw,
        "hf_raw": hf_raw,
        "hf": hf_raw / (10**price_decimals) if hf_raw is not None else float("inf"),
    }


def xlm_hf1_threshold(position, reserves, prices, price_decimals):
    current = prices["XLM"]
    base = position_data(position, reserves, prices, price_decimals)
    if base["hf_raw"] is None or base["collateral_base"] <= base["liability_base"]:
        return None

    def difference(price):
        value = position_data(position, reserves, prices, price_decimals, price)
        return value["collateral_base"] - value["liability_base"]

    d0 = difference(current)
    slope = difference(current + 1) - d0
    if slope == 0:
        return None
    if slope > 0:
        if difference(0) >= 0:
            return None
        low, high = 0, current
        while low < high:
            mid = (low + high) // 2
            if difference(mid) >= 0:
                high = mid
            else:
                low = mid + 1
        threshold_price = low
    else:
        high = current * 10
        if difference(high) >= 0:
            return None
        low = current
        while low < high:
            mid = (low + high) // 2
            if difference(mid) >= 0:
                low = mid + 1
            else:
                high = mid
        threshold_price = high
    return (threshold_price / current - 1) * 100


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", default="artifacts/soroban-oracle-config/soroban_oracle_config.json")
    parser.add_argument("--accounts", default="data/fixed_v21_borrower_accounts_2026-12-19.csv")
    parser.add_argument("--out-dir", default="artifacts/soroban-oracle-config/derived")
    args = parser.parse_args()

    snapshot = json.loads(Path(args.snapshot).read_text())
    contracts = {x["contract_address"]: x for x in snapshot["contracts"]}
    pool = contracts[POOL]
    oracle = contracts[ORACLE]
    feed = contracts[FEED]

    pool_ledger = int(pool["contract_instance"]["latest_ledger"])
    oracle_instance_ledger = int(oracle["contract_instance"]["latest_ledger"])
    feed_instance_ledger = int(feed["contract_instance"]["latest_ledger"])
    price_decimals = int(load_result(feed, "decimals"))
    oracle_storage = {x["key"]: x["value"] for x in oracle["contract_instance"].get("instance_storage", [])}
    max_age = int(oracle_storage["MaxAge"])
    asset_config = oracle_storage["Assets"]

    prices, price_timestamps = {}, {}
    for asset in ("XLM", "USDC", "EURC"):
        reading = load_result(feed, f"lastprice[Other:{asset}]")
        prices[asset] = int(reading["price"])
        price_timestamps[asset] = int(reading["timestamp"])
    price_timestamp = datetime.fromtimestamp(price_timestamps["XLM"], timezone.utc).isoformat()

    reserve_list = load_result(pool, "get_reserve_list")
    reserves = []
    reserve_key = {"XLM": "get_reserve[XLM]", "USDC": "get_reserve[USDC]", "EURC": "get_reserve[EURC]"}
    for address in reserve_list:
        code = RESERVE_CODES[address]
        reserves.append((code, load_result(pool, reserve_key[code])))

    borrower_rows = list(csv.DictReader(open(args.accounts, newline="")))
    positions = []
    for index, row in enumerate(borrower_rows, 1):
        key = f"get_positions[borrower_{index}]"
        positions.append((row["account"], load_result(pool, key)))

    xlm_asset = next(address for address, code in RESERVE_CODES.items() if code == "XLM")
    xlm_max_dev = int(asset_config[f"Stellar,{xlm_asset}"]["max_dev"])
    current_xlm = prices["XLM"]
    max_deviation_raw = current_xlm * xlm_max_dev // 100
    near_down = current_xlm - max_deviation_raw
    near_up = current_xlm + max_deviation_raw

    scenarios = [
        ("minus_15_pct", round_price_pct(current_xlm, -15)),
        ("minus_40_pct", round_price_pct(current_xlm, -40)),
        ("max_accepted_down_boundary", near_down),
        ("plus_15_pct", round_price_pct(current_xlm, 15)),
        ("plus_40_pct", round_price_pct(current_xlm, 40)),
        ("max_accepted_up_boundary", near_up),
    ]

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    all_path = out_dir / "fixed_v21_all_borrowers.csv"
    all_rows = []
    for account, position in positions:
        current = position_data(position, reserves, prices, price_decimals)
        threshold = xlm_hf1_threshold(position, reserves, prices, price_decimals)
        values = {name: position_data(position, reserves, prices, price_decimals, price).get("hf") for name, price in scenarios}
        deficits = {}
        for name, price in scenarios:
            stress = position_data(position, reserves, prices, price_decimals, price)
            deficits[name] = max(0, stress["liability_raw"] - stress["collateral_raw"]) / (10**price_decimals)
        all_rows.append({
            "pool_address": POOL,
            "as_of_ledger": pool_ledger,
            "price_timestamp_utc": price_timestamp,
            "account": account,
            "gross_collateral_usd": current["collateral_raw"] / (10**price_decimals),
            "effective_collateral_usd": current["collateral_base"] / (10**price_decimals),
            "gross_debt_usd": current["liability_raw"] / (10**price_decimals),
            "effective_liability_usd": current["liability_base"] / (10**price_decimals),
            "health_factor": current["hf"],
            "xlm_shock_to_hf1_pct": threshold,
            **{f"hf_{name}": value for name, value in values.items()},
            **{f"gross_deficit_{name}_usd": value for name, value in deficits.items()},
        })

    with all_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        writer.writeheader()
        writer.writerows(all_rows)

    reconciliation_path = out_dir / "fixed_v21_borrower_reconciliation.csv"
    reconciliation = []
    for index, (asset, reserve) in enumerate(reserves):
        liability_sum = sum(int(position.get("liabilities", {}).get(str(index), 0)) for _, position in positions)
        d_supply = int(reserve["data"]["d_supply"])
        reconciliation.append({
            "pool_address": POOL,
            "as_of_ledger": pool_ledger,
            "asset": reserve_list[index],
            "asset_code": asset,
            "direct_borrower_count": len(positions),
            "total_direct_liability_position_raw": liability_sum,
            "reserve_d_supply_raw": d_supply,
            "difference_raw": d_supply - liability_sum,
            "borrower_reconciliation": "exact_match" if d_supply == liability_sum else "mismatch",
        })
    with reconciliation_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(reconciliation[0].keys()))
        writer.writeheader()
        writer.writerows(reconciliation)

    summary_path = out_dir / "fixed_v21_borrower_stress_summary.csv"
    summary = []
    for name, price in scenarios:
        stress_rows = [position_data(position, reserves, prices, price_decimals, price) for _, position in positions]
        deficits = [max(0, x["liability_raw"] - x["collateral_raw"]) / (10**price_decimals) for x in stress_rows]
        summary.append({
            "as_of_ledger": pool_ledger,
            "price_timestamp_utc": price_timestamp,
            "scenario": name,
            "xlm_price_raw": price,
            "xlm_shock_pct": (price / current_xlm - 1) * 100,
            "borrower_count": len(positions),
            "health_factor_below_1": sum(1 for x in stress_rows if x["hf"] < 1),
            "gross_collateral_deficit_accounts": sum(1 for x in deficits if x > 0),
            "total_gross_collateral_deficit_usd": sum(deficits),
            "max_dev_pct": xlm_max_dev,
            "max_age_seconds": max_age,
        })
    with summary_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        writer.writerows(summary)

    result = {
        "as_of_ledger": pool_ledger,
        "oracle_instance_ledger": oracle_instance_ledger,
        "feed_instance_ledger": feed_instance_ledger,
        "price_timestamp_utc": price_timestamp,
        "direct_borrowers_read": len(positions),
        "reserve_liability_reconciliation_exact": all(x["difference_raw"] == 0 for x in reconciliation),
        "xlm_max_dev_pct": xlm_max_dev,
        "oracle_max_age_seconds": max_age,
        "outputs": [str(all_path), str(reconciliation_path), str(summary_path)],
    }
    print(json.dumps(result, indent=2))
    if not result["reserve_liability_reconciliation_exact"]:
        raise SystemExit("Borrower liability reconciliation mismatch")


if __name__ == "__main__":
    main()
