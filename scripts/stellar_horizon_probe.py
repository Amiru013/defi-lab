#!/usr/bin/env python3
"""Read-only Stellar Horizon probe. Uses HTTP GET only; never submits transactions."""
from __future__ import annotations

import argparse
import json
import sys
import time

import requests

HORIZON = "https://horizon.stellar.org"
TIMEOUT = 20


def get_json(path: str, params: dict) -> dict:
    response = requests.get(f"{HORIZON}{path}", params=params, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-code", required=True)
    parser.add_argument("--issuer", required=True)
    parser.add_argument("--counter-code", default="USDC")
    parser.add_argument("--counter-issuer", default="GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.limit <= 200:
        parser.error("--limit must be between 1 and 200")

    base = {
        "selling_asset_type": "credit_alphanum4" if len(args.asset_code) <= 4 else "credit_alphanum12",
        "selling_asset_code": args.asset_code,
        "selling_asset_issuer": args.issuer,
        "buying_asset_type": "credit_alphanum4" if len(args.counter_code) <= 4 else "credit_alphanum12",
        "buying_asset_code": args.counter_code,
        "buying_asset_issuer": args.counter_issuer,
        "limit": args.limit,
    }
    out = {
        "generated_at_unix": int(time.time()),
        "network": "Stellar Mainnet",
        "source": HORIZON,
        "mode": "read-only HTTP GET",
        "asset": {"code": args.asset_code, "issuer": args.issuer},
        "counter_asset": {"code": args.counter_code, "issuer": args.counter_issuer},
        "results": {},
        "limitations": [
            "Horizon exposes classic Stellar DEX data, not Soroban contract storage.",
            "This does not prove which feed a lending pool currently consumes.",
            "No result on this pair does not prove there is no liquidity on other venues or pairs.",
        ],
    }

    # Independent requests: one endpoint failing does not suppress the other.
    try:
        out["results"]["order_book"] = get_json("/order_book", base)
    except requests.RequestException as exc:
        response = getattr(exc, "response", None)
        detail = response.text[:1000] if response is not None else ""
        out["results"]["order_book_error"] = {"error": str(exc), "response_body": detail}

    try:
        trades_params = {
            "base_asset_type": base["selling_asset_type"],
            "base_asset_code": args.asset_code,
            "base_asset_issuer": args.issuer,
            "counter_asset_type": base["buying_asset_type"],
            "counter_asset_code": args.counter_code,
            "counter_asset_issuer": args.counter_issuer,
            "limit": args.limit,
            "order": "desc",
        }
        out["results"]["recent_trades"] = get_json("/trades", trades_params)
    except requests.RequestException as exc:
        response = getattr(exc, "response", None)
        detail = response.text[:1000] if response is not None else ""
        out["results"]["recent_trades_error"] = {"error": str(exc), "response_body": detail}

    print(json.dumps(out, indent=2))
    return 0 if out["results"] else 2


if __name__ == "__main__":
    sys.exit(main())
