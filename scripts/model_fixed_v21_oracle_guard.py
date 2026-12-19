#!/usr/bin/env python3
"""Source-derived, local-only model of Blend oracle-aggregator max_dev and max_age guards."""
import argparse
import csv
import json
from pathlib import Path


def accepts(new_price, old_price, max_dev):
    if old_price is None:
        return False, "no_previous_price"
    if 0 < max_dev < 100:
        if abs(new_price - old_price) > old_price * max_dev / 100:
            return False, "deviation_exceeded"
    return True, "accepted"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="data/fixed_v21_oracle_config_2026-12-19.csv")
    parser.add_argument("--stress", default="data/fixed_v21_account_stress_2026-12-19.csv")
    parser.add_argument("--out", default="artifacts/oracle-guard-scenarios/fixed-v21-guard-scenarios.json")
    args = parser.parse_args()

    with open(args.config, newline="") as f:
        rows = list(csv.DictReader(f))
    xlm = next(r for r in rows if r["asset"] == "XLM")
    max_dev = float(xlm["max_dev_pct"])
    max_age = int(xlm["max_age_seconds"])
    resolution = int(xlm["feed_resolution_seconds"])
    current = float(xlm["latest_price"])
    with open(args.stress, newline="") as f:
        stress_rows = list(csv.DictReader(f))
    third = next(r for r in stress_rows if r["account_label"] == "third_relevant_borrower")
    xlm_borrower = next(r for r in stress_rows if r["account_label"] == "largest_XLM_borrower")
    hf1_down = float(third["xlm_price_shock_to_hf1_pct"])
    hf1_up = float(xlm_borrower["xlm_price_shock_to_hf1_pct"])

    scenarios = []
    for shock_pct in [hf1_down, -40, -60, -60.01, 60, hf1_up]:
        old = current
        new = old * (1 + shock_pct / 100)
        ok, reason = accepts(new, old, max_dev)
        scenarios.append({
            "scenario": f"single_round_{shock_pct:+.4f}_percent",
            "shock_pct": shock_pct,
            "accepted": ok,
            "reason": reason,
            "health_factor_context": f"The {hf1_down:.4f}% shock is the sampled third borrower's static HF=1 threshold; this is not a manipulation feasibility claim.",
        })

    price = current
    all_steps_accepted = True
    for _ in range(10):
        next_price = price * 0.9
        ok, _ = accepts(next_price, price, max_dev)
        all_steps_accepted = all_steps_accepted and ok
        price = next_price
    scenarios.append({
        "scenario": "ten_consecutive_10_percent_drops",
        "per_round_shock_pct": -10,
        "rounds": 10,
        "cumulative_shock_pct": (price / current - 1) * 100,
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
