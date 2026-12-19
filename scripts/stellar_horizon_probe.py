#!/usr/bin/env python3
"""Read-only Stellar Horizon market probe for USTRY pairs. Uses HTTP GET only."""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import requests

HORIZON = "https://horizon.stellar.org"
TIMEOUT = 20


def get_json(path: str, params: dict) -> dict:
    response = requests.get(f"{HORIZON}{path}", params=params, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def order_book_summary(book: dict) -> dict:
    bids = book.get("bids", [])
    asks = book.get("asks", [])
    def dec(value):
        try:
            return Decimal(str(value))
        except (InvalidOperation, TypeError):
            return Decimal(0)
    best_bid = dec(bids[0].get("price")) if bids else None
    best_ask = dec(asks[0].get("price")) if asks else None
    mid = (best_bid + best_ask) / 2 if best_bid is not None and best_ask is not None else None
    spread_bps = ((best_ask - best_bid) / mid * Decimal(10000)) if mid else None
    bid_total = sum((dec(x.get("amount")) for x in bids), Decimal(0))
    ask_total = sum((dec(x.get("amount")) for x in asks), Decimal(0))
    ask_high = [x for x in asks if dec(x.get("price")) > Decimal(2)]
    depth = {}
    if mid is not None:
        for bps in (10, 25, 50, 100, 200, 500):
            fraction = Decimal(bps) / Decimal(10000)
            bid_floor = mid * (Decimal(1) - fraction)
            ask_ceiling = mid * (Decimal(1) + fraction)
            bid_depth = sum((dec(x.get("amount")) for x in bids if dec(x.get("price")) >= bid_floor), Decimal(0))
            ask_depth = sum((dec(x.get("amount")) for x in asks if dec(x.get("price")) <= ask_ceiling), Decimal(0))
            depth[str(bps) + "_bps"] = {
                "bid_base_asset_amount": str(bid_depth),
                "ask_base_asset_amount": str(ask_depth),
                "combined_base_asset_amount": str(bid_depth + ask_depth),
            }
    return {
        "bid_levels": len(bids),
        "ask_levels": len(asks),
        "best_bid": str(best_bid) if best_bid is not None else None,
        "best_ask": str(best_ask) if best_ask is not None else None,
        "mid_price": str(mid) if mid is not None else None,
        "spread_bps": str(spread_bps) if spread_bps is not None else None,
        "total_bid_amount_base_asset": str(bid_total),
        "total_ask_amount_base_asset": str(ask_total),
        "depth_within_spread_bps": depth,
        "asks_above_2_quote_units_per_asset": [
            {"price": x.get("price"), "amount": x.get("amount")} for x in ask_high
        ],
    }


def trade_summary(payload: dict, snapshot_ts: int) -> dict:
    records = payload.get("_embedded", {}).get("records", [])
    prices = []
    parsed = []
    for row in records:
        try:
            price = Decimal(str(row["price"]["n"])) / Decimal(str(row["price"]["d"]))
            prices.append(price)
            trade_time = datetime.fromisoformat(str(row["ledger_close_time"]).replace("Z", "+00:00"))
            parsed.append((trade_time, row, price))
        except (KeyError, InvalidOperation, ZeroDivisionError, TypeError, ValueError):
            continue
    ordered = sorted(prices)
    median = None
    if ordered:
        n = len(ordered)
        median = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2
    snapshot = datetime.fromtimestamp(snapshot_ts, timezone.utc)
    windows = {}
    for seconds in (300, 600, 1800):
        cutoff = snapshot - timedelta(seconds=seconds)
        selected = [(ts, row, price) for ts, row, price in parsed if cutoff <= ts <= snapshot]
        base_volume = sum((Decimal(str(row.get("base_amount", "0"))) for _, row, _ in selected), Decimal(0))
        quote_volume = sum((Decimal(str(row.get("counter_amount", "0"))) for _, row, _ in selected), Decimal(0))
        max_trade = max((Decimal(str(row.get("base_amount", "0"))) for _, row, _ in selected), default=Decimal(0))
        participants = {
            account for _, row, _ in selected
            for account in (row.get("base_account"), row.get("counter_account")) if account
        }
        windows[str(seconds) + "_seconds"] = {
            "trade_count": len(selected),
            "base_asset_volume": str(base_volume),
            "quote_asset_volume": str(quote_volume),
            "max_single_trade_base_amount": str(max_trade),
            "max_trade_share_of_window": str(max_trade / base_volume) if base_volume else None,
            "unique_participant_accounts": len(participants),
        }
    return {
        "trade_count": len(records),
        "latest_trade_time": records[0].get("ledger_close_time") if records else None,
        "oldest_trade_time_in_page": records[-1].get("ledger_close_time") if records else None,
        "min_trade_price": str(min(prices)) if prices else None,
        "median_trade_price": str(median) if median is not None else None,
        "max_trade_price": str(max(prices)) if prices else None,
        "trade_count_above_2_quote_units_per_asset": sum(1 for x in prices if x > 2),
        "volume_by_recent_window": windows,
    }


def summarize_offers(payload: dict, side: str, mid_price: Decimal | None = None) -> dict:
    records = payload.get("_embedded", {}).get("records", [])
    grouped = {}
    outliers = []
    for row in records:
        try:
            amount = Decimal(str(row.get("amount", "0")))
            price = Decimal(str(row.get("price", "0")))
            if side == "asks":
                base_amount = amount
                quote_per_base = price
            else:
                quote_per_base = (Decimal(1) / price) if price else Decimal(0)
                base_amount = amount * price
            seller = row.get("seller", "unknown")
            item = grouped.setdefault(seller, {
                "seller": seller, "offer_count": 0, "base_amount": Decimal(0),
                "min_price_quote_per_base": quote_per_base,
                "max_price_quote_per_base": quote_per_base,
            })
            item["offer_count"] += 1
            item["base_amount"] += base_amount
            item["min_price_quote_per_base"] = min(item["min_price_quote_per_base"], quote_per_base)
            item["max_price_quote_per_base"] = max(item["max_price_quote_per_base"], quote_per_base)
            if quote_per_base > 2:
                outliers.append({
                    "seller": seller, "offer_id": row.get("id"),
                    "price_quote_per_base": str(quote_per_base),
                    "base_amount": str(base_amount),
                    "last_modified_time": row.get("last_modified_time"),
                })
        except (InvalidOperation, TypeError, ZeroDivisionError):
            continue
    sellers = sorted(grouped.values(), key=lambda x: x["base_amount"], reverse=True)
    total_base = sum((x["base_amount"] for x in sellers), Decimal(0))
    top1_share = sellers[0]["base_amount"] / total_base if sellers and total_base else None
    top2_share = sum((x["base_amount"] for x in sellers[:2]), Decimal(0)) / total_base if sellers and total_base else None
    near_mid = {}
    if mid_price is not None:
        for bps in (10, 25, 50, 100):
            fraction = Decimal(bps) / Decimal(10000)
            seller_amounts = {}
            for row in records:
                try:
                    amount = Decimal(str(row.get("amount", "0")))
                    raw_price = Decimal(str(row.get("price", "0")))
                    quote_per_base = raw_price if side == "asks" else (Decimal(1) / raw_price if raw_price else Decimal(0))
                    base_amount = amount if side == "asks" else amount * raw_price
                    within = quote_per_base <= mid_price * (Decimal(1) + fraction) if side == "asks" else quote_per_base >= mid_price * (Decimal(1) - fraction)
                    if within:
                        seller = row.get("seller", "unknown")
                        seller_amounts[seller] = seller_amounts.get(seller, Decimal(0)) + base_amount
                except (InvalidOperation, TypeError, ZeroDivisionError):
                    continue
            ranked = sorted(seller_amounts.items(), key=lambda item: item[1], reverse=True)
            band_total = sum(seller_amounts.values(), Decimal(0))
            near_mid[str(bps) + "_bps"] = {
                "seller_count": len(ranked),
                "total_base_asset_amount": str(band_total),
                "top_seller": ranked[0][0] if ranked else None,
                "top_seller_share": str(ranked[0][1] / band_total) if ranked and band_total else None,
                "top_two_seller_share": str(sum((x[1] for x in ranked[:2]), Decimal(0)) / band_total) if ranked and band_total else None,
            }
    return {
        "offer_count": len(records),
        "seller_count": len(sellers),
        "total_base_asset_amount": str(total_base),
        "top_seller_share": str(top1_share) if top1_share is not None else None,
        "top_two_seller_share": str(top2_share) if top2_share is not None else None,
        "near_mid_concentration": near_mid,
        "top_sellers": [
            {
                "seller": x["seller"], "offer_count": x["offer_count"],
                "base_asset_amount": str(x["base_amount"]),
                "min_price_quote_per_base": str(x["min_price_quote_per_base"]),
                "max_price_quote_per_base": str(x["max_price_quote_per_base"]),
            }
            for x in sellers[:10]
        ],
        "offers_above_2_quote_units_per_base": outliers,
    }


def liquidity_pool_details(trades_payload: dict) -> dict:
    records = trades_payload.get("_embedded", {}).get("records", [])
    pool_ids = set()
    for row in records:
        if row.get("trade_type") != "liquidity_pool":
            continue
        for key in ("base_liquidity_pool_id", "counter_liquidity_pool_id"):
            if row.get(key):
                pool_ids.add(str(row[key]))
    details = {}
    for pool_id in sorted(pool_ids):
        try:
            payload, source, errors = get_json("/liquidity_pools/" + pool_id, {})
            details[pool_id] = {"data": payload, "source": source, "errors": errors}
        except requests.RequestException as exc:
            details[pool_id] = {"error": request_error(exc)}
    return details


def request_error(exc: requests.RequestException) -> dict:
    response = getattr(exc, "response", None)
    return {
        "error": str(exc),
        "response_body": response.text[:1000] if response is not None else "",
    }


def probe_pair(asset_code: str, issuer: str, counter: dict, limit: int, snapshot_ts: int) -> dict:
    base_type = "credit_alphanum4" if len(asset_code) <= 4 else "credit_alphanum12"
    counter_type = counter["type"]
    order_params = {
        "selling_asset_type": base_type,
        "selling_asset_code": asset_code,
        "selling_asset_issuer": issuer,
        "buying_asset_type": counter_type,
        "limit": limit,
    }
    trade_params = {
        "base_asset_type": base_type,
        "base_asset_code": asset_code,
        "base_asset_issuer": issuer,
        "counter_asset_type": counter_type,
        "limit": limit,
        "order": "desc",
    }
    if counter_type != "native":
        order_params["buying_asset_code"] = counter["code"]
        order_params["buying_asset_issuer"] = counter["issuer"]
        trade_params["counter_asset_code"] = counter["code"]
        trade_params["counter_asset_issuer"] = counter["issuer"]

    asks_params = {
        "selling_asset_type": base_type,
        "selling_asset_code": asset_code,
        "selling_asset_issuer": issuer,
        "buying_asset_type": counter_type,
        "limit": 200,
        "order": "desc",
    }
    bids_params = {
        "selling_asset_type": counter_type,
        "buying_asset_type": base_type,
        "buying_asset_code": asset_code,
        "buying_asset_issuer": issuer,
        "limit": 200,
        "order": "desc",
    }
    if counter_type != "native":
        asks_params["buying_asset_code"] = counter["code"]
        asks_params["buying_asset_issuer"] = counter["issuer"]
        bids_params["selling_asset_code"] = counter["code"]
        bids_params["selling_asset_issuer"] = counter["issuer"]

    result = {
        "counter_asset": counter,
        "results": {},
    }
    mid_price = None
    try:
        book = get_json("/order_book", order_params)
        result["results"]["order_book"] = book
        result["results"]["order_book_summary"] = order_book_summary(book)
        raw_mid = result["results"]["order_book_summary"].get("mid_price")
        mid_price = Decimal(raw_mid) if raw_mid is not None else None
    except requests.RequestException as exc:
        result["results"]["order_book_error"] = request_error(exc)
    try:
        trades = get_json("/trades", trade_params)
        result["results"]["recent_trades"] = trades
        result["results"]["trade_summary"] = trade_summary(trades, snapshot_ts)
        result["results"]["liquidity_pool_details"] = liquidity_pool_details(trades)
    except requests.RequestException as exc:
        result["results"]["recent_trades_error"] = request_error(exc)
    outlier_offer_ids = []
    for side, params in (("asks", asks_params), ("bids", bids_params)):
        try:
            offers = get_json("/offers", params)
            result["results"][side + "_offers"] = offers
            result["results"][side + "_offers_summary"] = summarize_offers(offers, side, mid_price)
            for offer in offers.get("_embedded", {}).get("records", []):
                try:
                    price = Decimal(str(offer.get("price", "0")))
                    if side == "bids" and price:
                        price = Decimal(1) / price
                    if price > 2 and offer.get("id") is not None:
                        outlier_offer_ids.append(str(offer["id"]))
                except (InvalidOperation, TypeError, ZeroDivisionError):
                    continue
        except requests.RequestException as exc:
            result["results"][side + "_offers_error"] = request_error(exc)
    result["results"]["outlier_offer_trades"] = {}
    result["results"]["outlier_offer_details"] = {}
    result["results"]["outlier_operations"] = {}
    result["results"]["outlier_transactions"] = {}
    for offer_id in sorted(set(outlier_offer_ids)):
        try:
            result["results"]["outlier_offer_details"][offer_id] = get_json(
                "/offers/" + offer_id, {}
            )
        except requests.RequestException as exc:
            result["results"]["outlier_offer_details"][offer_id] = {"error": request_error(exc)}
        try:
            trades_payload = get_json(
                "/offers/" + offer_id + "/trades", {"limit": 200, "order": "desc"}
            )
            result["results"]["outlier_offer_trades"][offer_id] = trades_payload
            for trade in trades_payload.get("_embedded", {}).get("records", []):
                operation_href = trade.get("_links", {}).get("operation", {}).get("href", "")
                operation_id = operation_href.rstrip("/").split("/")[-1] if operation_href else ""
                if not operation_id:
                    continue
                try:
                    operation = get_json("/operations/" + operation_id, {})
                    result["results"]["outlier_operations"][operation_id] = operation
                    tx_hash = operation.get("transaction_hash")
                    if tx_hash:
                        try:
                            result["results"]["outlier_transactions"][tx_hash] = get_json(
                                "/transactions/" + tx_hash, {}
                            )
                        except requests.RequestException as exc:
                            result["results"]["outlier_transactions"][tx_hash] = {"error": request_error(exc)}
                except requests.RequestException as exc:
                    result["results"]["outlier_operations"][operation_id] = {"error": request_error(exc)}
        except requests.RequestException as exc:
            result["results"]["outlier_offer_trades"][offer_id] = {"error": request_error(exc)}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-code", required=True)
    parser.add_argument("--issuer", required=True, help="Classic G-account issuer, not the SAC C-contract ID")
    parser.add_argument("--counter-code", default="USDC")
    parser.add_argument("--counter-issuer", default="GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.limit <= 200:
        parser.error("--limit must be between 1 and 200")

    pairs = [
        {"name": f"{args.asset_code}/{args.counter_code}", "code": args.counter_code,
         "issuer": args.counter_issuer, "type": "credit_alphanum4" if len(args.counter_code) <= 4 else "credit_alphanum12"},
        {"name": f"{args.asset_code}/XLM", "code": "XLM", "issuer": None, "type": "native"},
    ]
    out = {
        "generated_at_unix": int(time.time()),
        "network": "Stellar Mainnet",
        "source": HORIZON,
        "mode": "read-only HTTP GET",
        "asset": {"code": args.asset_code, "issuer": args.issuer},
        "pairs": {},
        "limitations": [
            "Horizon exposes classic Stellar DEX data, not Soroban contract storage.",
            "Order-book offers are not executed trades and do not by themselves prove oracle input.",
            "This pair-level probe does not cover every venue or every price source.",
            "A 50-trade page is a recent sample, not a complete TWAP reconstruction.",
        ],
    }
    for pair in pairs:
        out["pairs"][pair["name"]] = probe_pair(
            args.asset_code, args.issuer,
            {"code": pair["code"], "issuer": pair["issuer"], "type": pair["type"]},
            args.limit,
            out["generated_at_unix"],
        )
    success = any(
        "order_book" in v["results"] or "recent_trades" in v["results"]
        for v in out["pairs"].values()
    )
    print(json.dumps(out, indent=2))
    return 0 if success else 2


if __name__ == "__main__":
    sys.exit(main())
