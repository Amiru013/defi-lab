#!/usr/bin/env python3
"""Source-derived, local-only model of Blend oracle-aggregator max_dev and max_age guards."""
import argparse
import csv
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


def accepts(new_price_raw, old_price_raw, max_dev):
    if old_price_raw is None:
        return False, "no_previous_price"
    if 0 < max_dev < 100:
        max_deviation_raw = old_price_raw * int(max_dev) // 100
        if abs(new_price_raw - old_price_raw) > max_deviation_raw:
            return False, "deviation_exceeded"
    return True, "accepted"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="data/fixed_v21_oracle_config_2026-12-19.csv")
    parser.add_argument("--stress", default="data/fixed_v21_all_borrowers_2026-12-19.csv")
    parser.add_argument("--out", default="artifacts/oracle-guard-scenarios/fixed-v21-guard-scenarios.json")
    args = parser.parse_args()

    with open(args.config, newline="") as f:
        rows = list(csv.DictReader(f))
    xlm = next(r for r in rows if r["asset"] == "XLM")
    max_dev = float(xlm["max_dev_pct"])
    max_age = int(xlm["max_age_seconds"])
    resolution = int(xlm["feed_resolution_seconds"])
    current_raw = int((Decimal(xlm["latest_price"]) * Decimal(10**14)).to_integral_value(rounding=ROUND_HALF_UP))
    with open(args.stress, newline="") as f:
        stress_rows = list(csv.DictReader(f))
    shocks = [float(r["xlm_shock_to_hf1_pct"]) for r in stress_rows if r.get("xlm_shock_to_hf1_pct")]
    feasible_down = [x for x in shocks if -100 <= x < 0]
    feasible_up = [x for x in shocks if x > 0]
    hf1_down = max(feasible_down)
    hf1_up = min(feasible_up)

    scenarios = []
    for shock_pct in [hf1_down, -40, -60, -60.01, 60, hf1_up]:
        old = current_raw
        new = int((Decimal(old) * (Decimal(100) + Decimal(str(shock_pct))) / Decimal(100)).to_integral_value(rounding=ROUND_HALF_UP))
        ok, reason = accepts(new, old, max_dev)
        scenarios.append({
            "scenario": f"single_round_{shock_pct:+.4f}_percent",
            "shock_pct": shock_pct,
            "accepted": ok,
            "reason": reason,
            "health_factor_context": f"The {hf1_down:.4f}% shock is the most sensitive sampled borrower's static HF=1 threshold; this is not a manipulation feasibility claim.",
        })

    max_deviation_raw = current_raw * int(max_dev) // 100
    boundary_down = current_raw - max_deviation_raw
    boundary_up = current_raw + max_deviation_raw
    for name, new_raw in [
        ("exact_integer_max_dev_boundary_down", boundary_down),
        ("one_raw_unit_beyond_down_boundary", boundary_down - 1),
        ("exact_integer_max_dev_boundary_up", boundary_up),
        ("one_raw_unit_beyond_up_boundary", boundary_up + 1),
    ]:
        ok, reason = accepts(new_raw, current_raw, max_dev)
        scenarios.append({
            "scenario": name,
            "new_price_raw": new_raw,
            "max_deviation_raw": max_deviation_raw,
            "effective_move_pct": (new_raw / current_raw - 1) * 100,
            "accepted": ok,
            "reason": reason,
        })

    price = current_raw
    all_steps_accepted = True
    for _ in range(10):
        next_price = int((Decimal(price) * Decimal("0.9")).to_integral_value(rounding=ROUND_HALF_UP))
        ok, _ = accepts(next_price, price, max_dev)
        all_steps_accepted = all_steps_accepted and ok
        price = next_price
    scenarios.append({
        "scenario": "ten_consecutive_10_percent_drops",
        "per_round_shock_pct": -10,
        "rounds": 10,
        "cumulative_shock_pct": (price / current_raw - 1) * 100,
        "all_rounds_accepted": all_steps_accepted,
        "reason": "Each 10% adjacent move is below the 60% guard, so the sequence passes despite a cumulative decline exceeding 60%.",
    })
    scenarios.append({
        "scenario": "staleness_boundary",
        "max_age_seconds": max_age,
        "feed_resolution_seconds": resolution,
        "age_900_seconds": "eligible_at_boundary_if_price_exists",
        "age_901_seconds": "rejected_as_too_old",
        "reason": "The source aggregator only returns prices whose timestamp is within max_age.",
    })
    result = {
        "mode": "local deterministic model derived from official Blend oracle-aggregator src/price_data.rs; no network calls or transaction submission",
        "pool": "CBAKAZUEJBAFA2DCGBRS2WKJT3FNIMJBHTFL76AY7XMAVEINQNNIQWAO",
        "oracle": "CCVTVW2CVA7JLH4ROQGP3CU4T3EXVCK66AZGSM4MUQPXAI4QHCZPOATS",
        "asset": "XLM",
        "max_dev_pct": max_dev,
        "max_deviation_raw_at_latest_price": max_deviation_raw,
        "max_age_seconds": max_age,
        "resolution_seconds": resolution,
        "scenarios": scenarios,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
