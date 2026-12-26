#!/usr/bin/env python3
"""Read-only Paraswap route preflight for pinned-block Morpho liquidation candidates.

This is a route/economic screening step, not an atomic transaction simulation.
It never signs, broadcasts, or submits transactions.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import requests

PARASWAP_BASE = "https://api.paraswap.io"
USER_AGENT = "defi-lab-liquidation-research/0.3"


def request_quote(
    session: requests.Session,
    *,
    chain_id: int,
    src_token: str,
    dest_token: str,
    amount_raw: int,
    src_decimals: int,
    dest_decimals: int,
    retries: int = 3,
) -> tuple[dict | None, list[str]]:
    params = {
        "srcToken": src_token,
        "destToken": dest_token,
        "amount": str(amount_raw),
        "srcDecimals": str(src_decimals),
        "destDecimals": str(dest_decimals),
        "side": "SELL",
        "network": str(chain_id),
        "version": "6.2",
    }
    errors: list[str] = []
    for attempt in range(1, retries + 1):
        try:
            response = session.get(
                f"{PARASWAP_BASE}/prices",
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                timeout=(10, 30),
            )
            if response.status_code == 429:
                wait = min(int(response.headers.get("Retry-After", "5")), 30)
                errors.append(f"attempt {attempt}: HTTP 429; retry after {wait}s")
                if attempt < retries:
                    time.sleep(wait)
                    continue
            response.raise_for_status()
            body = response.json()
            route = body.get("priceRoute") if isinstance(body, dict) else None
            if not isinstance(route, dict):
                raise ValueError(f"Paraswap response has no priceRoute: {str(body)[:300]}")
            if int(route.get("srcAmount", "0")) <= 0 or int(route.get("destAmount", "0")) <= 0:
                raise ValueError("Paraswap returned a zero-sized route")
            return route, errors
        except Exception as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            if attempt < retries:
                time.sleep(min(2 ** (attempt - 1), 5))
    return None, errors


def evaluate_candidate(
    row: dict[str, str],
    quote_fn: Callable[..., tuple[dict | None, list[str]]],
    *,
    loan_token_usd_price: float = 1.0,
) -> dict:
    chain_id = int(row["chain_id"])
    src_token = row["collateral_token"]
    dest_token = row["loan_token"]
    src_decimals = int(row["collateral_decimals"])
    dest_decimals = int(row["loan_decimals"])
    seized_raw = int(row["seized_collateral_assets_raw"])
    repay_raw = int(row["repaid_assets_raw"])
    if seized_raw <= 0 or repay_raw <= 0:
        raise ValueError("candidate must have positive seized collateral and repayment")
    if loan_token_usd_price <= 0:
        raise ValueError("loan token USD price must be positive")

    route, errors = quote_fn(
        chain_id=chain_id,
        src_token=src_token,
        dest_token=dest_token,
        amount_raw=seized_raw,
        src_decimals=src_decimals,
        dest_decimals=dest_decimals,
    )
    result = {
        "chain_id": chain_id,
        "market_id": row["market_id"],
        "borrower_address": row["borrower_address"],
        "verification_block": int(row["verification_block"]),
        "loan_symbol": row.get("loan_symbol", ""),
        "collateral_symbol": row.get("collateral_symbol", ""),
        "loan_token": dest_token,
        "collateral_token": src_token,
        "seized_collateral_raw": str(seized_raw),
        "seized_collateral": seized_raw / (10 ** src_decimals),
        "required_repayment_raw": str(repay_raw),
        "required_repayment": repay_raw / (10 ** dest_decimals),
        "loan_token_usd_price_assumption": loan_token_usd_price,
        "quote_provider": "ParaSwap API v6.2",
        "quote_errors": errors,
        "route_available": route is not None,
        "execution_status": "NOT_EXECUTED_READ_ONLY_PREFLIGHT",
    }
    if route is None:
        result.update({
            "status": "NO_ROUTE_OR_QUOTE_ERROR",
            "candidate_for_fork_simulation": False,
        })
        return result

    dest_raw = int(route["destAmount"])
    dest_amount = dest_raw / (10 ** dest_decimals)
    gas_usd = route.get("gasCostUSD")
    gas_usd_value = float(gas_usd) if gas_usd not in (None, "") else None
    proceeds_usd = dest_amount * loan_token_usd_price
    repayment_usd = (repay_raw / (10 ** dest_decimals)) * loan_token_usd_price
    after_swap_gas = None if gas_usd_value is None else proceeds_usd - repayment_usd - gas_usd_value

    result.update({
        "status": "ROUTE_FOUND",
        "paraswap_src_amount_raw": str(route["srcAmount"]),
        "paraswap_dest_amount_raw": str(dest_raw),
        "paraswap_dest_amount": dest_amount,
        "paraswap_gas_units": route.get("gasCost"),
        "paraswap_gas_usd": gas_usd_value,
        "estimated_proceeds_usd": round(proceeds_usd, 8),
        "required_repayment_usd": round(repayment_usd, 8),
        "surplus_before_gas_usd": round(proceeds_usd - repayment_usd, 8),
        "surplus_after_swap_quote_gas_only_usd": (
            round(after_swap_gas, 8) if after_swap_gas is not None else None
        ),
        "candidate_for_fork_simulation": bool(
            after_swap_gas is not None and after_swap_gas > 0
        ),
        "status_detail": (
            "FORK_SIMULATION_REQUIRED: positive after swap-quote gas only; liquidation gas and execution effects remain unmodeled"
            if after_swap_gas is not None and after_swap_gas > 0
            else "REJECTED_BY_ROUTE_ECONOMICS_OR_INCOMPLETE_GAS"
        ),
    })
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--health-csv", default="artifacts/liquidation/morpho/morpho_onchain_health.csv")
    parser.add_argument("--out-dir", default="artifacts/liquidation/morpho")
    parser.add_argument("--loan-token-usd-price", type=float, default=1.0,
                        help="Explicit USD price assumption for the loan token; default 1.0 for stablecoin screening")
    parser.add_argument("--pause", type=float, default=0.0)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    source = Path(args.health_csv)
    if not source.exists():
        raise SystemExit(f"missing Morpho health report: {source}")
    with source.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    candidates = [
        row for row in rows
        if row.get("status") == "ONCHAIN_LIQUIDATABLE"
        and str(row.get("plan_valid", "")).lower() == "true"
        and str(row.get("morpho_flashloan_covers_repay", "")).lower() == "true"
    ]

    def run_one(row):
        try:
            with requests.Session() as session:
                return evaluate_candidate(row, lambda **kw: request_quote(session, **kw), loan_token_usd_price=args.loan_token_usd_price)
        except Exception as exc:
            return {"chain_id":row.get("chain_id"),"market_id":row.get("market_id"),"borrower_address":row.get("borrower_address"),"status":"PREFLIGHT_ERROR","error":str(exc),"candidate_for_fork_simulation":False,"execution_status":"NOT_EXECUTED_READ_ONLY_PREFLIGHT"}

    results = []
    with ThreadPoolExecutor(max_workers=max(1,min(args.workers,12))) as pool:
        futures=[pool.submit(run_one,row) for row in candidates]
        for future in as_completed(futures): results.append(future.result())
    results.sort(key=lambda x:(int(x.get("chain_id",0)),str(x.get("market_id","")),str(x.get("borrower_address",""))))

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for item in results for key in item})
    with (out / "morpho_execution_preflight.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "mode": "READ_ONLY_ROUTE_AND_ECONOMIC_PREFLIGHT",
        "source_health_report": str(source),
        "candidate_count": len(candidates),
        "route_found": sum(bool(item.get("route_available")) for item in results),
        "no_route_or_quote_error": sum(item.get("status") == "NO_ROUTE_OR_QUOTE_ERROR" for item in results),
        "fork_simulation_candidates": sum(bool(item.get("candidate_for_fork_simulation")) for item in results),
        "results": results,
        "status": "success" if not any(item.get("status") == "PREFLIGHT_ERROR" for item in results) else "partial",
        "limitations": [
            "This is a quote-based preflight only. No liquidation() call or atomic transaction was simulated.",
            "ParaSwap quoted output is indicative and can change before inclusion; it is not guaranteed executable liquidity.",
            "gasCostUSD is the swap quote's gas estimate only; liquidation, flash-loan callback, approvals, executor overhead, L1 data fees and priority fees are not fully included.",
            "The default loan-token USD price is an explicit 1.0 assumption and must be replaced for depegged or non-stable loan assets.",
            "A positive result only qualifies for a local fork simulation; it is not a profitability claim.",
            "No wallet, private key, signature, or transaction submission is used.",
        ],
    }
    (out / "morpho_execution_preflight.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
