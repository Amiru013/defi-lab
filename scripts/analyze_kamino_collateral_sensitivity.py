#!/usr/bin/env python3
"""Offline collateral-oracle price sensitivity for a Kamino market snapshot.

This is a read-only research model. It never submits transactions. It separates
fresh/model-valid obligations from stale stored snapshots so stale positions
cannot be presented as current liquidation candidates.
"""
import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def dec(value, default="0"):
    try:
        if value in (None, "", "None"):
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def truth(value):
    return str(value).strip().lower() in ("1", "true", "yes")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--positions", required=True)
    ap.add_argument("--deposits", required=True)
    ap.add_argument("--trace-csv", required=True)
    ap.add_argument("--reserve", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    positions = read_csv(args.positions)
    deposits = read_csv(args.deposits)
    traces = read_csv(args.trace_csv)
    trace = next((x for x in traces if x.get("reserve") == args.reserve), None)
    if trace is None:
        raise SystemExit(f"Reserve {args.reserve} not found in trace CSV")

    current_price = dec(trace.get("live_price"))
    heuristic_exp = int(dec(trace.get("heuristic_exp")))
    scale = Decimal(10) ** heuristic_exp
    heuristic_lower = dec(trace.get("heuristic_lower")) / scale
    heuristic_upper = dec(trace.get("heuristic_upper")) / scale
    if current_price <= 0 or heuristic_lower <= 0 or heuristic_upper <= heuristic_lower:
        raise SystemExit("Missing or invalid live price / heuristic bounds")

    deposits_by_obligation = {}
    for row in deposits:
        deposits_by_obligation.setdefault(row["obligation"], []).append(row)

    scenario_prices = sorted(set([
        heuristic_lower,
        current_price,
        max(heuristic_lower, current_price * Decimal("0.95")),
        min(heuristic_upper, current_price * Decimal("1.05")),
        heuristic_upper,
    ]))

    position_inputs = []
    for p in positions:
        target_rows = [d for d in deposits_by_obligation.get(p["obligation"], []) if d["reserve"] == args.reserve]
        if not target_rows:
            continue
        all_rows = deposits_by_obligation.get(p["obligation"], [])
        target_weighted = sum((dec(d.get("market_value_usd")) * dec(d.get("liq_ltv")) for d in target_rows), Decimal(0))
        calculated_total = dec(p.get("calculated_unhealthy_value_usd"), p.get("unhealthy_borrow_value_usd", "0"))
        debt = dec(p.get("borrowed_assets_market_value_usd"))
        if debt <= 0:
            continue
        other_weighted = calculated_total - target_weighted
        position_inputs.append({
            "obligation": p["obligation"],
            "debt_usd": debt,
            "target_collateral_market_value_usd": sum((dec(d.get("market_value_usd")) for d in target_rows), Decimal(0)),
            "target_collateral_liquidation_value_usd": target_weighted,
            "other_collateral_liquidation_value_usd": other_weighted,
            "stored_health_factor": dec(p.get("health_factor")),
            "model_valid": truth(p.get("scenario_model_valid")),
            "stale_flag": truth(p.get("last_update_stale")),
            "fresh_by_slot": truth(p.get("fresh_by_slot")),
            "last_update_slot_age": int(dec(p.get("last_update_slot_age"))),
        })

    if not position_inputs:
        raise SystemExit("No debt positions found with the selected collateral reserve")

    scenario_rows = []
    summary_rows = []
    for price in scenario_prices:
        factor = price / current_price
        rows = []
        for p in position_inputs:
            new_unhealthy = p["other_collateral_liquidation_value_usd"] + p["target_collateral_liquidation_value_usd"] * factor
            new_hf = new_unhealthy / p["debt_usd"]
            deficit = max(p["debt_usd"] - new_unhealthy, Decimal(0))
            row = {
                "scenario_price_usd": str(price),
                "price_change_pct": str((factor - 1) * 100),
                "obligation": p["obligation"],
                "scenario_health_factor": str(new_hf),
                "scenario_unhealthy_deficit_usd": str(deficit),
                "model_valid": p["model_valid"],
                "stale_flag": p["stale_flag"],
                "fresh_by_slot": p["fresh_by_slot"],
                "last_update_slot_age": p["last_update_slot_age"],
                "stored_health_factor": str(p["stored_health_factor"]),
                "debt_usd": str(p["debt_usd"]),
            }
            rows.append(row)
            scenario_rows.append(row)

        valid = [x for x in rows if x["model_valid"]]
        stale = [x for x in rows if not x["model_valid"]]
        summary_rows.append({
            "scenario_price_usd": str(price),
            "price_change_pct": str((factor - 1) * 100),
            "positions": len(rows),
            "model_valid_positions": len(valid),
            "stale_or_invalid_positions": len(stale),
            "model_valid_unhealthy_positions": sum(dec(x["scenario_health_factor"]) < 1 for x in valid),
            "stale_snapshot_unhealthy_positions": sum(dec(x["scenario_health_factor"]) < 1 for x in stale),
            "model_valid_gross_deficit_usd": str(sum((dec(x["scenario_unhealthy_deficit_usd"]) for x in valid), Decimal(0))),
            "stale_snapshot_gross_deficit_usd": str(sum((dec(x["scenario_unhealthy_deficit_usd"]) for x in stale), Decimal(0))),
            "stale_snapshot_debt_usd": str(sum((dec(x["debt_usd"]) for x in stale), Decimal(0))),
        })

    output = {
        "market": trace.get("market"),
        "reserve": args.reserve,
        "oracle_configuration": {
            "price_chain": trace.get("price_chain"),
            "twap_chain": trace.get("twap_chain"),
            "twap_chain_configured": truth(trace.get("twap_chain_configured")),
            "max_twap_divergence_bps": trace.get("max_twap_divergence_bps"),
            "twap_validation_enabled": truth(trace.get("twap_validation_enabled")),
            "live_price": str(current_price),
            "live_twap": trace.get("live_twap"),
            "live_twap_divergence_bps": trace.get("live_twap_divergence_bps"),
            "live_price_age_seconds": trace.get("live_price_age_seconds"),
            "live_twap_age_seconds": trace.get("live_twap_age_seconds"),
            "heuristic_lower": str(heuristic_lower),
            "heuristic_upper": str(heuristic_upper),
            "max_age_price_seconds": trace.get("max_age_price_seconds"),
            "max_age_twap_seconds": trace.get("max_age_twap_seconds"),
        },
        "positions_using_collateral": len(position_inputs),
        "model_valid_positions": sum(p["model_valid"] for p in position_inputs),
        "stale_or_invalid_positions": sum(not p["model_valid"] for p in position_inputs),
        "stored_collateral_market_value_usd": str(sum((p["target_collateral_market_value_usd"] for p in position_inputs), Decimal(0))),
        "stored_debt_usd": str(sum((p["debt_usd"] for p in position_inputs), Decimal(0))),
        "scenario_summary": summary_rows,
        "scenario_positions": scenario_rows,
        "assessment_note": "Offline sensitivity only. Model-valid positions are reported separately. Stale/invalid position results are historical stored-state sensitivities and must not be interpreted as current liquidations, current borrower health, or an executable oracle manipulation.",
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(output, indent=2), encoding="utf-8")
    csv_path = out.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        fields = list(scenario_rows[0].keys())
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(scenario_rows)
    print(json.dumps({k: output[k] for k in ["market", "reserve", "positions_using_collateral", "model_valid_positions", "stale_or_invalid_positions", "stored_collateral_market_value_usd", "stored_debt_usd", "scenario_summary"]}, indent=2))


if __name__ == "__main__":
    main()
